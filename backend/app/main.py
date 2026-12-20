from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Dict

from fastapi import FastAPI, Header, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import PROJECT_ROOT, settings
from app.engine.signal_engine import build_earnings_universe, evaluate_issuer_signal
from app.engine.transcript_corpus import EARNINGS_MAP
from app.models import HitlFeedbackRequest, TranscriptQARequest
from app.services.qa_service import answer_transcript_question, verify_access_code
from app.store import (
    get_qa_quota,
    hash_client,
    init_db,
    list_hitl_feedback,
    record_hitl_feedback,
    record_qa_usage,
)
from evals.run_evals import run_eval_suite

FRONTEND_DIR = PROJECT_ROOT / "frontend"


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    init_db()
    yield


app = FastAPI(
    title="Earnings Call & Q&A Signal Engine",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.middleware("http")
async def zero_retention_headers(request: Request, call_next):
    response: Response = await call_next(request)
    response.headers["X-Data-Retention"] = "zero"
    response.headers["X-RBAC-Enforced"] = "true"
    return response


def _is_restricted_role(x_rbac_role: str | None) -> bool:
    return (x_rbac_role or "public").strip().lower() == "restricted"


@app.get("/api/health")
def health() -> Dict[str, Any]:
    return {"status": "ok", "service": "earnings-call-signal-engine", "zero_data_retention": True}


@app.get("/api/universe")
def get_universe(x_rbac_role: str | None = Header(default="public")) -> Dict[str, Any]:
    return build_earnings_universe(include_restricted=_is_restricted_role(x_rbac_role))


@app.get("/api/issuers/{ticker}")
def get_issuer(ticker: str, x_rbac_role: str | None = Header(default="public")) -> Dict[str, Any]:
    sym = ticker.upper()
    if sym not in EARNINGS_MAP:
        raise HTTPException(status_code=404, detail=f"Issuer '{sym}' not found.")
    if EARNINGS_MAP[sym]["restricted"] and not _is_restricted_role(x_rbac_role):
        raise HTTPException(
            status_code=403,
            detail="RBAC Policy Violation: Public Research Analyst role cannot access restricted deal-room issuers.",
        )
    return evaluate_issuer_signal(sym)


@app.get("/api/evals")
def get_evals() -> Dict[str, Any]:
    return run_eval_suite()


@app.get("/api/hitl/feedback")
def get_hitl_feedback() -> Dict[str, Any]:
    rows = list_hitl_feedback(limit=25)
    return {"count": len(rows), "items": rows}


@app.post("/api/hitl/feedback")
def submit_hitl_feedback(req: HitlFeedbackRequest) -> Dict[str, Any]:
    sym = req.ticker.upper()
    if sym not in EARNINGS_MAP:
        raise HTTPException(status_code=404, detail=f"Issuer '{sym}' not found.")
    return record_hitl_feedback(sym, req.quote_id, req.action, req.analyst_note)


@app.post("/api/qa")
def ask_transcript(
    req: TranscriptQARequest,
    request: Request,
    x_rbac_role: str | None = Header(default="public"),
) -> Dict[str, Any]:
    sym = req.ticker.upper()
    if sym not in EARNINGS_MAP:
        raise HTTPException(status_code=404, detail=f"Issuer '{sym}' not found.")
    if EARNINGS_MAP[sym]["restricted"] and not _is_restricted_role(x_rbac_role):
        raise HTTPException(
            status_code=403,
            detail="RBAC Policy Violation: Wall-crossed authorization required for restricted deal room.",
        )
    if not verify_access_code(req.access_code):
        raise HTTPException(status_code=403, detail="Invalid access code.")

    client_ip = request.client.host if request.client else "unknown"
    ua = request.headers.get("user-agent", "unknown")
    c_hash = hash_client(client_ip, ua)
    quota = get_qa_quota(c_hash)
    if quota["user_remaining"] <= 0:
        raise HTTPException(status_code=429, detail="Per-user query limit reached (2 queries max).")
    if quota["global_remaining"] <= 0:
        raise HTTPException(status_code=429, detail="Daily global query cap reached (20/day).")

    issuer = evaluate_issuer_signal(sym)
    result = answer_transcript_question(issuer, req.question)
    record_qa_usage(c_hash, sym)
    return {
        "ticker": sym,
        **result,
        "quota": get_qa_quota(c_hash),
    }


if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
