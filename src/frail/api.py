"""HTTP API and application factory for the FRAIL analyst workspace."""
from __future__ import annotations

import csv
import hmac
import io
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Any
from uuid import UUID

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import __version__
from .config import Settings
from .database import Database
from .engine import analyse_transactions, build_network, build_summary
from .intelligence import build_account_profile, build_advanced_analytics, build_case_evidence_pack
from .schemas import (CaseCreate, CaseUpdate, LoginRequest, PasswordChange, TransactionBulk, TransactionCreate, UserCreate, UserUpdate)
from .paths import find_shortest_observed_path
from .middleware import MAX_REQUEST_BODY_BYTES, RequestSecurityMiddleware
from .ratelimit import RateLimitMiddleware
from .postgres import PostgresStore
from .security import ROLE_PERMISSIONS, hash_password, verify_password
from .seed import seed_demo_data

STATIC_DIR = Path(__file__).resolve().parent / "static"


def create_app(
    settings: Settings | None = None,
    database: Database | None = None,
    postgres_store: PostgresStore | None = None,
) -> FastAPI:
    config = settings or Settings.from_env()
    config.validate()
    db = database or Database(config.database_path)
    pg = postgres_store or (PostgresStore(config.database_url) if config.auth_enabled else None)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        db.initialize()
        if pg is not None:
            pg.initialize()
        if config.demo_seed and db.count_transactions() == 0:
            seed_demo_data(db)
        yield

    application = FastAPI(
        title="FRAIL | Financial Fraud Relationship Intelligence Network",
        description="Explainable transaction-risk triage and account-relationship analysis.",
        version=__version__,
        docs_url=None if config.app_env == "production" else "/docs",
        redoc_url=None,
        openapi_url=None if config.app_env == "production" else "/openapi.json",
        lifespan=lifespan,
    )
    application.state.settings = config
    application.state.database = db
    application.state.postgres = pg

    application.add_middleware(
        RateLimitMiddleware,
        max_requests=config.rate_limit_requests,
        window_seconds=config.rate_limit_window_seconds,
    )

    if config.cors_origins:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=list(config.cors_origins),
            allow_credentials=pg is not None,
            allow_methods=["GET", "POST", "PATCH"],
            allow_headers=["Content-Type", "X-API-Key", "X-CSRF-Token"],
            expose_headers=[
                "Retry-After",
                "X-RateLimit-Limit",
                "X-RateLimit-Remaining",
                "X-RateLimit-Reset",
            ],
            max_age=600,
        )

    application.add_middleware(
        RequestSecurityMiddleware,
        max_body_bytes=MAX_REQUEST_BODY_BYTES,
    )

    def require_api_access(
        request: Request,
        x_api_key: Annotated[str | None, Header()] = None,
    ) -> dict[str, Any]:
        if pg is not None:
            session_token = request.cookies.get("frail_session")
            user = pg.get_session_user(session_token)
            if user is None:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Sign in with an active FRAIL user account.",
                )
            request.state.frail_user = user
            return user

        if config.api_key and not hmac.compare_digest(
            (x_api_key or "").encode("utf-8"), config.api_key.encode("utf-8")
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="A valid X-API-Key is required.",
            )
        return {
            "id": "legacy-api-key",
            "username": "api-key",
            "display_name": "Legacy API Key",
            "role": "admin",
            "is_active": True,
        }

    def require_permission(permission: str):
        def dependency(
            request: Request,
            user: dict[str, Any] = Depends(require_api_access),
        ) -> dict[str, Any]:
            if permission not in ROLE_PERMISSIONS.get(user["role"], frozenset()):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Your FRAIL role does not have permission to perform this action.",
                )
            if pg is not None and request.method not in {"GET", "HEAD", "OPTIONS"}:
                session_token = request.cookies.get("frail_session")
                csrf_cookie = request.cookies.get("frail_csrf", "")
                csrf_header = request.headers.get("x-csrf-token", "")
                if (
                    not csrf_cookie
                    or not csrf_header
                    or not hmac.compare_digest(csrf_cookie, csrf_header)
                    or not pg.verify_csrf(session_token, csrf_header)
                ):
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="A valid CSRF token is required for this action.",
                    )
            return user
        return dependency

    def verify_csrf_for_session(request: Request) -> None:
        if pg is None:
            return
        session_token = request.cookies.get("frail_session")
        csrf_cookie = request.cookies.get("frail_csrf", "")
        csrf_header = request.headers.get("x-csrf-token", "")
        if (
            not csrf_cookie
            or not csrf_header
            or not hmac.compare_digest(csrf_cookie, csrf_header)
            or not pg.verify_csrf(session_token, csrf_header)
        ):
            raise HTTPException(status_code=403, detail="A valid CSRF token is required.")

    def public_user(user: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": user["id"],
            "username": user["username"],
            "display_name": user["display_name"],
            "role": user["role"],
            "permissions": sorted(ROLE_PERMISSIONS.get(user["role"], frozenset())),
        }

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

    @application.get("/api/ready")
    def readiness() -> JSONResponse:
        sqlite_report = db.check_ready()
        postgres_report = pg.check_ready() if pg is not None else None
        ready = sqlite_report["ready"] and (
            postgres_report["ready"] if postgres_report is not None else True
        )
        report = {
            "ready": ready,
            "sqlite": sqlite_report,
            "postgresql": postgres_report,
            "auth_enabled": pg is not None,
        }
        return JSONResponse(report, status_code=200 if ready else 503)

    @application.get("/api/settings")
    def public_settings() -> dict[str, Any]:
        return {
            "api_key_required": bool(config.api_key),
            "auth_enabled": pg is not None,
            "session_ttl_seconds": config.session_ttl_seconds if pg is not None else None,
            "alert_threshold": config.risk_alert_threshold,
            "high_value_threshold": config.high_value_threshold,
            "environment": config.app_env,
            "model_type": "explainable_rules_v1",
            "rate_limit": {
                "requests_per_window": config.rate_limit_requests,
                "window_seconds": config.rate_limit_window_seconds,
                "scope": "per_client_address_per_process",
            },
        }

    @application.post("/api/auth/login")
    def auth_login(payload: LoginRequest, request: Request, response: Response) -> dict[str, Any]:
        if pg is None:
            raise HTTPException(status_code=404, detail="Named-user authentication is not enabled.")
        account = pg.get_user_by_username(payload.username.lower())
        password_valid = verify_password(
            payload.password,
            account["password_hash"] if account else None,
        )
        now = datetime.now(timezone.utc)
        locked = bool(
            account
            and account.get("locked_until")
            and account["locked_until"] > now
        )
        if not account or not account["is_active"] or locked or not password_valid:
            if account and account["is_active"] and not locked and not password_valid:
                pg.record_login_failure(str(account["id"]))
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Username or password is incorrect, or the account is unavailable.",
            )

        pg.record_login_success(str(account["id"]))
        session_token = secrets.token_urlsafe(48)
        csrf_token = secrets.token_urlsafe(32)
        pg.create_session(
            user_id=str(account["id"]),
            session_token=session_token,
            csrf_token=csrf_token,
            ttl_seconds=config.session_ttl_seconds,
            ip_address=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent"),
        )
        secure_cookie = config.app_env == "production"
        response.set_cookie(
            "frail_session", session_token,
            max_age=config.session_ttl_seconds, httponly=True,
            secure=secure_cookie, samesite="strict", path="/",
        )
        response.set_cookie(
            "frail_csrf", csrf_token,
            max_age=config.session_ttl_seconds, httponly=False,
            secure=secure_cookie, samesite="strict", path="/",
        )
        return {"user": public_user(account), "expires_in": config.session_ttl_seconds}

    @application.get("/api/auth/me")
    def auth_me(user: dict[str, Any] = Depends(require_api_access)) -> dict[str, Any]:
        return {"auth_enabled": pg is not None, "user": public_user(user)}

    @application.post("/api/auth/logout")
    def auth_logout(
        request: Request,
        response: Response,
        user: dict[str, Any] = Depends(require_api_access),
    ) -> dict[str, bool]:
        if pg is not None:
            verify_csrf_for_session(request)
            pg.revoke_session(request.cookies.get("frail_session", ""), user["id"])
            response.delete_cookie("frail_session", path="/", httponly=True, samesite="strict",
                                   secure=config.app_env == "production")
            response.delete_cookie("frail_csrf", path="/", httponly=False, samesite="strict",
                                   secure=config.app_env == "production")
        return {"logged_out": True}

    @application.post("/api/auth/change-password")
    def change_password(
        payload: PasswordChange,
        request: Request,
        user: dict[str, Any] = Depends(require_api_access),
    ) -> dict[str, bool]:
        if pg is None:
            raise HTTPException(status_code=404, detail="Named-user authentication is not enabled.")
        verify_csrf_for_session(request)
        account = pg.get_user_by_username(user["username"])
        if not account or not verify_password(payload.current_password, account["password_hash"]):
            raise HTTPException(status_code=400, detail="Current password is incorrect.")
        pg.change_password(
            user_id=user["id"],
            new_password_hash=hash_password(payload.new_password),
            current_session_token=request.cookies.get("frail_session", ""),
        )
        return {"password_changed": True, "other_sessions_revoked": True}

    @application.get("/api/admin/users", dependencies=[Depends(require_permission("user.manage"))])
    def admin_list_users() -> dict[str, Any]:
        if pg is None:
            raise HTTPException(status_code=404, detail="Named-user authentication is not enabled.")
        return {"items": pg.list_users()}

    @application.post(
        "/api/admin/users",
        status_code=status.HTTP_201_CREATED,
    )
    def admin_create_user(
        payload: UserCreate,
        user: dict[str, Any] = Depends(require_permission("user.manage")),
    ) -> dict[str, Any]:
        if pg is None:
            raise HTTPException(status_code=404, detail="Named-user authentication is not enabled.")
        try:
            created = pg.create_user(
                username=payload.username.lower(),
                display_name=payload.display_name,
                password_hash=hash_password(payload.password),
                role=payload.role,
                actor_id=user["id"] if user["id"] != "legacy-api-key" else None,
                actor_username=user["username"],
            )
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"user": created}

    @application.patch("/api/admin/users/{user_id}")
    def admin_update_user(
        user_id: UUID,
        payload: UserUpdate,
        user: dict[str, Any] = Depends(require_permission("user.manage")),
    ) -> dict[str, Any]:
        if pg is None:
            raise HTTPException(status_code=404, detail="Named-user authentication is not enabled.")
        target_user_id = str(user_id)
        if target_user_id == user["id"] and (
            payload.is_active is False or (payload.role is not None and payload.role != "admin")
        ):
            raise HTTPException(status_code=422, detail="An administrator cannot demote or deactivate their own account.")
        try:
            updated = pg.update_user(
                user_id=target_user_id,
                role=payload.role,
                is_active=payload.is_active,
                actor_id=user["id"],
                actor_username=user["username"],
            )
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        if updated is None:
            raise HTTPException(status_code=404, detail="User not found.")
        return {"user": updated}

    @application.get("/api/summary", dependencies=[Depends(require_permission("transaction.read"))])
    def summary() -> dict[str, Any]:
        analysed = all_analysed()
        network = build_network(analysed)
        return build_summary(analysed, network, alert_threshold=config.risk_alert_threshold)

    @application.get("/api/transactions", dependencies=[Depends(require_permission("transaction.read"))])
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

    @application.get("/api/alerts", dependencies=[Depends(require_permission("transaction.read"))])
    def alerts(limit: int = Query(default=50, ge=1, le=500)) -> dict[str, Any]:
        flagged = [item for item in all_analysed() if item["risk_score"] >= config.risk_alert_threshold]
        return {"items": flagged[:limit], "count": len(flagged)}

    @application.get("/api/network", dependencies=[Depends(require_permission("transaction.read"))])
    def network(limit: int = Query(default=500, ge=1, le=2000)) -> dict[str, Any]:
        analysed = all_analysed(limit=limit)
        return build_network(analysed)

    @application.get("/api/network/path", dependencies=[Depends(require_permission("transaction.read"))])
    def network_path(
        source: str = Query(min_length=2, max_length=64, pattern=r"^[A-Za-z0-9._:-]+$"),
        target: str = Query(min_length=2, max_length=64, pattern=r"^[A-Za-z0-9._:-]+$"),
        max_depth: int = Query(default=4, ge=1, le=6),
    ) -> dict[str, Any]:
        if source.casefold() == target.casefold():
            raise HTTPException(status_code=422, detail="Source and target must be different accounts.")
        return find_shortest_observed_path(all_analysed(), source, target, max_depth=max_depth)

    @application.get("/api/analytics", dependencies=[Depends(require_permission("transaction.read"))])
    def analytics(days: int = Query(default=30, ge=1, le=365)) -> dict[str, Any]:
        return build_advanced_analytics(all_analysed(), lookback_days=days)

    @application.get("/api/accounts/{account_id}", dependencies=[Depends(require_permission("transaction.read"))])
    def account_profile(account_id: str) -> dict[str, Any]:
        if len(account_id) < 2 or len(account_id) > 64:
            raise HTTPException(status_code=422, detail="Account identifier length must be between 2 and 64 characters.")
        analysed = all_analysed()
        profile = build_account_profile(analysed, account_id)
        if profile is None:
            raise HTTPException(status_code=404, detail="Account not found in the observed transaction network.")
        return profile

    @application.post("/api/transactions", status_code=status.HTTP_201_CREATED)
    def create_transaction(payload: TransactionCreate, user: dict[str, Any] = Depends(require_permission("transaction.create"))) -> dict[str, Any]:
        created = db.insert_transaction(payload.model_dump(mode="json"), actor=user["username"] if pg is not None else "analyst")
        analysed = all_analysed()
        return next(item for item in analysed if item["id"] == created["id"])

    @application.post("/api/transactions/bulk", status_code=status.HTTP_201_CREATED)
    def bulk_transactions(payload: TransactionBulk, user: dict[str, Any] = Depends(require_permission("transaction.create"))) -> dict[str, Any]:
        payloads = [item.model_dump(mode="json") for item in payload.transactions]
        ids = db.insert_transactions(payloads, actor=user["username"] if pg is not None else "analyst")
        return {"created_count": len(ids), "transaction_ids": ids}

    @application.post("/api/transactions/import.csv", status_code=status.HTTP_201_CREATED)
    async def import_csv(request: Request, user: dict[str, Any] = Depends(require_permission("transaction.create"))) -> dict[str, Any]:
        content_type = request.headers.get("content-type", "").split(";", maxsplit=1)[0].strip().lower()
        if content_type != "text/csv":
            raise HTTPException(status_code=415, detail="Content-Type must be text/csv.")
        raw_body = await request.body()
        if len(raw_body) > MAX_REQUEST_BODY_BYTES:
            raise HTTPException(status_code=413, detail="CSV upload exceeds the 2 MB limit.")
        try:
            decoded = raw_body.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise HTTPException(status_code=400, detail="CSV must be UTF-8 encoded.") from exc
        reader = csv.DictReader(io.StringIO(decoded))
        if not reader.fieldnames:
            raise HTTPException(status_code=422, detail="CSV header row is required.")
        headers = [header.strip() if header else "" for header in reader.fieldnames]
        if len(headers) != len(set(headers)) or any(not header for header in headers):
            raise HTTPException(status_code=422, detail="CSV headers must be non-empty and unique.")
        allowed = {"sender_account", "receiver_account", "amount", "currency", "occurred_at", "channel", "counterparty"}
        required = {"sender_account", "receiver_account", "amount"}
        missing = sorted(required - set(headers))
        unknown = sorted(set(headers) - allowed)
        if missing or unknown:
            raise HTTPException(status_code=422, detail={"missing_headers": missing, "unsupported_headers": unknown})
        reader.fieldnames = headers
        payloads: list[dict[str, Any]] = []
        row_errors: list[dict[str, Any]] = []
        for row_number, row in enumerate(reader, start=2):
            if row is None or not any(str(value or "").strip() for value in row.values()):
                continue
            if None in row:
                row_errors.append({"row": row_number, "issues": ["Too many columns for the declared CSV header."]})
                continue
            values = {key: (value.strip() if isinstance(value, str) else value) for key, value in row.items()}
            try:
                payloads.append(TransactionCreate.model_validate(values).model_dump(mode="json"))
            except Exception as exc:
                if hasattr(exc, "errors"):
                    issues = [
                        {"field": ".".join(str(part) for part in error["loc"]), "message": error["msg"]}
                        for error in exc.errors(include_input=False)
                    ]
                else:
                    issues = ["Row could not be validated."]
                row_errors.append({"row": row_number, "issues": issues})
        if row_errors:
            raise HTTPException(status_code=422, detail={"message": "CSV import is atomic; no rows were inserted.", "row_errors": row_errors[:50]})
        if not payloads:
            raise HTTPException(status_code=422, detail="CSV contains no transaction rows.")
        if len(payloads) > 500:
            raise HTTPException(status_code=422, detail="CSV import is limited to 500 transaction rows.")
        ids = db.insert_transactions(payloads, actor=user["username"] if pg is not None else "csv-import")
        return {"created_count": len(ids), "transaction_ids": ids, "rejected_count": 0}

    @application.get("/api/cases", dependencies=[Depends(require_permission("case.read"))])
    def cases() -> dict[str, Any]:
        return {"items": pg.list_cases() if pg is not None else db.list_cases()}

    @application.post("/api/cases", status_code=status.HTTP_201_CREATED)
    def create_case(payload: CaseCreate, user: dict[str, Any] = Depends(require_permission("case.create"))) -> dict[str, Any]:
        existing_ids = {item["id"] for item in db.list_transactions(limit=10_000)}
        missing = sorted(set(payload.transaction_ids) - existing_ids)
        if missing:
            raise HTTPException(status_code=422, detail={"message": "Unknown transaction IDs", "ids": missing[:10]})
        if pg is not None:
            return pg.create_case(title=payload.title, transaction_ids=payload.transaction_ids,
                                  risk_score=payload.risk_score, notes=payload.notes, actor=user)
        return db.create_case(payload.title, payload.transaction_ids, payload.risk_score, payload.notes, actor=user["username"] if pg is not None else "analyst")

    @application.get("/api/cases/{case_id}/evidence.json", dependencies=[Depends(require_permission("case.evidence"))])
    def case_evidence(case_id: str) -> dict[str, Any]:
        case = pg.get_case(case_id) if pg is not None else db.get_case(case_id)
        if case is None:
            raise HTTPException(status_code=404, detail="Case not found")
        audit_events = db.list_audit(limit=500)
        if pg is not None:
            audit_events.extend(pg.list_audit(limit=500))
        return build_case_evidence_pack(case, all_analysed(), audit_events)

    @application.patch("/api/cases/{case_id}")
    def update_case(case_id: str, payload: CaseUpdate, user: dict[str, Any] = Depends(require_permission("case.update"))) -> dict[str, Any]:
        current_case = pg.get_case(case_id) if pg is not None else db.get_case(case_id)
        if current_case is None:
            raise HTTPException(status_code=404, detail="Case not found")
        if user["role"] == "analyst":
            if payload.status is not None:
                raise HTTPException(status_code=403, detail="Analysts may update case notes but cannot change case status.")
            if pg is not None and current_case["created_by"] != user["id"]:
                raise HTTPException(status_code=403, detail="Analysts may update notes only on cases they created.")
        if pg is not None:
            updated = pg.update_case(case_id=case_id, status=payload.status, notes=payload.notes, actor=user)
        else:
            updated = db.update_case(case_id, payload.status, payload.notes, actor=user["username"] if pg is not None else "analyst")
        if updated is None:
            raise HTTPException(status_code=404, detail="Case not found")
        return updated

    @application.get("/api/audit", dependencies=[Depends(require_permission("audit.read"))])
    def audit(limit: int = Query(default=100, ge=1, le=500)) -> dict[str, Any]:
        events = db.list_audit(limit=limit)
        if pg is not None:
            events.extend(pg.list_audit(limit=limit))
        events.sort(key=lambda event: event["created_at"], reverse=True)
        return {"items": events[:limit]}

    @application.get("/api/audit/verify", dependencies=[Depends(require_permission("audit.verify"))])
    def verify_audit() -> dict[str, Any]:
        sqlite_report = db.verify_audit_chain()
        if pg is None:
            return sqlite_report
        postgres_report = pg.verify_audit_chain()
        return {
            "valid": sqlite_report["valid"] and postgres_report["valid"],
            "storage": "sqlite+postgresql",
            "events_checked": sqlite_report["events_checked"] + postgres_report["events_checked"],
            "first_invalid_event_id": (
                sqlite_report["first_invalid_event_id"]
                or postgres_report["first_invalid_event_id"]
            ),
            "sqlite": sqlite_report,
            "postgresql": postgres_report,
            "externally_anchored": False,
        }

    @application.get("/api/export.csv", dependencies=[Depends(require_permission("transaction.export"))])
    def export_csv() -> StreamingResponse:
        def spreadsheet_safe(value: Any) -> Any:
            if isinstance(value, str) and value[:1] in {"=", "+", "-", "@", "\t", "\r"}:
                return "'" + value
            return value

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow([
            "transaction_id", "sender_account", "receiver_account", "amount", "currency",
            "occurred_at", "channel", "risk_score", "risk_level", "signal_codes",
        ])
        for item in all_analysed():
            writer.writerow([
                item["id"], item["sender_account"], item["receiver_account"], item["amount"],
                item["currency"], item["occurred_at"], spreadsheet_safe(item["channel"]), item["risk_score"],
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
