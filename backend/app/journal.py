import json
from sqlalchemy import select, update
from fastapi import HTTPException
from .database import User, Entry, Mutation, utcnow


def fail(status, code, message):
    raise HTTPException(status, detail={"code": code, "message": message})


def owned_entry(db, owner, entry_id, include_deleted=False):
    row = db.scalar(
        select(Entry).where(Entry.id == str(entry_id), Entry.owner_id == owner)
    )
    if row is None or (row.deleted and not include_deleted):
        fail(404, "not_found", "Entry not found")
    return row


def entry_output(row, cipher):
    payload = (
        cipher.open(row.encrypted_payload)
        if row.encrypted_payload and not row.deleted
        else {}
    )
    return {
        "id": row.id,
        "version": row.version,
        "server_revision": row.server_revision,
        "updated_at": row.updated_at.isoformat(),
        "deleted": row.deleted,
        "data": payload.get("data"),
        "analysis": payload.get("analysis"),
    }


def next_revision(db, owner):
    return db.execute(
        update(User)
        .where(User.id == owner)
        .values(sync_revision=User.sync_revision + 1)
        .returning(User.sync_revision)
    ).scalar_one()


def apply_change(db, owner, change, cipher):
    mid = str(change.mutation_id)
    snapshot = change.model_dump(mode="json")
    data = snapshot.get("data")
    if data is not None and data.get("sleep_hours") is None:
        data.pop("sleep_hours", None)
    fingerprint = cipher.fingerprint(snapshot)
    previous = db.get(Mutation, (owner, mid))
    if previous:
        if previous.fingerprint != fingerprint:
            fail(
                409,
                "mutation_reused",
                "Mutation identifier already used with different data",
            )
        return json.loads(previous.result_json)
    eid = str(change.entry_id)
    if change.operation == "create":
        existing = db.get(Entry, eid)
        if existing:
            if existing.owner_id != owner:
                fail(404, "not_found", "Entry not found")
            fail(409, "entry_exists", "Entry already exists; pull its current version")
        revision = next_revision(db, owner)
        row = Entry(
            id=eid,
            owner_id=owner,
            version=1,
            server_revision=revision,
            updated_at=utcnow(),
            deleted=False,
            encrypted_payload=cipher.seal(
                {"data": data, "analysis": None}
            ),
        )
        db.add(row)
        db.flush()
    else:
        row = owned_entry(db, owner, eid, include_deleted=True)
        if row.deleted or row.version != change.expected_version:
            fail(409, "version_conflict", "Entry changed; pull its current version")
        revision = next_revision(db, owner)
        values = {
            "version": row.version + 1,
            "server_revision": revision,
            "updated_at": utcnow(),
            "deleted": change.operation == "delete",
            "encrypted_payload": None
            if change.operation == "delete"
            else cipher.seal(
                {"data": data, "analysis": None}
            ),
        }
        changed = db.execute(
            update(Entry)
            .where(
                Entry.id == eid,
                Entry.owner_id == owner,
                Entry.version == change.expected_version,
                Entry.deleted.is_(False),
            )
            .values(**values)
            .returning(Entry.id),
            execution_options={"synchronize_session": False},
        ).scalar_one_or_none()
        if changed is None:
            fail(409, "version_conflict", "Entry changed; pull its current version")
        db.refresh(row)
    result = {
        "mutation_id": mid,
        "entry_id": eid,
        "status": "applied",
        "version": row.version,
        "server_revision": row.server_revision,
    }
    db.add(
        Mutation(
            owner_id=owner,
            id=mid,
            fingerprint=fingerprint,
            result_json=json.dumps(result),
        )
    )
    db.flush()
    return result


def pull_changes(db, owner, after, page_size, cipher):
    rows = db.scalars(
        select(Entry)
        .where(Entry.owner_id == owner, Entry.server_revision > after)
        .order_by(Entry.server_revision)
        .limit(page_size + 1)
    ).all()
    page = rows[:page_size]
    return {
        "changes": [entry_output(row, cipher) for row in page],
        "cursor": page[-1].server_revision if page else after,
        "has_more": len(rows) > page_size,
    }


def period_entries(db, owner, period, cipher, limit=100):
    # Date/title/tags/ratings are encrypted with the body. Filter only authorized
    # rows in memory; never put journal keywords in query strings or logs.
    rows = db.scalars(
        select(Entry)
        .where(Entry.owner_id == owner, Entry.deleted.is_(False))
        .order_by(Entry.updated_at.desc())
        .limit(10001)
    ).all()
    if len(rows) > 10000:
        fail(
            413,
            "history_too_large",
            "Narrow or archive the history before this operation",
        )
    result = []
    for row in rows:
        item = entry_output(row, cipher)
        if (
            period.start.isoformat()
            <= item["data"]["journal_date"]
            <= period.end.isoformat()
        ):
            result.append(item)
    if len(result) > limit:
        fail(413, "period_too_large", "Choose a shorter period")
    return result


def to_core(items, owner):
    return [
        {
            "id": e["id"],
            "owner_id": owner,
            "text": e["data"]["text"],
            "language": e["data"]["language"],
            "date": e["data"]["journal_date"],
            "self_rating": e["data"].get("self_rating"),
        }
        for e in items
    ]
