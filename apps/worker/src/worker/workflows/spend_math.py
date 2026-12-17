"""Pure money and dedupe math for the spend scans: no I/O, so it tests without a database."""

import re

_MULTISPACE = re.compile(r"\s+")

_PERIODS_PER_YEAR = {
    "weekly": 52,
    "monthly": 12,
    "quarterly": 4,
    "yearly": 1,
    "one_shot": 0,
    "unknown": 0,
}


def normalize_key(value: str) -> str:
    """The dedupe key form of a vendor or service name: casefolded, single-spaced, trimmed."""
    return _MULTISPACE.sub(" ", value.strip().casefold())


def annualize_cents(amount_cents: int, periodicity: str) -> int:
    """One periodic amount as a yearly cost; a weekly, monthly or quarterly one annualizes, an
    unknown or one-shot one counts as itself (never inflated)."""
    if amount_cents <= 0:
        return 0
    periods = _PERIODS_PER_YEAR.get(periodicity, 0)
    if periods == 0:
        return amount_cents
    return amount_cents * periods


def monthly_cents(amount_cents: int, periodicity: str) -> int:
    """One periodic amount as a monthly cost, rounded; an unknown or one-shot one counts as itself."""
    periods = _PERIODS_PER_YEAR.get(periodicity, 0)
    if periods == 0 or amount_cents <= 0:
        return max(amount_cents, 0)
    return round(amount_cents * periods / 12)


def merge_duplicates(existing_scope: str, existing_status: str, new_scope: str, new_status: str) -> tuple[str, str]:
    """Scope and status after merging a scanned duplicate into a stored row: a decided value on
    either side keeps the stored one, an unknown stored value takes the scanned one."""
    scope = existing_scope if existing_scope != "unknown" else new_scope
    status = existing_status if existing_status != "unknown" else new_status
    return scope, status
