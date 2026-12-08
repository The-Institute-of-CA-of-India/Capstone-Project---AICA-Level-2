"""SQLite connection handling and schema."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE clients (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, type TEXT NOT NULL, staff TEXT NOT NULL,
  pan TEXT NOT NULL, gstin TEXT NOT NULL, phone TEXT NOT NULL, email TEXT NOT NULL,
  services TEXT NOT NULL, fee REAL NOT NULL, since TEXT NOT NULL, address TEXT NOT NULL,
  notes TEXT NOT NULL, sample INTEGER NOT NULL, updated INTEGER NOT NULL);
CREATE TABLE tasks (
  id TEXT PRIMARY KEY, title TEXT NOT NULL, client TEXT NOT NULL, period TEXT NOT NULL,
  due TEXT NOT NULL, staff TEXT NOT NULL, status TEXT NOT NULL, priority TEXT NOT NULL,
  ack TEXT NOT NULL, "doneOn" TEXT NOT NULL, notes TEXT NOT NULL,
  sample INTEGER NOT NULL, updated INTEGER NOT NULL);
CREATE INDEX tasks_plan ON tasks (client, due, title);
CREATE TABLE invoices (
  id TEXT PRIMARY KEY, "no" TEXT NOT NULL UNIQUE, "date" TEXT NOT NULL, client TEXT NOT NULL,
  "desc" TEXT NOT NULL, sac TEXT NOT NULL, fee REAL NOT NULL, gst TEXT NOT NULL,
  supply TEXT NOT NULL, ope REAL NOT NULL, received REAL NOT NULL, "recvDate" TEXT NOT NULL,
  "mode" TEXT NOT NULL, sample INTEGER NOT NULL, updated INTEGER NOT NULL);
CREATE TABLE staff (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, role TEXT NOT NULL, phone TEXT NOT NULL,
  email TEXT NOT NULL, sample INTEGER NOT NULL, updated INTEGER NOT NULL);
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
INSERT INTO meta VALUES ('revision', '0');
CREATE TABLE users (
  id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE COLLATE NOCASE,
  password TEXT NOT NULL, created INTEGER NOT NULL);
CREATE TABLE sessions (
  token TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  expires INTEGER NOT NULL);
CREATE TABLE audit (
  id INTEGER PRIMARY KEY, at INTEGER NOT NULL, user TEXT NOT NULL, action TEXT NOT NULL,
  collection TEXT NOT NULL, record TEXT NOT NULL);
"""


class Database:
    def __init__(self, path: Path):
        self.path = Path(path)

    def _open(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON")
        con.execute("PRAGMA busy_timeout = 10000")
        return con

    def init(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        con = self._open()
        try:
            con.execute("PRAGMA journal_mode = WAL")
            version = con.execute("PRAGMA user_version").fetchone()[0]
            if version > SCHEMA_VERSION:
                raise RuntimeError("Database was created by a newer version of CA Office")
            if version == 0:
                con.executescript(
                    f"BEGIN; {SCHEMA} PRAGMA user_version = {SCHEMA_VERSION}; COMMIT;")
        finally:
            con.close()

    @contextmanager
    def read(self) -> Iterator[sqlite3.Connection]:
        con = self._open()
        try:
            con.execute("BEGIN")  # one consistent snapshot across queries
            yield con
        finally:
            con.close()

    @contextmanager
    def write(self) -> Iterator[sqlite3.Connection]:
        con = self._open()
        try:
            con.execute("BEGIN IMMEDIATE")
            try:
                yield con
            except BaseException:
                con.execute("ROLLBACK")
                raise
            else:
                con.execute("COMMIT")
        finally:
            con.close()

    def backup_to(self, target: Path) -> None:
        source = self._open()
        destination = sqlite3.connect(target)
        try:
            source.backup(destination)
        finally:
            destination.close()
            source.close()
