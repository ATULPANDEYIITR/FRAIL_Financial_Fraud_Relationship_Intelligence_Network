"""HTTP API and application factory for the FRAIL analyst workspace."""
from __future__ import annotations

import csv
import hmac
import io
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from .config import Settings
from .database import Database
from .engine import analyse_transactions, build_network, build_summary
from .intelligence import build_account_profile, build_advanced_analytics
from .schemas import CaseCreate, CaseUpdate, TransactionBulk, TransactionCreate
from .seed import seed_demo_data

STATIC_DIR = Path(__file__).resolve().parent / "static"


def create_app(settings: Settings | None = None, database: Database | None = None) -> FastAPI:
    config = settings or Settings.from_env()
    config.validate()
    db = database or Database(config.database_path)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        db.initialize()
        if config.demo_seed and db.count_transactions() == 0:
            seed_demo_data(db)
        yield

    application = FastAPI(
        title="FRAIL | Financial Fraud Relationship Intelligence Network",
        description="Explainable transaction-risk triage and account-relationship analysis.",
        version="1.0.0",
        docs_url=None if config.app_env == "production" else "/docs",
        redoc_url=None,
        openapi_url=None if config.app_env == "production" else "/openapi.json",
        lifespan=lifespan,
    )
    application.state.settings = config
    application.state.database = db

    if config.cors_origins:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=list(config.cors_origins),
            allow_credentials=False,
            allow_methods=["GET", "POST", "PATCH"],
            allow_headers=["Content-Type", "X-API-Key"],
            max_age=600,
        )

    @application.middleware("http")
    async def security_headers(request: Request, call_next):
        content_length = request.headers.get("content-length")
        if content_length:
            try:
                if int(content_length) > 2_000_000:
                    return HTMLResponse("Request body too large", status_code=413)
            except ValueError:
                return HTMLResponse("Invalid content length", status_code=400)
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if request.url.scheme == "https":
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
            "connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'",
        )
        response.headers.setdefault("Cache-Control", "no-store" if request.url.path.startswith("/api/") else "no-cache")
        return response

    def require_api_access(x_api_key: Annotated[str | None, Header()] = None) -> None:
        if config.api_key and not hmac.compare_digest((x_api_key or "").encode("utf-8"), config.api_key.encode("utf-8")):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="A valid X-API-Key is required.")

    def all_analysed(limit: int = 10_000) -> list[dict[str, Any]]:
        raw = db.list_transactions(limit=limit)
        return analyse_transactions(raw, high_value_threshold=config.high_value_threshold)

    @application.get("/", response_class=HTMLResponse, include_in_schema=False)
    def dashboard() -> str:
        return (STATIC_DIR / "index.html").read_text(encoding="utf-8")

    @application.get("/api/health")
    def health() -> dict[str, str]:
        db.count_transactions()
        return {"status": "ok", "service": "frail", "version": application.version}

    @application.get("/api/settings")
    def public_settings() -> dict[str, Any]:
        return {
            "api_key_required": bool(config.api_key),
            "alert_threshold": config.risk_alert_threshold,
            "high_value_threshold": config.high_value_threshold,
            "environment": config.app_env,
            "model_type": "explainable_rules_v1",
        }

    @application.get("/api/summary", dependencies=[Depends(require_api_access)])
    def summary() -> dict[str, Any]:
        analysed = all_analysed()
        network = build_network(analysed)
        return build_summary(analysed, network, alert_threshold=config.risk_alert_threshold)

    @application.get("/api/transactions", dependencies=[Depends(require_api_access)])
    def transactions(
        limit: int = Query(default=100, ge=1, le=1000),
        risk: str = Query(default="all", pattern="^(all|low|medium|high|flagged)$"),
        q: str = Query(default="", max_length=80),
    ) -> dict[str, Any]:
        analysed = all_analysed()
        if risk == "flagged":
            analysed = [item for item in analysed if item["risk_score"] >= config.risk_alert_threshold]
        elif risk != "all":
            analysed = [item for item in analysed if item["risk_level"] == risk]
        if q:
            needle = q.casefold()
            analysed = [
                item for item in analysed
                if needle in item["sender_account"].casefold()
                or needle in item["receiver_account"].casefold()
                or needle in item["id"].casefold()
                or needle in item["channel"].casefold()
            ]
        return {"items": analysed[:limit], "count": len(analysed)}

    @application.get("/api/alerts", dependencies=[Depends(require_api_access)])
    def alerts(limit: int = Query(default=50, ge=1, le=500)) -> dict[str, Any]:
        flagged = [item for item in all_analysed() if item["risk_score"] >= config.risk_alert_threshold]
        return {"items": flagged[:limit], "count": len(flagged)}

    @application.get("/api/network", dependencies=[Depends(require_api_access)])
    def network(limit: int = Query(default=500, ge=1, le=2000)) -> dict[str, Any]:
        analysed = all_analysed(limit=limit)
        return build_network(analysed)

    @application.get("/api/analytics", dependencies=[Depends(require_api_access)])
    def analytics(days: int = Query(default=30, ge=1, le=365)) -> dict[str, Any]:
        return build_advanced_analytics(all_analysed(), lookback_days=days)

    @application.get("/api/accounts/{account_id}", dependencies=[Depends(require_api_access)])
    def account_profile(account_id: str) -> dict[str, Any]:
        if len(account_id) < 2 or len(account_id) > 64:
            raise HTTPException(status_code=422, detail="Account identifier length must be between 2 and 64 characters.")
        analysed = all_analysed()
        profile = build_account_profile(analysed, account_id)
        if profile is None:
            raise HTTPException(status_code=404, detail="Account not found in the observed transaction network.")
        return profile

    @application.post("/api/transactions", status_code=status.HTTP_201_CREATED,
                      dependencies=[Depends(require_api_access)])
    def create_transaction(payload: TransactionCreate) -> dict[str, Any]:
        created = db.insert_transaction(payload.model_dump(mode="json"))
        analysed = all_analysed()
        return next(item for item in analysed if item["id"] == created["id"])

    @application.post("/api/transactions/bulk", status_code=status.HTTP_201_CREATED,
                      dependencies=[Depends(require_api_access)])
    def bulk_transactions(payload: TransactionBulk) -> dict[str, Any]:
        payloads = [item.model_dump(mode="json") for item in payload.transactions]
        ids = db.insert_transactions(payloads)
        return {"created_count": len(ids), "transaction_ids": ids}

    @application.get("/api/cases", dependencies=[Depends(require_api_access)])
    def cases() -> dict[str, Any]:
        return {"items": db.list_cases()}

    @application.post("/api/cases", status_code=status.HTTP_201_CREATED,
                      dependencies=[Depends(require_api_access)])
    def create_case(payload: CaseCreate) -> dict[str, Any]:
        existing_ids = {item["id"] for item in db.list_transactions(limit=10_000)}
        missing = sorted(set(payload.transaction_ids) - existing_ids)
        if missing:
            raise HTTPException(status_code=422, detail={"message": "Unknown transaction IDs", "ids": missing[:10]})
        return db.create_case(payload.title, payload.transaction_ids, payload.risk_score, payload.notes)

    @application.patch("/api/cases/{case_id}", dependencies=[Depends(require_api_access)])
    def update_case(case_id: str, payload: CaseUpdate) -> dict[str, Any]:
        updated = db.update_case(case_id, payload.status, payload.notes)
        if updated is None:
            raise HTTPException(status_code=404, detail="Case not found")
        return updated

    @application.get("/api/audit", dependencies=[Depends(require_api_access)])
    def audit(limit: int = Query(default=100, ge=1, le=500)) -> dict[str, Any]:
        return {"items": db.list_audit(limit=limit)}

    @application.get("/api/export.csv", dependencies=[Depends(require_api_access)])
    def export_csv() -> StreamingResponse:
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow([
            "transaction_id", "sender_account", "receiver_account", "amount", "currency",
            "occurred_at", "channel", "risk_score", "risk_level", "signal_codes",
        ])
        for item in all_analysed():
            writer.writerow([
                item["id"], item["sender_account"], item["receiver_account"], item["amount"],
                item["currency"], item["occurred_at"], item["channel"], item["risk_score"],
                item["risk_level"], ";".join(signal["code"] for signal in item["signals"]),
            ])
        output.seek(0)
        return StreamingResponse(
            iter([output.getvalue()]), media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=frail-transactions.csv"},
        )

    application.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return application


app = create_app()
