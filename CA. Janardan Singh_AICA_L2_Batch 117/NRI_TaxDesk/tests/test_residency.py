"""Residential status boundaries and scope of total income."""
import pytest

import NRI_TaxDesk as app

FY = "2025-26"


def decide(service, days, history=(), citizenship="Indian Citizen", **facts):
    """history is a list of (days, status) for the years immediately preceding FY."""
    profile = {"days_current": "" if days is None else str(days), "visit_to_india": "No",
               "left_for_employment": "No", "ship_crew": "No", "indian_income": "0",
               "liable_elsewhere": "Yes", **facts}
    rows = [{"fy": app.fy_shift(FY, -i), "days": str(d), "residential_status": s}
            for i, (d, s) in enumerate(history, 1)]
    return app.ResidencyEngine.determine(service.rulebook(FY), {"citizenship": citizenship},
                                         profile, rows)["status"]


LIVED_HERE = [(365, "Resident")] * 10
LIVED_ABROAD = [(0, "Non-Resident")] * 10


@pytest.mark.parametrize("days, history, expected", [
    (182, LIVED_HERE, "ROR"),
    (181, [(0, "Non-Resident")] * 10, "NR"),
    (60, [(92, "Resident")] * 4 + [(300, "Resident")] * 6, "ROR"),   # 368 days in 4 years
    (60, [(91, "Resident")] * 4 + [(300, "Resident")] * 6, "NR"),    # 364 days
    (59, LIVED_HERE, "NR"),
    (200, LIVED_ABROAD, "RNOR"),
    (200, [(366, "Resident")] + [(0, "Non-Resident")] * 9, "RNOR"),  # 9 of 10 NR
])
def test_basic_and_nor_tests(service, days, history, expected):
    assert decide(service, days, history) == expected


@pytest.mark.parametrize("seven_total, expected", [(729, "RNOR"), (730, "ROR")])
def test_729_day_boundary(service, seven_total, expected):
    history = [(seven_total - 600, "Resident")] + [(100, "Resident")] * 6 \
        + [(0, "Resident")] * 3
    assert decide(service, 200, history) == expected


def test_leaving_for_employment_needs_182_days(service):
    assert decide(service, 150, LIVED_HERE, left_for_employment="Yes") == "NR"
    assert decide(service, 150, LIVED_HERE) == "ROR"


@pytest.mark.parametrize("days, income, expected", [
    (150, "1500000", "NR"),     # visitor, income not above 15 lakh: 182 days
    (150, "1500001", "RNOR"),   # 120-day limb
    (119, "5000000", "NR"),
    (182, "5000000", "ROR"),
])
def test_visiting_citizen(service, days, income, expected):
    history = [(200, "Resident")] * 10
    assert decide(service, days, history, visit_to_india="Yes", indian_income=income) == expected


def test_deemed_resident(service):
    facts = {"indian_income": "1600000", "liable_elsewhere": "No"}
    assert decide(service, 0, **facts) == "RNOR"
    assert decide(service, 0, citizenship="Foreign Citizen", **facts) == "NR"
    assert decide(service, 0, indian_income="1600000", liable_elsewhere="Unsure") == "REVIEW"


def test_missing_facts_are_not_assumed(service):
    assert decide(service, None) == "REVIEW"
    assert decide(service, 100) == "REVIEW"           # 4-year history unknown
    assert decide(service, 200) == "REVIEW"           # ordinary residence unknown
    assert decide(service, 30) == "NR"                # history irrelevant


def test_travel_log_is_gone_and_days_are_entered(service):
    assert "stay" not in app.ENTITIES and "stay" not in app.CASE_CHILD_KEYS
    assert "TravelLog" not in {e.sheet for e in app.ENTITIES.values()}
    assert not hasattr(app.ResidencyEngine, "days_in_year")


def test_old_travel_log_is_converted_to_days_in_india_once(build, service):
    case = build(status="NR")
    service.db.execute("CREATE TABLE travel_stays (id INTEGER PRIMARY KEY, case_id INTEGER, "
                       "arrival TEXT, departure TEXT)")
    for arrival, departure in (("2025-03-30", "2025-04-02"), ("2025-04-02", "2025-04-05"),
                               ("2026-03-31", "2026-04-30")):
        service.db.execute("INSERT INTO travel_stays(case_id, arrival, departure) VALUES (?,?,?)",
                           (case.case_id, arrival, departure))
    service.db.set_setting("travel_logs_migrated", "0")
    service._migrate_travel_logs()
    # both days count once, clipped to the year: 1-5 April 2025 and 31 March 2026 = 6 days
    assert service.profile(case.case_id)["days_current"] == "6"
    service.save_profile(case.case_id, {"days_current": "50", "override_status": "NR",
                                        "override_reason": "x"})
    service._migrate_travel_logs()                       # runs only once
    assert service.profile(case.case_id)["days_current"] == "50"


def test_override_needs_reason_and_is_audited(build, service):
    case = build(status=None)
    with pytest.raises(app.ValidationError, match="reason"):
        service.save_profile(case.case_id, {"override_status": "NR"})
    with pytest.raises(app.AppError, match="not concluded"):
        case.compute()
    service.save_profile(case.case_id, {"override_status": "NR",
                                        "override_reason": "Passport reviewed"})
    assert case.compute()["residential_status"] == "NR"
    assert service.db.one("SELECT * FROM audit_logs WHERE action='OVERRIDE'")


FOREIGN = {"received_in_india": "No", "accrues_in_india": "No", "deemed_accrual": "No"}


@pytest.mark.parametrize("status, item, business, expected", [
    ("ROR", FOREIGN, False, app.ScopeEngine.TAXABLE),
    ("NR", FOREIGN, False, app.ScopeEngine.NOT_TAXABLE),
    ("NR", {**FOREIGN, "received_in_india": "Yes"}, False, app.ScopeEngine.TAXABLE),
    ("NR", {**FOREIGN, "deemed_accrual": "Unsure"}, False, app.ScopeEngine.REVIEW),
    ("RNOR", {**FOREIGN, "controlled_from_india": "Yes"}, True, app.ScopeEngine.TAXABLE),
    ("RNOR", {**FOREIGN, "controlled_from_india": "No"}, True, app.ScopeEngine.NOT_TAXABLE),
    ("NR", {**FOREIGN, "controlled_from_india": "Yes"}, True, app.ScopeEngine.NOT_TAXABLE),
])
def test_scope(status, item, business, expected):
    assert app.ScopeEngine.classify(status, item, business)[0] == expected


def test_unreviewed_income_is_excluded_and_flagged(build):
    case = build()
    case.interest(900000, deemed_accrual="Unsure", received_in_india="No",
                  accrues_in_india="No")
    result = case.compute()
    assert result["total_income"] == 0 and result["provisional"]
    assert any("NOT INCLUDED" in w for w in result["warnings"])
