"""Pure math tests for the scan's dedupe and annualization helpers."""

from worker.workflows.spend_math import annualize_cents, merge_duplicates, monthly_cents, normalize_key


def test_normalize_key_casefolds_and_squashes_spaces():
    assert normalize_key("  NetFlix   INC ") == "netflix inc"
    assert normalize_key("Netflix") == normalize_key("NETFLIX")


def test_annualize_monthly():
    assert annualize_cents(1099, "monthly") == 1099 * 12


def test_annualize_weekly_and_quarterly():
    assert annualize_cents(500, "weekly") == 500 * 52
    assert annualize_cents(3000, "quarterly") == 3000 * 4


def test_annualize_unknown_and_one_shot_count_once():
    assert annualize_cents(4900, "unknown") == 4900
    assert annualize_cents(4900, "one_shot") == 4900


def test_annualize_zero_and_negative():
    assert annualize_cents(0, "monthly") == 0
    assert annualize_cents(-100, "monthly") == 0


def test_monthly_from_yearly():
    assert monthly_cents(12000, "yearly") == 1000


def test_monthly_unknown_is_itself():
    assert monthly_cents(4900, "unknown") == 4900


def test_merge_keeps_decided_values():
    assert merge_duplicates("pro", "active", "perso", "cancelled") == ("pro", "active")


def test_merge_fills_unknown_from_scan():
    assert merge_duplicates("unknown", "unknown", "perso", "active") == ("perso", "active")
