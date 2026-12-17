"""The Gmail scan: read invoice-ish threads, extract subscriptions and credits, upsert the inventory.

Runs on behalf of the user who starts it from the dashboard, so the Gmail connector resolves that
user's credentials. Every step is idempotent: a retried activity re-reads an email or re-merges the
same row instead of duplicating it.
"""

import datetime
import json
from typing import Any

import mistralai.workflows as workflows
from db.models.credit import Credit
from db.models.email_evidence import EmailEvidence
from db.models.subscription import Subscription
from mistralai.workflows import Depends
from mistralai.workflows.plugins.mistralai import ChatCompletionRequest, UserMessage, chat_parse_to_model
from mistralai.workflows.plugins.mistralai.connectors import ConnectorClient, connector, uses_connectors
from pydantic import BaseModel, Field

from worker.workflows.extraction import EXTRACTION_MODEL, EXTRACTION_PROMPT, ExtractionResult
from worker.workflows.spend_math import normalize_key

gmail = connector("gmail")

_THREADS_PER_BATCH = 5
_MAX_CHARS_PER_MESSAGE = 6000
_SEARCH_PAGE_SIZE = 50


class ScanInvoicesInput(BaseModel):
    months_back: int = Field(default=24, ge=1, le=60, description="How far back to search Gmail")
    max_threads: int = Field(default=300, ge=1, le=1000, description="Hard cap on threads read")


class ScanInvoicesOutput(BaseModel):
    run_id: str
    emails_scanned: int
    subscriptions_found: int
    credits_found: int
    status: str = "done"
    error: str | None = None


def _tool_json(result: dict[str, Any]) -> Any:
    """The JSON payload of one MCP tool result: the first text content item, parsed."""
    for item in result.get("content", []):
        if item.get("type") == "text":
            return json.loads(item["text"])
    raise ValueError("connector tool returned no text content")


def _gmail_query(days: int) -> str:
    return (
        f"newer_than:{days}d (subject:(facture OR invoice OR abonnement OR subscription"
        " OR renouvellement OR renewal OR receipt OR recu OR échéance OR mensualité))"
    )


def _thread_text(thread: dict[str, Any]) -> str:
    parts: list[str] = []
    for message in thread.get("messages", []):
        header = " ".join(
            str(message.get(key, "")) for key in ("subject", "from", "date") if message.get(key)
        )
        body = str(message.get("plaintextBody") or "")[:_MAX_CHARS_PER_MESSAGE]
        parts.append(f"---\n{header}\n{body}")
    return "\n".join(parts)[: _MAX_CHARS_PER_MESSAGE * _THREADS_PER_BATCH]


@workflows.activity(name="scan-create-run", start_to_close_timeout=datetime.timedelta(seconds=30))
async def create_run(kind: str) -> str:
    from db.accessors.scan_runs import create_run
    from db.engine import get_session_maker

    async with get_session_maker()() as session:
        run = await create_run(session, kind)
        await session.commit()
        return str(run.id)


@workflows.activity(name="scan-search-threads", start_to_close_timeout=datetime.timedelta(seconds=60))
async def search_threads_page(
    query: str, page_token: str | None, client: ConnectorClient = Depends(gmail)
) -> dict[str, Any]:
    arguments: dict[str, Any] = {"query": query, "pageSize": _SEARCH_PAGE_SIZE}
    if page_token:
        arguments["pageToken"] = page_token
    result = await client.call_tool(tool_name="search_threads", arguments=arguments)
    payload = _tool_json(result)
    return {"threads": payload.get("threads", []), "next_page_token": payload.get("nextPageToken")}


@workflows.activity(
    name="scan-extract-batch",
    start_to_close_timeout=datetime.timedelta(seconds=180),
    retry_policy_max_attempts=3,
)
async def extract_batch(
    run_id: str, thread_ids: list[str], client: ConnectorClient = Depends(gmail)
) -> dict[str, Any]:
    """Fetch full threads and extract their subscriptions and credits with one model call."""
    threads: list[dict[str, Any]] = []
    for thread_id in thread_ids:
        result = await client.call_tool(tool_name="get_thread", arguments={"threadId": thread_id})
        threads.append(_tool_json(result))

    extracted = ExtractionResult()
    evidence: list[dict[str, Any]] = []
    for thread in threads:
        messages = thread.get("messages", [])
        text = _thread_text(thread)
        first = messages[0] if messages else {}
        evidence.append(
            {
                "gmail_message_id": str(first.get("id") or thread.get("id") or ""),
                "thread_id": str(thread.get("id") or ""),
                "subject": str(first.get("subject") or ""),
                "sender": str(first.get("from") or ""),
                "received_at": first.get("date"),
                "text": text,
            }
        )
        if not text.strip():
            continue
        request = ChatCompletionRequest(
            model=EXTRACTION_MODEL,
            messages=[UserMessage(content=f"{EXTRACTION_PROMPT}\n\nEmail :\n{text}")],
        )
        result = await chat_parse_to_model(ExtractionResult, request)
        extracted.subscriptions.extend(result.subscriptions)
        extracted.credits.extend(result.credits)

    return {
        "run_id": run_id,
        "extracted": extracted.model_dump(),
        "evidence": [
            {key: value for key, value in item.items() if key != "text"} | {"extracted": extracted.model_dump()}
            for item in evidence
        ],
    }


@workflows.activity(name="scan-persist", start_to_close_timeout=datetime.timedelta(seconds=60))
async def persist_batch(payload: dict[str, Any]) -> dict[str, int]:
    """Upsert one batch's extractions; returns the counts it contributed."""
    from db.accessors.email_evidence import save as save_evidence
    from db.accessors.subscriptions import upsert_from_scan
    from db.engine import get_session_maker

    async with get_session_maker()() as session:
        counts = {"new_subscriptions": 0, "credits_found": 0}
        for item in payload.get("evidence", []):
            received = item.get("received_at")
            await save_evidence(
                session,
                EmailEvidence(
                    run_id=payload["run_id"],
                    gmail_message_id=item["gmail_message_id"],
                    thread_id=item.get("thread_id"),
                    subject=item.get("subject", ""),
                    sender=item.get("sender", ""),
                    extracted=item.get("extracted", {}),
                ),
            )
        for raw in payload.get("extracted", {}).get("subscriptions", []):
            if not raw.get("vendor"):
                continue
            candidate = Subscription(
                vendor_key=normalize_key(raw["vendor"]),
                service_key=normalize_key(raw.get("service_name") or raw["vendor"]),
                vendor=raw["vendor"],
                service_name=raw.get("service_name") or raw["vendor"],
                category=raw.get("category", "other"),
                scope=raw.get("scope", "unknown"),
                status="active" if raw.get("is_recurring", True) else "unknown",
                amount_cents=int(raw.get("amount_cents") or 0),
                currency=raw.get("currency", "EUR"),
                periodicity=raw.get("periodicity", "unknown"),
                source="email",
            )
            _, created = await upsert_from_scan(session, candidate)
            counts["new_subscriptions"] += 1 if created else 0
        for raw in payload.get("extracted", {}).get("credits", []):
            if not raw.get("name"):
                continue
            session.add(
                Credit(
                    kind=raw.get("kind", "loan"),
                    name=raw["name"],
                    provider=raw.get("provider", ""),
                    scope=raw.get("scope", "unknown"),
                    initial_amount_cents=raw.get("initial_amount_cents"),
                    remaining_principal_cents=raw.get("remaining_principal_cents"),
                    monthly_payment_cents=raw.get("monthly_payment_cents"),
                    interest_rate=raw.get("interest_rate"),
                    balance_cents=raw.get("balance_cents"),
                    used_cents=raw.get("used_cents"),
                    source="email",
                )
            )
            counts["credits_found"] += 1
        await session.commit()
    return counts


@workflows.activity(name="scan-finish-run", start_to_close_timeout=datetime.timedelta(seconds=30))
async def finish_run(
    run_id: str,
    status: str,
    emails_scanned: int = 0,
    subscriptions_found: int = 0,
    credits_found: int = 0,
    error: str | None = None,
) -> None:
    from db.accessors.scan_runs import finish_run as finish
    from db.engine import get_session_maker

    async with get_session_maker()() as session:
        await finish(
            session,
            run_id,
            status=status,
            emails_scanned=emails_scanned,
            subscriptions_found=subscriptions_found,
            credits_found=credits_found,
            error=error,
        )
        await session.commit()


@workflows.workflow.define(name="scan_invoices", on_behalf_of=True)
@uses_connectors(gmail)
class ScanInvoicesWorkflow:
    @workflows.workflow.entrypoint
    async def run(self, data: ScanInvoicesInput) -> ScanInvoicesOutput:
        run_id = await create_run("gmail_scan")
        days = data.months_back * 30
        query = _gmail_query(days)

        emails_scanned = 0
        subscriptions_found = 0
        credits_found = 0
        new_subscriptions = 0
        page_token: str | None = None
        error: str | None = None
        try:
            seen_thread_ids: set[str] = set()
            while len(seen_thread_ids) < data.max_threads:
                page = await search_threads_page(query, page_token)
                thread_ids = [str(t["id"]) for t in page["threads"] if t.get("id")]
                fresh = [tid for tid in thread_ids if tid not in seen_thread_ids]
                for batch_start in range(0, len(fresh), _THREADS_PER_BATCH):
                    if len(seen_thread_ids) >= data.max_threads:
                        break
                    batch = fresh[batch_start : batch_start + _THREADS_PER_BATCH]
                    seen_thread_ids.update(batch)
                    batch_payload = await extract_batch(run_id, batch)
                    batch_payload["run_id"] = run_id
                    counts = await persist_batch(batch_payload)
                    emails_scanned += len(batch)
                    subscriptions_found += len(batch_payload["extracted"].get("subscriptions", []))
                    credits_found += len(batch_payload["extracted"].get("credits", []))
                    new_subscriptions += counts["new_subscriptions"]
                page_token = page["next_page_token"]
                if not page_token or not thread_ids:
                    break
        except Exception as exc:  # noqa: BLE001 - the run must land in the dashboard history either way
            error = f"{type(exc).__name__}: {exc}"
            await finish_run(
                run_id,
                "failed",
                emails_scanned=emails_scanned,
                subscriptions_found=subscriptions_found,
                credits_found=credits_found,
                error=error,
            )
            return ScanInvoicesOutput(
                run_id=run_id,
                emails_scanned=emails_scanned,
                subscriptions_found=subscriptions_found,
                credits_found=credits_found,
                status="failed",
                error=error,
            )

        await finish_run(
            run_id,
            "done",
            emails_scanned=emails_scanned,
            subscriptions_found=subscriptions_found,
            credits_found=credits_found,
        )
        return ScanInvoicesOutput(
            run_id=run_id,
            emails_scanned=emails_scanned,
            subscriptions_found=subscriptions_found,
            credits_found=credits_found,
        )
