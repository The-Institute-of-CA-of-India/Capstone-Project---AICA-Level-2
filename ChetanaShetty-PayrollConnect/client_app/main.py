"""Payroll Connect - Client application (employer / HR)."""
from __future__ import annotations

import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from client_app.screens.exchange import ImportApprovedPage, SubmitPage
from ui_common.pages_admin import AuditPage, BackupPage, HelpPage, ReportsPage, SettingsPage
from ui_common.pages_master import CompaniesPage, DashboardPage, EmployeesPage
from ui_common.pages_payroll import ExcelImportPage, PayrollPage
from ui_common.shell import launch

APP_NAME = "client"
APP_TITLE = "Client Application"
PAGES = [DashboardPage, CompaniesPage, EmployeesPage, PayrollPage, ExcelImportPage, SubmitPage, ImportApprovedPage,
         ReportsPage, BackupPage, AuditPage, SettingsPage, HelpPage]


def main() -> int:
    return launch(APP_NAME, APP_TITLE, PAGES, "P")


if __name__ == "__main__":
    sys.exit(main())
