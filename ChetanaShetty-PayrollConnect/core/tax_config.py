"""Central, version-controlled income-tax configuration.

No tax rate, slab or limit is hard-coded anywhere else in the application: every
statutory number is read from ``tax_configs/*.json`` through this module.

A configuration can be *loaded* without approval (so it can be reviewed), but the tax
and TDS engines refuse to compute with it until a CA has approved it
(see ``TaxConfigRegistry.require_approved``).
"""
from __future__ import annotations

import hashlib
import json
import sys
from decimal import Decimal
from pathlib import Path
from typing import Callable, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from .fy import year_code as make_year_code


class ConfigError(Exception):
    """Missing, invalid or unapproved statutory configuration."""


class Slab(BaseModel):
    upto: Optional[Decimal] = None   # None = no upper limit
    rate: Decimal


class SurchargeBand(BaseModel):
    above: Decimal
    rate: Decimal


class Rebate(BaseModel):
    income_limit: Decimal
    max_rebate: Decimal
    marginal_relief: bool = False
    residents_only: bool = True


class RegimeConfig(BaseModel):
    slabs: dict[str, list[Slab]]
    standard_deduction: Decimal
    rebate: Rebate
    surcharge: list[SurchargeBand] = Field(default_factory=list)
    allow_hra_exemption: bool = False
    allow_professional_tax: bool = False
    allow_house_property_loss: bool = False
    allow_chapter_via: list[str] = Field(default_factory=list)
    employer_nps_limit_pct: Decimal = Decimal("10")
    deduction_limits: dict[str, Decimal] = Field(default_factory=dict)

    @field_validator("slabs")
    @classmethod
    def _check_slabs(cls, value: dict[str, list[Slab]]):
        if not value:
            raise ValueError("at least one slab table is required")
        for name, slabs in value.items():
            if not slabs or slabs[-1].upto is not None:
                raise ValueError(f"slab table '{name}' must end with an open-ended slab (upto=null)")
            last = Decimal("-1")
            for s in slabs[:-1]:
                if s.upto is None or s.upto <= last:
                    raise ValueError(f"slab table '{name}' limits must be strictly increasing")
                last = s.upto
            for s in slabs:
                if s.rate < 0 or s.rate > 100:
                    raise ValueError("slab rate must be between 0 and 100")
        return value

    def slab_table(self, age_category: str) -> list[Slab]:
        if "all" in self.slabs:
            return self.slabs["all"]
        return self.slabs.get(age_category) or self.slabs["normal"]

    def limit(self, key: str) -> Decimal:
        if key not in self.deduction_limits:
            raise ConfigError(f"Deduction limit '{key}' is not configured for this regime")
        return self.deduction_limits[key]


class Rounding(BaseModel):
    total_income_nearest: int = 10
    tax_nearest: int = 10


class PanMissing(BaseModel):
    apply: bool = True
    minimum_rate: Decimal = Decimal("20")
    cess_on_206aa: bool = False


class Verification(BaseModel):
    verified_on: str
    verified_by: str
    notes: str = ""


class TaxConfig(BaseModel):
    schema_version: str
    year_code: str
    start_year: int
    law: str
    effective_date: str
    config_version: str
    salary_tds_section: str
    statutory_references: dict[str, str]
    official_sources: list[str]
    verification: Verification
    approval_status: str = "pending_ca_approval"
    default_regime: str = "new"
    cess_rate: Decimal
    senior_age: int = 60
    super_senior_age: int = 80
    rounding: Rounding = Rounding()
    pan_missing: PanMissing = PanMissing()
    excess_employer_contribution_limit: Decimal = Decimal("750000")
    regimes: dict[str, RegimeConfig]

    # populated by the loader, not by the JSON file
    file_hash: str = ""
    source_file: str = ""

    @model_validator(mode="after")
    def _check(self):
        if self.year_code != make_year_code(self.start_year):
            raise ValueError(f"year_code {self.year_code} does not match start_year {self.start_year}")
        for regime in ("new", "old"):
            if regime not in self.regimes:
                raise ValueError(f"regime '{regime}' missing")
        if self.default_regime not in self.regimes:
            raise ValueError("default_regime must be 'new' or 'old'")
        if not self.statutory_references or not self.official_sources:
            raise ValueError("statutory references and official sources are mandatory")
        return self

    def regime(self, name: str) -> RegimeConfig:
        try:
            return self.regimes[name]
        except KeyError as exc:
            raise ConfigError(f"Unknown regime {name!r}") from exc

    @property
    def calc_version(self) -> str:
        return f"{self.year_code}/v{self.config_version}/{self.file_hash[:10]}"


def config_dir() -> Path:
    """tax_configs/ next to the source tree, or inside the PyInstaller bundle."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / "tax_configs"


def load_config_file(path: Path) -> TaxConfig:
    raw = path.read_bytes()
    try:
        data = json.loads(raw.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigError(f"{path.name}: invalid JSON ({exc})") from exc
    try:
        cfg = TaxConfig.model_validate(data)
    except Exception as exc:  # pydantic ValidationError
        raise ConfigError(f"{path.name}: {exc}") from exc
    cfg.file_hash = hashlib.sha256(raw).hexdigest()
    cfg.source_file = path.name
    return cfg


ApprovalLookup = Callable[[str, str], Optional[dict]]
"""(year_code, file_hash) -> approval record dict or None"""


class TaxConfigRegistry:
    def __init__(self, directory: Path | None = None, approval_lookup: ApprovalLookup | None = None):
        self.directory = directory or config_dir()
        self.approval_lookup = approval_lookup
        self.configs: dict[str, TaxConfig] = {}
        self.errors: dict[str, str] = {}
        self.reload()

    def reload(self) -> None:
        self.configs.clear()
        self.errors.clear()
        if not self.directory.exists():
            return
        for path in sorted(self.directory.glob("*.json")):
            if path.name == "schema.json":
                continue
            try:
                cfg = load_config_file(path)
                self.configs[cfg.year_code] = cfg
            except ConfigError as exc:
                self.errors[path.name] = str(exc)

    def available_years(self) -> list[int]:
        return sorted(c.start_year for c in self.configs.values())

    def get(self, start_year: int) -> TaxConfig:
        code = make_year_code(start_year)
        if code not in self.configs:
            raise ConfigError(
                f"No statutory configuration for {code}. Tax computation for this year is disabled "
                f"until a verified configuration file is added to tax_configs/.")
        return self.configs[code]

    def approval(self, cfg: TaxConfig) -> Optional[dict]:
        if self.approval_lookup is None:
            return None
        return self.approval_lookup(cfg.year_code, cfg.file_hash)

    def is_approved(self, cfg: TaxConfig) -> bool:
        rec = self.approval(cfg)
        return bool(rec and rec.get("status") == "approved")

    def require_approved(self, start_year: int) -> TaxConfig:
        cfg = self.get(start_year)
        if not self.is_approved(cfg):
            raise ConfigError(
                f"Tax configuration {cfg.year_code} (version {cfg.config_version}) has not been approved "
                f"by a CA. Review and approve it under Tax Configuration before computing TDS.")
        return cfg


def export_json_schema(path: Path) -> None:
    schema = TaxConfig.model_json_schema()
    path.write_text(json.dumps(schema, indent=2), encoding="utf-8")
