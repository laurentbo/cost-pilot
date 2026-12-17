"""Scan and analysis runs: start one, and follow the history."""

from collections.abc import AsyncIterator
from typing import Annotated, Any

from db.accessors.scan_runs import list_runs
from db.engine import get_session_maker
from fastapi import APIRouter, Depends, HTTPException, Query
from mistralai_capabilities.workflows.client import start_workflow
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from worker.workflows.analyze_spend import AnalyzeSpendInput, AnalyzeSpendWorkflow
from worker.workflows.scan_invoices import ScanInvoicesInput, ScanInvoicesWorkflow

router = APIRouter(tags=["scans"])


async def session_dependency() -> AsyncIterator[AsyncSession]:
    async with get_session_maker()() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(session_dependency)]


class ScanStartRequest(BaseModel):
    months_back: int = Field(default=24, ge=1, le=60)
    max_threads: int = Field(default=300, ge=1, le=1000)


class AnalyzeStartRequest(BaseModel):
    scope_filter: str = "all"


class ScanStartResponse(BaseModel):
    execution_id: str
    kind: str
    status: str = "started"


class ScanRunRead(BaseModel):
    id: str
    kind: str
    status: str
    execution_id: str | None = None
    emails_scanned: int
    subscriptions_found: int
    credits_found: int
    recommendations_found: int
    total_savings_cents: int
    error: str | None = None
    created_at: str
    finished_at: str | None = None

    @classmethod
    def of(cls, row: Any) -> "ScanRunRead":
        return cls(
            id=str(row.id),
            kind=row.kind,
            status=row.status,
            execution_id=row.execution_id,
            emails_scanned=row.emails_scanned,
            subscriptions_found=row.subscriptions_found,
            credits_found=row.credits_found,
            recommendations_found=row.recommendations_found,
            total_savings_cents=row.total_savings_cents,
            error=row.error,
            created_at=row.created_at.isoformat(),
            finished_at=row.finished_at.isoformat() if row.finished_at else None,
        )


@router.post("/scan", operation_id="start_gmail_scan", summary="Start a Gmail invoice scan")
async def start_scan(payload: ScanStartRequest) -> ScanStartResponse:
    run = await start_workflow(
        ScanInvoicesWorkflow,
        ScanInvoicesInput(months_back=payload.months_back, max_threads=payload.max_threads),
        wait_for_result=False,
    )
    return ScanStartResponse(execution_id=run.execution_id, kind="gmail_scan")


@router.post("/analyze", operation_id="start_analysis", summary="Start a spend analysis over the inventory")
async def start_analysis(payload: AnalyzeStartRequest) -> ScanStartResponse:
    run = await start_workflow(
        AnalyzeSpendWorkflow,
        AnalyzeSpendInput(scope_filter=payload.scope_filter),
        wait_for_result=False,
    )
    return ScanStartResponse(execution_id=run.execution_id, kind="analysis")


@router.get("", operation_id="list_scan_runs", summary="The latest scan and analysis runs")
async def list_all(session: SessionDep, limit: Annotated[int, Query(ge=1, le=100)] = 20) -> list[ScanRunRead]:
    rows = await list_runs(session, limit=limit)
    return [ScanRunRead.of(row) for row in rows]


@router.get("/{run_id}", operation_id="get_scan_run", summary="One run of the history")
async def get_run(run_id: str, session: SessionDep) -> ScanRunRead:
    from db.accessors.scan_runs import get_run as get_run_row
    from db.models.scan_run import ScanRun

    row = await get_run_row(session, run_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return ScanRunRead.of(row)
