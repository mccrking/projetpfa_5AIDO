"""Authenticated journal API. User text is never included in application logs."""

from contextlib import asynccontextmanager
from datetime import timedelta
from uuid import uuid4, UUID
from zoneinfo import ZoneInfo
from fastapi import FastAPI, Depends, HTTPException, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy import select, delete, text
from sqlalchemy.exc import IntegrityError
from .config import Settings
from .database import Base, User, SessionToken, Entry, JournalShare, make_database, utcnow, aware
from .security import Cipher, passwords, new_token, token_hash
from .schemas import (
    Register,
    Credentials,
    Profile,
    Consents,
    ConfirmPassword,
    EntryCreate,
    EntryUpdate,
    EntryDelete,
    EntryData,
    SyncChange,
    SyncRequest,
    Period,
    AssistantRequest,
)
from .journal import (
    fail,
    apply_change,
    pull_changes,
    owned_entry,
    entry_output,
    period_entries,
)
from .ai_service import AIService
from .shares import share_routes


def create_app(settings=None, ai_service=None):
    settings = settings or Settings()
    engine, sessions = make_database(settings.database_url)
    cipher = Cipher(settings.data_key.get_secret_value())

    @asynccontextmanager
    async def lifespan(app):
        with engine.begin() as connection:
            if connection.dialect.name == "postgresql":
                # Serialize schema creation when several functions start together.
                connection.execute(text("SELECT pg_advisory_xact_lock(824183635)"))
            Base.metadata.create_all(connection)
        app.state.ai = ai_service or AIService(settings)
        yield
        engine.dispose()

    app = FastAPI(title="Ressenti API", version="0.1.0", lifespan=lifespan)
    app.state.sessions = sessions
    app.state.engine = engine
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.middleware("http")
    async def private_responses(request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        # Pydantic's default error includes the offending input, possibly a password.
        return JSONResponse(
            status_code=422,
            content={
                "detail": {
                    "code": "invalid_request",
                    "fields": [
                        {"loc": list(e["loc"]), "type": e["type"]} for e in exc.errors()
                    ],
                }
            },
        )

    def database():
        with sessions() as db:
            try:
                yield db
            except Exception:
                db.rollback()
                raise

    bearer = HTTPBearer(auto_error=False)

    def actor(
        credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
        db=Depends(database),
    ):
        if credentials is None:
            fail(401, "unauthorized", "Authentication required")
        session = db.get(SessionToken, token_hash(credentials.credentials))
        if session is None or aware(session.expires_at) <= utcnow():
            fail(401, "unauthorized", "Session expired or invalid")
        user = db.get(User, session.owner_id)
        if user is None:
            fail(401, "unauthorized", "Session expired or invalid")
        return user

    def sync_actor(user=Depends(actor)):
        if not user.sync_enabled:
            fail(
                403,
                "sync_consent_required",
                "Enable synchronization before sending journal content",
            )
        return user

    def analysis_actor(user=Depends(actor)):
        if not user.analysis_enabled:
            fail(403, "analysis_consent_required", "Explicit analysis consent required")
        return user

    app.include_router(share_routes(database, actor, sync_actor, cipher))

    def profile(user):
        return {
            "id": user.id,
            "email": user.email,
            "display_name": user.display_name,
            "language": user.language,
            "timezone": user.timezone,
            "analysis_enabled": user.analysis_enabled,
            "sync_enabled": user.sync_enabled,
        }

    def issue(db, user):
        token = new_token()
        expires = utcnow() + timedelta(hours=settings.session_hours)
        db.add(
            SessionToken(
                token_hash=token_hash(token), owner_id=user.id, expires_at=expires
            )
        )
        db.commit()
        return {
            "access_token": token,
            "token_type": "bearer",
            "expires_at": expires.isoformat(),
            "user": profile(user),
        }

    @app.get("/health")
    def health():
        return {"status": "ok", "ai": app.state.ai.state}

    @app.post("/auth/register", status_code=201)
    def register(body: Register, db=Depends(database)):
        user = User(
            id=str(uuid4()),
            email=body.email,
            display_name=body.display_name,
            password_hash=passwords.hash(body.password.get_secret_value()),
            language=body.language,
            timezone=body.timezone,
        )
        db.add(user)
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            fail(409, "registration_failed", "Registration could not be completed")
        return issue(db, user)

    @app.post("/auth/login")
    def login(body: Credentials, db=Depends(database)):
        user = db.scalar(select(User).where(User.email == body.email))
        valid = (
            passwords.verify(body.password.get_secret_value(), user.password_hash)
            if user
            else passwords.verify(body.password.get_secret_value(), dummy_hash)
        )
        if not user or not valid:
            fail(401, "invalid_credentials", "Invalid credentials")
        return issue(db, user)

    dummy_hash = passwords.hash(new_token())

    @app.post("/auth/logout", status_code=204)
    def logout(user=Depends(actor), credentials=Depends(bearer), db=Depends(database)):
        db.execute(
            delete(SessionToken).where(
                SessionToken.token_hash == token_hash(credentials.credentials)
            )
        )
        db.commit()
        return Response(status_code=204)

    @app.get("/me")
    def me(user=Depends(actor)):
        return profile(user)

    @app.put("/me")
    def update_profile(body: Profile, user=Depends(actor), db=Depends(database)):
        user.display_name = body.display_name
        user.language = body.language
        db.commit()
        return profile(user)

    @app.put("/me/consents")
    def consents(body: Consents, user=Depends(actor), db=Depends(database)):
        user.analysis_enabled = body.analysis_enabled
        user.sync_enabled = body.sync_enabled
        if not body.sync_enabled:
            db.flush()
            db.execute(delete(JournalShare).where(JournalShare.owner_id == user.id))
        db.commit()
        return profile(user)

    @app.delete("/me", status_code=204)
    def remove_account(
        body: ConfirmPassword, user=Depends(actor), db=Depends(database)
    ):
        if not passwords.verify(body.password.get_secret_value(), user.password_hash):
            fail(401, "invalid_credentials", "Invalid credentials")
        db.delete(user)
        db.commit()
        return Response(status_code=204)

    @app.get("/me/export")
    def export(user=Depends(actor), db=Depends(database)):
        rows = db.scalars(
            select(Entry).where(Entry.owner_id == user.id, Entry.deleted.is_(False))
        ).all()
        return {
            "schema_version": 1,
            "user": profile(user),
            "entries": [entry_output(r, cipher) for r in rows],
        }

    @app.post("/entries", status_code=201)
    def create_entry(body: EntryCreate, user=Depends(sync_actor), db=Depends(database)):
        result = apply_change(
            db,
            user.id,
            SyncChange(
                mutation_id=body.mutation_id,
                entry_id=body.id,
                operation="create",
                expected_version=0,
                data=body.data,
            ),
            cipher,
        )
        db.commit()
        return result

    @app.get("/entries/{entry_id}")
    def get_entry(entry_id: UUID, user=Depends(sync_actor), db=Depends(database)):
        return entry_output(owned_entry(db, user.id, entry_id), cipher)

    @app.put("/entries/{entry_id}")
    def update_entry(
        entry_id: UUID,
        body: EntryUpdate,
        user=Depends(sync_actor),
        db=Depends(database),
    ):
        result = apply_change(
            db,
            user.id,
            SyncChange(
                mutation_id=body.mutation_id,
                entry_id=entry_id,
                operation="update",
                expected_version=body.expected_version,
                data=body.data,
            ),
            cipher,
        )
        db.commit()
        return result

    @app.delete("/entries/{entry_id}")
    def delete_entry(
        entry_id: UUID,
        body: EntryDelete,
        user=Depends(sync_actor),
        db=Depends(database),
    ):
        result = apply_change(
            db,
            user.id,
            SyncChange(
                mutation_id=body.mutation_id,
                entry_id=entry_id,
                operation="delete",
                expected_version=body.expected_version,
            ),
            cipher,
        )
        db.commit()
        return result

    @app.post("/sync")
    def synchronize(body: SyncRequest, user=Depends(sync_actor), db=Depends(database)):
        results = []
        blocked = set()
        for change in body.changes:
            try:
                if str(change.entry_id) in blocked:
                    fail(
                        409,
                        "dependency_conflict",
                        "Resolve the earlier change on this entry first",
                    )
                with db.begin_nested():
                    result = apply_change(db, user.id, change, cipher)
                results.append(result)
            except HTTPException as exc:
                blocked.add(str(change.entry_id))
                results.append(
                    {
                        "mutation_id": str(change.mutation_id),
                        "entry_id": str(change.entry_id),
                        "status": "rejected",
                        "error": exc.detail,
                    }
                )
            except IntegrityError:
                blocked.add(str(change.entry_id))
                results.append(
                    {
                        "mutation_id": str(change.mutation_id),
                        "entry_id": str(change.entry_id),
                        "status": "rejected",
                        "error": {
                            "code": "concurrent_change",
                            "message": "Pull and retry with the current version",
                        },
                    }
                )
        db.commit()
        return {
            "results": results,
            **pull_changes(db, user.id, body.after, body.page_size, cipher),
        }

    @app.post("/analysis")
    def analyze(body: EntryData, user=Depends(analysis_actor)):
        return app.state.ai.analyze(body, str(uuid4()))

    @app.post("/review")
    def review(
        body: Period,
        user=Depends(sync_actor),
        consent=Depends(analysis_actor),
        db=Depends(database),
    ):
        return app.state.ai.review(period_entries(db, user.id, body, cipher), user.id)

    @app.post("/assistant")
    def assistant(
        body: AssistantRequest,
        user=Depends(sync_actor),
        consent=Depends(analysis_actor),
        db=Depends(database),
    ):
        items = period_entries(db, user.id, body.period, cipher)
        if body.comparison_period:
            extra = period_entries(db, user.id, body.comparison_period, cipher)
            items = list({e["id"]: e for e in items + extra}.values())
        if len(items) > 100:
            fail(413, "period_too_large", "Choose a shorter period")
        return app.state.ai.consult(
            body, items, user.id, utcnow().astimezone(ZoneInfo(user.timezone)).date()
        )

    return app
