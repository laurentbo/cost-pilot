"""The analysis: read the whole inventory, propose every credible optimization with amounts.

Also runs on behalf of the user who starts it. The recommendations it saves all cite inventory ids,
and their savings come from the inventory's own annualized amounts.
"""

import datetime
import uuid
from typing import Any

import mistralai.workflows as workflows
from db.models.recommendation import Recommendation
from mistralai.workflows.plugins.mistralai import ChatCompletionRequest, UserMessage, chat_parse_to_model
from pydantic import BaseModel, Field

from worker.workflows.extraction import ANALYSIS_MODEL, ANALYSIS_PROMPT, AnalysisResult
from worker.workflows.spend_math import annualize_cents

_MAX_INVENTORY_CHARS = 60_000

_ALLOWED_ACTIONS = {"cancel", "downgrade", "switch", "consolidate", "renegotiate", "use_up"}
_ALLOWED_CONFIDENCE = {"high", "medium", "low"}


class AnalyzeSpendInput(BaseModel):
    scope_filter: str = Field(default="all", description="all | pro | perso — the slice to analyze")


class AnalyzeSpendOutput(BaseModel):
    run_id: str
    recommendations_found: int
    total_savings_cents: int
    currency: str = "EUR"
    status: str = "done"
    error: str | None = None


class InventoryRow(BaseModel):
    """One inventory entry as the analysis sees it: id, type, and the amounts it may save."""

    id: str
    kind: str  # subscription | credit
    label: str
    amount_cents: int = 0
    periodicity: str = "unknown"
    monthly_payment_cents: int | None = None
    scope: str = "unknown"
    status: str = "unknown"
    detail: str = ""

    @property
    def yearly_cost_cents(self) -> int:
        if self.kind == "credit":
            return (self.monthly_payment_cents or 0) * 12
        return annualize_cents(self.amount_cents, self.periodicity)

    def render(self) -> str:
        parts = [f"id={self.id}", f"type={self.kind}", self.label]
        if self.kind == "credit" and self.monthly_payment_cents is not None:
            parts.append(f"mensualité={self.monthly_payment_cents} centimes/mois")
        elif self.amount_cents:
            parts.append(f"montant={self.amount_cents} centimes/{self.periodicity}")
        parts.append(f"périmètre={self.scope}")
        parts.append(f"statut={self.status}")
        if self.detail:
            parts.append(self.detail)
        return " | ".join(parts)


@workflows.activity(name="analyze-create-run", start_to_close_timeout=datetime.timedelta(seconds=30))
async def create_run() -> str:
    from db.accessors.scan_runs import create_run
    from db.engine import get_session_maker

    async with get_session_maker()() as session:
        run = await create_run(session, "analysis")
        await session.commit()
        return str(run.id)


@workflows.activity(name="analyze-load-inventory", start_to_close_timeout=datetime.timedelta(seconds=30))
async def load_inventory(scope_filter: str) -> list[InventoryRow]:
    """The inventory as structured rows, filtered to the requested scope."""
    from db.accessors.credits import list_credits
    from db.accessors.subscriptions import list_subscriptions
    from db.engine import get_session_maker

    async with get_session_maker()() as session:
        subscriptions = await list_subscriptions(session)
        credits = await list_credits(session)

    rows = [
        InventoryRow(
            id=str(row.id),
            kind="subscription",
            label=f"fournisseur={row.vendor} service={row.service_name}",
            amount_cents=row.amount_cents,
            periodicity=row.periodicity,
            scope=row.scope,
            status=row.status,
            detail=f"catégorie={row.category}",
        )
        for row in subscriptions
    ]
    rows += [
        InventoryRow(
            id=str(row.id),
            kind="credit",
            label=f"nom={row.name} établissement={row.provider}",
            monthly_payment_cents=row.monthly_payment_cents,
            scope=row.scope,
            status=row.status,
            detail=(
                f"reste={row.remaining_principal_cents} taux={row.interest_rate}"
                if row.kind == "loan"
                else f"solde={row.balance_cents} consommé={row.used_cents}"
            ),
        )
        for row in credits
    ]
    return [row for row in rows if scope_filter in ("all", "unknown") or row.scope == scope_filter]


@workflows.activity(
    name="analyze-propose",
    start_to_close_timeout=datetime.timedelta(seconds=240),
    retry_policy_max_attempts=3,
)
async def propose_recommendations(inventory: list[InventoryRow]) -> AnalysisResult:
    rendered = "\n".join(row.render() for row in inventory)[:_MAX_INVENTORY_CHARS]
    request = ChatCompletionRequest(
        model=ANALYSIS_MODEL,
        messages=[UserMessage(content=f"{ANALYSIS_PROMPT}\n\n{rendered}\n\nAnalyse cet inventaire.")],
    )
    return await chat_parse_to_model(AnalysisResult, request)


def bound_savings(proposed: dict[str, Any], rows_by_id: dict[str, InventoryRow]) -> tuple[int, list[str]]:
    """The saving a proposal may claim, and its related ids that exist.

    The model's estimate is kept when the cited rows could plausibly fund it, and capped at their
    combined yearly cost when it exceeds that: a saving above what the rows cost in a year is an
    error, not an opportunity.
    """
    target_id = str(proposed.get("target_id", "")).strip()
    related = [str(rid) for rid in proposed.get("related_ids", []) if rid in rows_by_id and rid != target_id]
    if target_id not in rows_by_id:
        return 0, []
    cited = {target_id, *related}
    ceiling = sum(rows_by_id[rid].yearly_cost_cents for rid in cited)
    estimated = int(proposed.get("estimated_savings_cents") or 0)
    return max(min(estimated, ceiling), 0), related


@workflows.activity(name="analyze-persist", start_to_close_timeout=datetime.timedelta(seconds=60))
async def persist_recommendations(
    run_id: str, proposed: list[dict[str, Any]], inventory: list[InventoryRow]
) -> dict[str, int]:
    """Save the recommendations whose target exists in the inventory; returns counts and savings."""
    from db.accessors.recommendations import save_all
    from db.engine import get_session_maker

    rows_by_id = {row.id: row for row in inventory}
    rows: list[Recommendation] = []
    total_savings = 0
    for item in proposed:
        target_id = str(item.get("target_id", "")).strip()
        if target_id not in rows_by_id:
            continue
        action = item.get("action", "cancel")
        if action not in _ALLOWED_ACTIONS:
            continue
        estimated, related = bound_savings(item, rows_by_id)
        total_savings += estimated
        rows.append(
            Recommendation(
                run_id=uuid.UUID(run_id),
                target_type=rows_by_id[target_id].kind,
                target_id=uuid.UUID(target_id),
                related_ids=related,
                action=action,
                title=str(item.get("title", ""))[:200],
                rationale=str(item.get("rationale", "")),
                estimated_savings_cents=estimated,
                confidence=item.get("confidence", "medium")
                if item.get("confidence") in _ALLOWED_CONFIDENCE
                else "medium",
            )
        )

    async with get_session_maker()() as session:
        await save_all(session, rows)
        await session.commit()
    return {"recommendations_found": len(rows), "total_savings_cents": total_savings}


@workflows.activity(name="analyze-finish-run", start_to_close_timeout=datetime.timedelta(seconds=30))
async def finish_run(
    run_id: str,
    status: str,
    recommendations_found: int = 0,
    total_savings_cents: int = 0,
    error: str | None = None,
) -> None:
    from db.accessors.scan_runs import finish_run as finish
    from db.engine import get_session_maker

    async with get_session_maker()() as session:
        await finish(
            session,
            run_id,
            status=status,
            recommendations_found=recommendations_found,
            total_savings_cents=total_savings_cents,
            error=error,
        )
        await session.commit()


@workflows.workflow.define(name="analyze_spend", on_behalf_of=True)
class AnalyzeSpendWorkflow:
    @workflows.workflow.entrypoint
    async def run(self, data: AnalyzeSpendInput) -> AnalyzeSpendOutput:
        run_id = await create_run()
        error: str | None = None
        try:
            inventory = await load_inventory(data.scope_filter)
            result = await propose_recommendations(inventory)
            counts = await persist_recommendations(
                run_id, [item.model_dump() for item in result.recommendations], inventory
            )
        except Exception as exc:  # noqa: BLE001 - the run must land in the dashboard history either way
            error = f"{type(exc).__name__}: {exc}"
            await finish_run(run_id, "failed", error=error)
            return AnalyzeSpendOutput(
                run_id=run_id,
                recommendations_found=0,
                total_savings_cents=0,
                status="failed",
                error=error,
            )

        await finish_run(
            run_id,
            "done",
            recommendations_found=counts["recommendations_found"],
            total_savings_cents=counts["total_savings_cents"],
        )
        return AnalyzeSpendOutput(
            run_id=run_id,
            recommendations_found=counts["recommendations_found"],
            total_savings_cents=counts["total_savings_cents"],
        )
