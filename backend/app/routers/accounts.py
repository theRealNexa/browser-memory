"""Account registry.

Accounts are user-provided metadata. The generated ID is an internal Browser Memory
reference: it is not a provider-issued ID and not proof the email belongs to anyone.
"""

import sqlite3
import uuid

from fastapi import APIRouter, Depends, HTTPException

from ..db import get_db
from ..schemas.accounts import AccountCreate, AccountOut, AccountUpdate
from ..timeutil import iso, now_utc

router = APIRouter(prefix="/api/accounts", tags=["accounts"])

PROVIDER_LABELS = {"chatgpt": "ChatGPT", "claude": "Claude", "gemini": "Gemini"}


def normalize_email(email: str) -> str:
    return email.strip().lower()


def _out(row: sqlite3.Row) -> AccountOut:
    return AccountOut(
        id=row["id"],
        provider=row["provider"],
        email=row["email"],
        display_name=row["display_name"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _get_or_404(db: sqlite3.Connection, account_id: str) -> sqlite3.Row:
    row = db.execute("SELECT * FROM platform_accounts WHERE id = ?", (account_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Account not found.")
    return row


def _duplicate(provider: str) -> HTTPException:
    return HTTPException(
        status_code=409,
        detail=f"A {PROVIDER_LABELS[provider]} account with this email is already registered.",
    )


@router.post("", response_model=AccountOut, status_code=201)
def create_account(body: AccountCreate, db: sqlite3.Connection = Depends(get_db)):
    now = iso(now_utc())
    account_id = f"acct_{uuid.uuid4()}"  # generated here, never by the browser UI
    try:
        db.execute(
            "INSERT INTO platform_accounts"
            " (id, provider, email, email_normalized, display_name, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                account_id,
                body.provider,
                body.email,
                normalize_email(body.email),
                body.display_name,
                now,
                now,
            ),
        )
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        raise _duplicate(body.provider)
    return _out(_get_or_404(db, account_id))


@router.get("", response_model=list[AccountOut])
def list_accounts(db: sqlite3.Connection = Depends(get_db)):
    rows = db.execute("SELECT * FROM platform_accounts ORDER BY created_at, id").fetchall()
    return [_out(r) for r in rows]


@router.get("/{account_id}", response_model=AccountOut)
def get_account(account_id: str, db: sqlite3.Connection = Depends(get_db)):
    return _out(_get_or_404(db, account_id))


@router.patch("/{account_id}", response_model=AccountOut)
def update_account(
    account_id: str, body: AccountUpdate, db: sqlite3.Connection = Depends(get_db)
):
    row = _get_or_404(db, account_id)
    email = body.email if body.email is not None else row["email"]
    name = body.display_name if body.display_name is not None else row["display_name"]
    try:
        db.execute(
            "UPDATE platform_accounts"
            " SET email = ?, email_normalized = ?, display_name = ?, updated_at = ?"
            " WHERE id = ?",
            (email, normalize_email(email), name, iso(now_utc()), account_id),
        )
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        raise _duplicate(row["provider"])
    return _out(_get_or_404(db, account_id))


@router.delete("/{account_id}", status_code=204)
def delete_account(account_id: str, db: sqlite3.Connection = Depends(get_db)):
    _get_or_404(db, account_id)
    db.execute("DELETE FROM platform_accounts WHERE id = ?", (account_id,))
    db.commit()