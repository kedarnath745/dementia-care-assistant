"""Tools: read-only records lookup (permission-checked) and email draft/approve/send."""
import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path("records.db")
OUTBOX = Path("outbox")
DRAFTS = Path("drafts")

# role -> allowed record fields
PERMISSIONS = {
    "clinician": {"patient_id", "name", "age", "diagnosis", "stage", "medications", "last_visit"},
    "carer":     {"patient_id", "name", "stage", "last_visit"},
    "viewer":    set(),
}


# ---------- records (read-only) ----------
# Access rule: every role needs an explicit assignment (user_id -> patient_id) in the DB.
def init_demo_db() -> None:
    """Create the demo database from synthetic data (see seed_records.py)."""
    import seed_records
    seed_records.build(DB_PATH)


def get_record(user: dict, patient_id: str) -> dict:
    """Read-only lookup. ro-mode DB, parameterised query, field-level permissions, assignment check."""
    allowed = PERMISSIONS.get(user.get("role"), set())
    if not allowed:
        raise PermissionError("Your role cannot view patient records.")
    if not DB_PATH.exists():
        init_demo_db()
    con = sqlite3.connect(f"file:{DB_PATH.as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        assigned = con.execute("SELECT 1 FROM assignments WHERE user_id = ? AND patient_id = ?",
                               (user.get("id"), patient_id)).fetchone()
        if not assigned:
            raise PermissionError("You are not authorised for this patient.")
        row = con.execute("SELECT * FROM patients WHERE patient_id = ?", (patient_id,)).fetchone()
    finally:
        con.close()
    if row is None:
        return {}
    return {k: row[k] for k in row.keys() if k in allowed}


# ---------- email: draft -> human approval -> send ----------
def save_draft(user: dict, to: str, subject: str, body: str) -> dict:
    DRAFTS.mkdir(exist_ok=True)
    draft = {"id": uuid.uuid4().hex[:10], "from": user["id"], "to": to,
             "subject": subject, "body": body, "status": "pending_approval",
             "created": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    (DRAFTS / f"{draft['id']}.json").write_text(json.dumps(draft, indent=2), encoding="utf-8")
    return draft


def send_email(draft: dict, approved_by: str) -> str:
    """Only callable with an approved draft. Writes to outbox; swap in SMTP/API here."""
    if draft.get("status") != "approved":
        raise PermissionError("Draft has not been approved by a human.")
    OUTBOX.mkdir(exist_ok=True)
    draft = {**draft, "status": "sent", "approved_by": approved_by,
             "sent": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    (OUTBOX / f"{draft['id']}.json").write_text(json.dumps(draft, indent=2), encoding="utf-8")
    return draft["id"]
