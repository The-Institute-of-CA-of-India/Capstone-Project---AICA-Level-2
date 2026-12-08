"""Persistence for office records."""

from __future__ import annotations

import json
import sqlite3
import time

from pydantic import ValidationError

from . import domain
from .db import Database
from .models import COLLECTIONS, ID_PATTERN, Firm


class StoreError(Exception):
    status = 400


class Invalid(StoreError):
    status = 422


class NotFound(StoreError):
    status = 404


class Conflict(StoreError):
    status = 409


def now_ms() -> int:
    return int(time.time() * 1000)


def describe(error: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(str(p) for p in e['loc']) or 'record'}: {e['msg']}" for e in error.errors())


def _model(collection: str):
    try:
        return COLLECTIONS[collection]
    except KeyError:
        raise NotFound("Unknown collection") from None


class Store:
    def __init__(self, database: Database):
        self.db = database

    # ----- internals (take an open connection) -----

    @staticmethod
    def _row(row: sqlite3.Row) -> dict:
        record = dict(row)
        record["sample"] = bool(record["sample"])
        if "services" in record:
            record["services"] = json.loads(record["services"])
        return record

    def _list(self, con, collection: str) -> list[dict]:
        _model(collection)
        return [self._row(r) for r in con.execute(f"SELECT * FROM {collection} ORDER BY rowid")]

    def _save(self, con, collection: str, record_id: str, data) -> dict:
        model = _model(collection)
        if not isinstance(record_id, str) or not ID_PATTERN.match(record_id):
            raise Invalid("Invalid record id")
        if not isinstance(data, dict):
            raise Invalid("Record must be an object")
        try:
            record = model.model_validate(data).model_dump()
        except ValidationError as error:
            raise Invalid(describe(error)) from None
        record = {"id": record_id, **record, "updated": now_ms()}
        values = {**record, "sample": int(record["sample"])}
        if "services" in values:
            values["services"] = json.dumps(values["services"])
        names = ", ".join(f'"{k}"' for k in values)
        marks = ", ".join("?" for _ in values)
        updates = ", ".join(f'"{k}" = excluded."{k}"' for k in values if k != "id")
        try:
            con.execute(
                f"INSERT INTO {collection} ({names}) VALUES ({marks}) "
                f"ON CONFLICT(id) DO UPDATE SET {updates}", list(values.values()))
        except sqlite3.IntegrityError:
            if collection == "invoices":
                raise Conflict("That invoice number is already used") from None
            raise Conflict("Record conflicts with an existing one") from None
        return record

    def _firm(self, con) -> dict:
        row = con.execute("SELECT value FROM meta WHERE key = 'firm'").fetchone()
        return json.loads(row["value"]) if row else {}

    def _save_firm(self, con, data) -> dict:
        if not isinstance(data, dict):
            raise Invalid("Firm details must be an object")
        try:
            firm = Firm.model_validate(data).model_dump()
        except ValidationError as error:
            raise Invalid(describe(error)) from None
        con.execute("INSERT INTO meta VALUES ('firm', ?) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (json.dumps(firm),))
        return firm

    @staticmethod
    def _touch(con, user: str, action: str, collection: str, record: str = "") -> None:
        con.execute("UPDATE meta SET value = CAST(value AS INTEGER) + 1 WHERE key = 'revision'")
        con.execute("INSERT INTO audit (at, user, action, collection, record) VALUES (?,?,?,?,?)",
                    (now_ms(), user, action, collection, record))

    # ----- public API -----

    def revision(self) -> int:
        with self.db.read() as con:
            return int(con.execute("SELECT value FROM meta WHERE key = 'revision'").fetchone()[0])

    def state(self) -> dict:
        with self.db.read() as con:
            state = {name: self._list(con, name) for name in COLLECTIONS}
            state["firm"] = self._firm(con)
            state["revision"] = int(
                con.execute("SELECT value FROM meta WHERE key = 'revision'").fetchone()[0])
        return state

    def get(self, collection: str, record_id: str) -> dict:
        _model(collection)
        with self.db.read() as con:
            row = con.execute(f"SELECT * FROM {collection} WHERE id = ?", (record_id,)).fetchone()
        if row is None:
            raise NotFound("Record not found")
        return self._row(row)

    def save(self, collection: str, record_id: str, data: dict, user: str) -> dict:
        with self.db.write() as con:
            record = self._save(con, collection, record_id, data)
            self._touch(con, user, "save", collection, record_id)
        return record

    def delete(self, collection: str, record_id: str, user: str) -> None:
        _model(collection)
        with self.db.write() as con:
            if con.execute(f"DELETE FROM {collection} WHERE id = ?", (record_id,)).rowcount == 0:
                raise NotFound("Record not found")
            self._touch(con, user, "delete", collection, record_id)

    def save_firm(self, data: dict, user: str) -> dict:
        with self.db.write() as con:
            firm = self._save_firm(con, data)
            self._touch(con, user, "save", "firm")
        return firm

    def plan(self, month: str, user: str) -> int:
        with self.db.write() as con:
            tasks = domain.plan_month(month, self._list(con, "clients"), self._list(con, "tasks"))
            for task in tasks:
                self._save(con, "tasks", task["id"], task)
            if tasks:
                self._touch(con, user, "plan", "tasks", month)
        return len(tasks)

    def add_sample(self, today, user: str) -> int:
        with self.db.write() as con:
            for name in COLLECTIONS:
                if con.execute(f"SELECT 1 FROM {name} WHERE sample = 1 LIMIT 1").fetchone():
                    raise Conflict("Sample data is already loaded")
            count = 0
            for name, records in domain.sample_data(today).items():
                for record in records:
                    self._save(con, name, record["id"], record)
                    count += 1
            self._touch(con, user, "sample-add", "all")
        return count

    def remove_sample(self, user: str) -> int:
        with self.db.write() as con:
            count = sum(con.execute(f"DELETE FROM {name} WHERE sample = 1").rowcount
                        for name in COLLECTIONS)
            self._touch(con, user, "sample-remove", "all")
        return count

    def restore(self, backup, user: str) -> dict:
        """Merge a backup file (from this app or the old HTML tool) into the database.

        Bad records are skipped and reported rather than failing the whole file.
        """
        if not isinstance(backup, dict) or not any(
                isinstance(backup.get(k), list) for k in COLLECTIONS):
            raise Invalid("That file is not a valid backup")
        restored, skipped = 0, []
        with self.db.write() as con:
            for name in COLLECTIONS:
                items = backup.get(name)
                if not isinstance(items, list):
                    continue
                for item in items:
                    record_id = item.get("id") if isinstance(item, dict) else None
                    try:
                        self._save(con, name, record_id, item)
                        restored += 1
                    except StoreError as error:
                        skipped.append(f"{name}/{record_id}: {error}")
            if isinstance(backup.get("firm"), dict) and backup["firm"]:
                try:
                    self._save_firm(con, backup["firm"])
                except StoreError as error:
                    skipped.append(f"firm: {error}")
            self._touch(con, user, "restore", "all")
        return {"restored": restored, "skipped": skipped}
