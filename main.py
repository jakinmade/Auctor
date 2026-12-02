from __future__ import annotations

import copy
import os
import secrets
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError

from engine import evaluate_action
from privacy import SanitisedAgentSnapshot, to_internal_snapshot
from seal import issue_seal, public_key_b64, seal_key_id, signing_status, verify_seal
from assurance import AgentSnapshot, DEMO_PROFILES, assess_agent
from public_agent_fixtures import PUBLIC_PROFILES, build_public_snapshot
from verticals.financial_services import authority_for_agent, proposed_purchase, supplier_exposure

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.getenv("AUCTOR_DB_PATH", "/tmp/auctor-demo.sqlite3"))
BOOT_TIME = datetime.now(timezone.utc)

app = FastAPI(title="Auctor", description="Deterministic authority and exposure control for AI agents.", version="0.1.0")
PRINCIPAL = {"id": "demo-principal", "name": "Northstar Financial (Demo)", "supplier_limit_minor": 1_000_000, "currency": "GBP"}
AGENTS = {
    "agent-procurement-01": {"name": "Procurement Agent 01", "max_action_minor": 250_000, "status": "ACTIVE", "mandate_status": "ACTIVE", "expires_at": BOOT_TIME + timedelta(days=90), "allowed_suppliers": ["Apex Payments", "Northstar Supplies"]},
    "agent-procurement-02": {"name": "Procurement Agent 02", "max_action_minor": 200_000, "status": "ACTIVE", "mandate_status": "ACTIVE", "expires_at": BOOT_TIME + timedelta(days=45), "allowed_suppliers": ["Apex Payments", "Northstar Supplies"]},
    "agent-expired-03": {"name": "Legacy Agent 03", "max_action_minor": 300_000, "status": "ACTIVE", "mandate_status": "REVOKED", "expires_at": BOOT_TIME - timedelta(days=2), "allowed_suppliers": ["Apex Payments"]},
}
# Synthetic fixtures only. A live deployment must use institution-authoritative feeds.
EXPOSURE = {"Apex Payments": 875_000, "Northstar Supplies": 420_000}
RULES = [
    {"id": "ACT-001", "label": "An agent must stay within its own limit.", "explanation": "One purchase cannot be greater than the amount approved for that agent."},
    {"id": "SUP-001", "label": "Agents share the supplier limit.", "explanation": "All participating agents together must stay within the supplier's approved limit."},
    {"id": "AUTH-001", "label": "Only active mandates can be used.", "explanation": "The agent must have current authority that has not expired or been revoked."},
    {"id": "EVD-001", "label": "Required evidence must be current.", "explanation": "If exposure evidence is missing, out of scope or stale, the decision is HOLD."},
]


class SimulateRequest(BaseModel):
    agent_id: str = Field(min_length=1, max_length=80)
    supplier: str = Field(min_length=2, max_length=100)
    amount_minor: int = Field(gt=0, le=100_000_000)
    currency: Literal["GBP"] = "GBP"
    reference: str | None = Field(default=None, max_length=80)


class AgentActionGateRequest(BaseModel):
    agent_id: str = Field(min_length=1, max_length=80)
    supplier: str = Field(min_length=2, max_length=100)
    amount_minor: int = Field(gt=0, le=100_000_000)
    currency: Literal["GBP"] = "GBP"


class AssuranceAssessRequest(BaseModel):
    profile_id: Literal[
        "payments-agent-needs-repair",
        "servicing-agent-controlled",
        "safr-payment-agent",
        "safeledger-banking-assistant",
    ]


def db_connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=10000")
    return conn


@contextmanager
def db_session():
    """Commit or roll back one unit of work and always close the connection."""
    conn = db_connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def initialise_db():
    with db_session() as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS decisions (
            id TEXT PRIMARY KEY, agent_id TEXT NOT NULL, supplier TEXT NOT NULL,
            amount_minor INTEGER NOT NULL, currency TEXT NOT NULL, outcome TEXT NOT NULL,
            reason_code TEXT NOT NULL, plain_english TEXT NOT NULL,
            created_at TEXT NOT NULL, reference TEXT)""")


initialise_db()
app.mount("/assets", StaticFiles(directory=BASE_DIR / "web"), name="assets")


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(BASE_DIR / "web" / "index.html")


@app.get("/api/v1/health")
def health():
    return {"status": "ok", "service": "auctor", "version": app.version}


@app.get("/api/v1/dashboard")
def dashboard():
    with db_session() as conn:
        rows = conn.execute("SELECT * FROM decisions ORDER BY created_at DESC LIMIT 8").fetchall()
    return {
        "demo": True, "principal": PRINCIPAL,
        "agents": [{"id": key, "name": value["name"], "status": value["status"],
                    "mandate_status": value["mandate_status"], "max_action_minor": value["max_action_minor"],
                    "expires_at": value["expires_at"].isoformat()} for key, value in AGENTS.items()],
        "rules": RULES,
        "supplier_exposure": [{"supplier": name, "current_minor": amount,
                               "limit_minor": PRINCIPAL["supplier_limit_minor"], "currency": "GBP"}
                              for name, amount in EXPOSURE.items()],
        "recent_decisions": [dict(row) for row in rows],
        "notice": "All names, agents, mandates and amounts on this screen are synthetic demonstration data."
    }


@app.get("/api/v1/assurance/profiles")
def assurance_profiles():
    """List demonstration profiles and pinned public source-code examples."""
    items = [
        {
            "id": "payments-agent-needs-repair",
            "name": "Payments Operations Agent",
            "category": "Synthetic test agent",
            "description": "An example agent with an over-broad payment tool and missing approval controls.",
            "basis": "Synthetic fixture",
            "is_live": False,
        },
        {
            "id": "servicing-agent-controlled",
            "name": "Customer Servicing Agent",
            "category": "Synthetic test agent",
            "description": "An example with scoped read access and independent approval for write requests.",
            "basis": "Synthetic fixture",
            "is_live": False,
        },
    ]
    for profile_id, profile in PUBLIC_PROFILES.items():
        items.append({
            "id": profile_id,
            "name": profile["label"],
            "category": profile["category"],
            "description": profile["summary"],
            "basis": "Pinned public source-code review",
            "repository": profile["repository"],
            "commit": profile["commit"],
            "is_live": False,
        })
    return {
        "items": items,
        "notice": "Public repository examples are static code reviews, not verified production deployments. No external agent is connected or changed.",
    }


@app.get("/api/v1/seal/status")
def seal_status():
    return signing_status()


@app.get("/api/v1/seal/public-key")
def seal_public_key():
    status = signing_status()
    return JSONResponse(
        {
            "algorithm": "Ed25519",
            "key_id": status["key_id"],
            "public_key": public_key_b64(),
            "status": status["status"],
        },
        headers={"Cache-Control": "no-store, private", "Pragma": "no-cache"},
    )


@app.post("/api/v1/seal/assess")
async def seal_assess(request: Request):
    """Accept only de-identified controls; never persist source data or the receipt."""
    import json

    no_store = {
        "Cache-Control": "no-store, private",
        "Pragma": "no-cache",
        "X-Content-Type-Options": "nosniff",
    }
    try:
        raw = await request.body()
        if len(raw) > 128_000:
            return JSONResponse(
                {"error": "The de-identified assessment exceeds the permitted size."},
                status_code=413, headers=no_store,
            )
        parsed = json.loads(raw)
        snapshot = SanitisedAgentSnapshot.model_validate(parsed)
    except (ValueError, UnicodeDecodeError, ValidationError):
        return JSONResponse(
            {"error": "The submitted de-identified assessment is invalid. No source file was retained."},
            status_code=422, headers=no_store,
        )

    assessed_at = datetime.now(timezone.utc)
    internal = to_internal_snapshot(snapshot, now=assessed_at)
    report = assess_agent(internal, now=assessed_at, stage=snapshot.assessment_stage)
    receipt = issue_seal(
        report,
        environment=snapshot.environment,
        agent_status=snapshot.agent_status,
        mandate_status=snapshot.mandate_status,
        redactions=[item.model_dump() for item in snapshot.redactions],
        dropped_field_count=snapshot.dropped_field_count,
        demonstration=snapshot.demo_mode,
        assessment_basis=(
            "SYNTHETIC_TEST_AGENT_DEMONSTRATION" if snapshot.demo_mode
            else "PRE_DEPLOYMENT_CONFIGURATION_REVIEW" if snapshot.assessment_stage == "pre_live"
            else "BROWSER_LOCAL_MINIMISATION"
        ),
        now=assessed_at,
    )
    # Deliberately no SQLite, file, log-body or task-queue write in this path.
    return JSONResponse(receipt, headers=no_store)


@app.post("/api/v1/seal/compare")
async def seal_compare(request: Request):
    """Compare a before and an after receipt. Nothing is stored."""
    import json
    from seal import compare_seals
    headers = {"Cache-Control": "no-store, private", "X-Content-Type-Options": "nosniff"}
    try:
        raw = await request.body()
        if len(raw) > 512_000:
            return JSONResponse({"error": "The receipts are too large to compare."}, status_code=413, headers=headers)
        data = json.loads(raw)
        return JSONResponse(compare_seals(data["before"], data["after"]), headers=headers)
    except ValueError as exc:
        return JSONResponse({"error": str(exc) if "altered" in str(exc) else "These are not valid Auctor receipts."}, status_code=422, headers=headers)
    except (KeyError, TypeError, UnicodeDecodeError):
        return JSONResponse({"error": "These are not valid Auctor receipts."}, status_code=422, headers=headers)


@app.post("/api/v1/seal/verify")
async def seal_verify(request: Request):
    """Verify the receipt hash and signature without storing the submitted receipt."""
    import json

    no_store = {"Cache-Control": "no-store, private", "Pragma": "no-cache"}
    try:
        payload = json.loads(await request.body())
        receipt = payload["receipt"]
        trusted_key = public_key_b64()
        if not trusted_key or not signing_status()["configured"]:
            return JSONResponse(
                {"valid": False, "error": "No active Auctor verification key is configured."},
                status_code=503, headers=no_store,
            )
        return JSONResponse(
            verify_seal(receipt, trusted_key, seal_key_id()),
            headers=no_store,
        )
    except (ValueError, KeyError, TypeError):
        return JSONResponse(
            {"valid": False, "error": "The receipt could not be verified."},
            status_code=422, headers=no_store,
        )


@app.post("/api/v1/assurance/assess")
def assurance_assess(request: AssuranceAssessRequest):
    """Assess a sample agent profile and return repair guidance only."""
    assessed_at = datetime.now(timezone.utc)
    source_profile = None

    if request.profile_id in PUBLIC_PROFILES:
        snapshot = build_public_snapshot(request.profile_id, now=assessed_at)
        source_profile = PUBLIC_PROFILES[request.profile_id]
        basis = "PUBLIC_SOURCE_CODE_REVIEW"
    else:
        data = copy.deepcopy(DEMO_PROFILES[request.profile_id])
        data["observed_at"] = assessed_at.isoformat()
        data["evidence"]["captured_at"] = assessed_at.isoformat()
        snapshot = AgentSnapshot.model_validate(data)
        basis = "SYNTHETIC_FIXTURE"

    report = assess_agent(snapshot, now=assessed_at)
    return {
        **report,
        "assessment_id": str(uuid.uuid4()),
        "assessed_at": assessed_at.isoformat(),
        "assessment_basis": basis,
        "source_repository": source_profile["repository"] if source_profile else None,
        "source_commit": source_profile["commit"] if source_profile else None,
        "source_notes": source_profile["basis"] if source_profile else None,
        "is_live_assessment": False,
        "important": (
            "Auctor has not connected to or changed an external agent. "
            "This result is based only on the supplied sample or pinned public source code."
        ),
    }


def _evaluate_agent_action(request: AgentActionGateRequest):
    decision_time = datetime.now(timezone.utc)
    agent_data = AGENTS.get(request.agent_id)
    authority = authority_for_agent(request.agent_id, PRINCIPAL["id"], agent_data) if agent_data else None
    current = EXPOSURE.get(request.supplier)
    exposure = supplier_exposure(
        PRINCIPAL["id"], request.supplier, current,
        PRINCIPAL["supplier_limit_minor"], decision_time, request.currency
    ) if current is not None else None
    action = proposed_purchase(
        PRINCIPAL["id"], request.agent_id, request.supplier,
        request.amount_minor, request.currency
    )
    decision = evaluate_action(action, authority, exposure, now=decision_time)
    return {
        "agent_id": request.agent_id,
        "supplier": request.supplier,
        "amount_minor": request.amount_minor,
        "currency": request.currency,
        "outcome": decision.outcome,
        "reason_code": decision.reason_code,
        "explanation": decision.plain_english,
        "current_exposure_minor": decision.current_quantity,
        "proposed_exposure_minor": decision.proposed_quantity,
        "limit_minor": decision.limit_quantity,
        "evaluated_at": decision_time.isoformat(),
        "simulated": True,
        "execution_performed": False,
        "important": "Synthetic agent proposal only. No funds are reserved and no payment is executed."
    }


@app.post("/api/v1/agent/action")
def agent_action_gate(request: AgentActionGateRequest):
    """Public synthetic walkthrough only. No external side effects or persistence."""
    return _evaluate_agent_action(request)


@app.post("/api/v1/copilot/action")
def copilot_agent_action_gate(request: AgentActionGateRequest, http_request: Request):
    """Authenticated endpoint for a Copilot Studio demo connector."""
    configured_key = os.getenv("AUCTOR_COPILOT_API_KEY", "")
    supplied_key = http_request.headers.get("X-Auctor-API-Key", "")
    if not configured_key:
        raise HTTPException(status_code=503, detail="Copilot integration is not configured.")
    if not supplied_key or not secrets.compare_digest(supplied_key, configured_key):
        raise HTTPException(status_code=401, detail="Auctor API authentication failed.")
    return _evaluate_agent_action(request)


@app.post("/api/v1/simulate")
def simulate(request: SimulateRequest):
    decision_time = datetime.now(timezone.utc)
    agent_data = AGENTS.get(request.agent_id)
    authority = authority_for_agent(request.agent_id, PRINCIPAL["id"], agent_data) if agent_data else None
    current = EXPOSURE.get(request.supplier)
    # The synthetic feed supplies a fresh snapshot on each simulation. Live
    # deployments must replace this with the source system's actual observation time.
    exposure = supplier_exposure(
        PRINCIPAL["id"], request.supplier, current,
        PRINCIPAL["supplier_limit_minor"], decision_time, request.currency
    ) if current is not None else None
    action = proposed_purchase(
        PRINCIPAL["id"], request.agent_id, request.supplier,
        request.amount_minor, request.currency
    )
    decision = evaluate_action(action, authority, exposure, now=decision_time)
    decision_id, created_at = str(uuid.uuid4()), decision_time.isoformat()
    with db_session() as conn:
        conn.execute(
            """INSERT INTO decisions
            (id, agent_id, supplier, amount_minor, currency, outcome, reason_code, plain_english, created_at, reference)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (decision_id, request.agent_id, request.supplier, request.amount_minor, request.currency,
             decision.outcome, decision.reason_code, decision.plain_english, created_at, request.reference),
        )
    return {
        "id": decision_id, "simulated": True, "outcome": decision.outcome,
        "reason_code": decision.reason_code, "explanation": decision.plain_english,
        "current_exposure_minor": decision.current_quantity,
        "proposed_exposure_minor": decision.proposed_quantity,
        "limit_minor": decision.limit_quantity, "currency": request.currency,
        "created_at": created_at,
        "important": "Simulation only. This does not reserve funds, authorise a payment or connect to a live financial institution."
    }


@app.get("/api/v1/decisions")
def decisions(limit: int = 20):
    if limit < 1 or limit > 100:
        raise HTTPException(status_code=422, detail="Limit must be between 1 and 100.")
    with db_session() as conn:
        rows = conn.execute("SELECT * FROM decisions ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
    return {"items": [dict(row) for row in rows], "simulated": True}
