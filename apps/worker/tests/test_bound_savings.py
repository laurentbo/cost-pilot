"""Tests for the analysis's savings cap: a recommendation cannot claim more than its rows cost."""

from worker.workflows.analyze_spend import InventoryRow, bound_savings


def _row(row_id: str, kind: str = "subscription", amount: int = 0, periodicity: str = "monthly",
         monthly: int | None = None) -> InventoryRow:
    return InventoryRow(
        id=row_id,
        kind=kind,
        label="x",
        amount_cents=amount,
        periodicity=periodicity,
        monthly_payment_cents=monthly,
    )


def test_unknown_target_saves_nothing():
    rows = {"a": _row("a", amount=1000)}
    assert bound_savings({"target_id": "zzz", "estimated_savings_cents": 9999}, rows) == (0, [])


def test_saving_at_or_below_ceiling_is_kept():
    rows = {"a": _row("a", amount=1000)}  # 1000 x 12 = 12000 / year
    estimate, related = bound_savings({"target_id": "a", "estimated_savings_cents": 6000}, rows)
    assert estimate == 6000
    assert related == []


def test_saving_above_ceiling_is_capped():
    rows = {"a": _row("a", amount=1000)}
    estimate, _ = bound_savings({"target_id": "a", "estimated_savings_cents": 999999}, rows)
    assert estimate == 12000


def test_related_ids_are_kept_only_when_known():
    rows = {"a": _row("a", amount=1000), "b": _row("b", amount=2000)}
    estimate, related = bound_savings(
        {"target_id": "a", "related_ids": ["b", "ghost"], "estimated_savings_cents": 5000}, rows
    )
    assert related == ["b"]
    assert estimate == 5000


def test_ceiling_sums_related_rows():
    rows = {"a": _row("a", amount=1000), "b": _row("b", amount=2000)}
    estimate, _ = bound_savings(
        {"target_id": "a", "related_ids": ["b"], "estimated_savings_cents": 10_000_000}, rows
    )
    assert estimate == (1000 + 2000) * 12


def test_credit_ceiling_uses_monthly_payments():
    rows = {"loan": _row("loan", kind="credit", monthly=25000)}
    estimate, _ = bound_savings({"target_id": "loan", "estimated_savings_cents": 10_000_000}, rows)
    assert estimate == 25000 * 12


def test_negative_estimate_clamps_to_zero():
    rows = {"a": _row("a", amount=1000)}
    estimate, _ = bound_savings({"target_id": "a", "estimated_savings_cents": -500}, rows)
    assert estimate == 0
