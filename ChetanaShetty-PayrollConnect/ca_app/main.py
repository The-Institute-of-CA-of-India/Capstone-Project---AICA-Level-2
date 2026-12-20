"""Payroll Connect - CA application (multi-client payroll review, TDS and approval)."""
from __future__ import annotations

import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ca_app.screens.packages import ClientPackagesPage
from ca_app.screens.tax import DeclarationsPage, TaxComputationPage, TaxConfigPage
from ui_common.pages_admin import AuditPage, BackupPage, HelpPage, ReportsPage, SettingsPage
from ui_common.pages_master import CompaniesPage, DashboardPage, EmployeesPage
from ui_common.pages_payroll import ExcelImportPage, PayrollPage
from ui_common.shell import launch

APP_NAME = "ca"
APP_TITLE = "CA Application"
PAGES = [DashboardPage, CompaniesPage, ClientPackagesPage, ExcelImportPage, EmployeesPage, DeclarationsPage,
         PayrollPage, TaxComputationPage, ReportsPage, TaxConfigPage, AuditPage, BackupPage, SettingsPage, HelpPage]


def main() -> int:
    return launch(APP_NAME, APP_TITLE, PAGES, "C")


if __name__ == "__main__":
    sys.exit(main())
