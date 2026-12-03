from collections import defaultdict
from datetime import timedelta
from secrets import token_urlsafe
from statistics import mean
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Response
from fastapi.responses import HTMLResponse
from pydantic import Field
from sqlalchemy import delete, func, select, update

from .database import Entry, JournalShare, User, aware, utcnow
from .journal import entry_output, fail, owned_entry
from .schemas import Strict
from .security import new_token, token_hash


class SelectedEntry(Strict):
    id: UUID
    version: int = Field(ge=1)


class ShareRequest(Strict):
    entries: list[SelectedEntry] = Field(min_length=1, max_length=31)
    recipient_id: UUID | None = None


class ReadLink(Strict):
    token: str = Field(min_length=32, max_length=100, repr=False)


def share_routes(database, actor, sync_actor, cipher):
    router = APIRouter()

    def active(db, share):
        if not share or aware(share.expires_at) <= utcnow():
            fail(404, "not_found", "Share unavailable")
        owner = db.get(User, share.owner_id)
        if owner is None or not owner.sync_enabled:
            fail(404, "not_found", "Share unavailable")
        return owner

    def description(share):
        return {
            "id": share.id,
            "mode": "trends" if share.recipient_id else "entries",
            "expires_at": aware(share.expires_at).isoformat(),
        }

    def content(db, share):
        owner = active(db, share)
        selected = cipher.open(share.selection)["entries"]
        retained = []
        for identifier, version in selected.items():
            row = db.get(Entry, identifier)
            if row and row.owner_id == owner.id and not row.deleted and row.version == version:
                retained.append(entry_output(row, cipher)["data"])

        if share.recipient_id is None:
            return {"entries": [
                {key: entry[key] for key in ("title", "text", "journal_date")}
                for entry in retained
            ]}

        by_day = defaultdict(list)
        for entry in retained:
            by_day[entry["journal_date"]].append(entry)
        trend = []
        for day, entries in sorted(by_day.items()):
            daily = {"journal_date": day}
            for field in ("self_rating", "stress", "energy", "sleep_hours"):
                values = [entry[field] for entry in entries if entry.get(field) is not None]
                daily[field] = mean(values) if values else None
            trend.append(daily)
        return {"trends": trend}

    @router.post("/shares", status_code=201)
    def create_share(data: ShareRequest, user=Depends(sync_actor), db=Depends(database)):
        # Serialize creation with consent changes for the same account.
        locked = db.execute(
            update(User).where(User.id == user.id, User.sync_enabled.is_(True))
            .values(sync_revision=User.sync_revision).returning(User.id)
        ).scalar_one_or_none()
        if locked is None:
            fail(403, "sync_consent_required", "Enable synchronization before sharing")
        db.execute(delete(JournalShare).where(
            JournalShare.owner_id == user.id, JournalShare.expires_at <= utcnow(),
        ))
        count = db.scalar(select(func.count()).select_from(JournalShare).where(JournalShare.owner_id == user.id))
        if count >= 20:
            fail(409, "share_limit", "Revoke an existing share before creating another")
        recipient = None
        if data.recipient_id is not None:
            recipient = db.get(User, str(data.recipient_id))
            if recipient is None or recipient.id == user.id:
                fail(404, "recipient_unavailable", "This recipient account is unavailable")
        selected = {}
        for entry in data.entries:
            row = owned_entry(db, user.id, entry.id)
            if row.version != entry.version:
                fail(409, "share_entry_changed", "Review the entry again before sharing it")
            selected[row.id] = row.version
        token = None if recipient else new_token()
        share = JournalShare(
            id=str(uuid4()), owner_id=user.id, recipient_id=recipient.id if recipient else None,
            token_digest=token_hash(token) if token else None,
            selection=cipher.seal({"entries": selected}),
            expires_at=utcnow() + timedelta(hours=24),
        )
        db.add(share)
        db.commit()
        return {**description(share), "token": token}

    @router.get("/shares")
    def own_shares(user=Depends(actor), db=Depends(database)):
        rows = db.scalars(select(JournalShare).where(
            JournalShare.owner_id == user.id, JournalShare.expires_at > utcnow(),
        ))
        return {"shares": [description(share) for share in rows]}

    @router.delete("/shares/{share_id}", status_code=204)
    def revoke(share_id: UUID, user=Depends(actor), db=Depends(database)):
        share = db.get(JournalShare, str(share_id))
        if not share or share.owner_id != user.id:
            fail(404, "not_found", "Share unavailable")
        db.delete(share)
        db.commit()
        return Response(status_code=204)

    @router.post("/shares/read-link")
    def read_link(data: ReadLink, db=Depends(database)):
        share = db.scalar(select(JournalShare).where(
            JournalShare.token_digest == token_hash(data.token), JournalShare.recipient_id.is_(None),
        ))
        return content(db, share)

    @router.get("/shares/received")
    def received(user=Depends(actor), db=Depends(database)):
        rows = db.scalars(select(JournalShare).join(User, JournalShare.owner_id == User.id).where(
            JournalShare.recipient_id == user.id, JournalShare.expires_at > utcnow(),
            User.sync_enabled.is_(True),
        ))
        return {"shares": [description(share) for share in rows]}

    @router.get("/shares/received/{share_id}")
    def read_received(share_id: UUID, user=Depends(actor), db=Depends(database)):
        share = db.get(JournalShare, str(share_id))
        if not share or share.recipient_id != user.id:
            fail(404, "not_found", "Share unavailable")
        return content(db, share)

    @router.get("/shared", response_class=HTMLResponse, include_in_schema=False)
    def viewer():
        nonce = token_urlsafe(18)
        return HTMLResponse(f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Ressenti · Journal partagé</title></head><body>
<main><h1>Journal partagé</h1><p id="status">Chargement…</p><div id="entries"></div></main>
<script nonce="{nonce}">
const status = document.querySelector('#status');
const token = location.hash.slice(1);
history.replaceState(null, '', location.pathname);
async function load() {{
  if (!token) throw Error();
  const response = await fetch('shares/read-link', {{
    method: 'POST', headers: {{'Content-Type': 'application/json'}}, body: JSON.stringify({{token}}),
  }});
  if (!response.ok) throw Error();
  const result = await response.json();
  status.textContent = result.entries.length ? 'Lecture seule' : 'Les entrées choisies ne sont plus disponibles.';
  for (const entry of result.entries) {{
    const article = document.createElement('article');
    article.dir = 'auto';
    for (const [tag, value] of [['h2', entry.title || entry.journal_date], ['pre', entry.text]]) {{
      const element = document.createElement(tag);
      element.textContent = value;
      article.append(element);
    }}
    document.querySelector('#entries').append(article);
  }}
}}
load().catch(() => {{ status.textContent = 'Ce partage a expiré ou a été retiré.'; }});
</script></body></html>""", headers={
            "Content-Security-Policy": f"default-src 'none'; script-src 'nonce-{nonce}'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'",
            "Referrer-Policy": "no-referrer",
            "X-Robots-Tag": "noindex, nofollow",
        })

    return router
