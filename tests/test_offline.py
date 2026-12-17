"""Offline tests: no LLM, no network. Run: python -m pytest tests -q"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import guardrails as g
import tools


@pytest.fixture(autouse=True)
def isolate(tmp_path, monkeypatch):
    monkeypatch.setattr(g, "AUDIT_FILE", tmp_path / "audit.jsonl")
    monkeypatch.setattr(tools, "DB_PATH", tmp_path / "records.db")
    monkeypatch.setattr(tools, "DRAFTS", tmp_path / "drafts")
    monkeypatch.setattr(tools, "OUTBOX", tmp_path / "outbox")
    g._requests.clear()


# ---------- input guardrails ----------
def test_normalize_strips_control_chars_and_whitespace():
    assert g.normalize("  hello\u200b   world\x00 ") == "hello world"

def test_normalize_rejects_too_long():
    with pytest.raises(g.GuardrailError):
        g.normalize("a" * (g.MAX_QUESTION_CHARS + 1))

def test_rate_limit_blocks_after_limit_per_user():
    for _ in range(g.RATE_LIMIT):
        g.check_rate_limit("u1")
    with pytest.raises(g.GuardrailError):
        g.check_rate_limit("u1")
    g.check_rate_limit("u2")  # other users unaffected


# ---------- PII redaction ----------
@pytest.mark.parametrize("text,gone", [
    ("mail me at jane.doe@example.com", "jane.doe@example.com"),
    ("call +91 98765 43210 today", "98765"),
    ("call 98765 43210 today", "98765"),
    ("call 98765-43210 today", "98765"),
    ("call +44 20 7946 0958", "7946"),
    ("id 1234 5678 9012", "5678"),
    ("ssn 123-45-6789", "123-45-6789"),
    ("DOB: 1944-03-02", "1944-03-02"),
])
def test_pii_is_redacted(text, gone):
    assert gone not in g.redact_pii(text)

@pytest.mark.parametrize("text", [
    "last visit 2026-09-14", "donepezil 10mg daily", "see page 12-14", "stage 2 of 3", "P001 seen on 2026-10-02",
])
def test_non_pii_is_kept(text):
    assert g.redact_pii(text) == text


# ---------- format_output ----------
def test_format_output_appends_only_cited_sources():
    hits = [(0.1, {"source": "who.pdf", "page": 3}, "t"), (0.2, {"source": "nice.pdf", "page": 9}, "t")]
    out = g.format_output("Use X [2].", hits)
    assert "[2] nice.pdf, p9" in out and "who.pdf" not in out


# ---------- audit ----------
def test_audit_never_stores_raw_text():
    g.audit("alice", "my secret question", "records", "answered", patient="P001")
    line = g.AUDIT_FILE.read_text()
    assert "secret" not in line and "alice" not in line
    e = json.loads(line)
    assert e["route"] == "records" and e["patient"] == "P001" and e["q_len"] == len("my secret question")


# ---------- records tool ----------
CLIN = {"id": "dr-rao", "role": "clinician"}      # assigned P001-P006
CARER = {"id": "carer-01", "role": "carer"}      # assigned P001

def test_clinician_sees_all_fields():
    assert "medications" in tools.get_record(CLIN, "P001")

def test_carer_sees_only_allowed_fields_for_own_patient():
    rec = tools.get_record(CARER, "P001")
    assert set(rec) == tools.PERMISSIONS["carer"] & set(rec) and "medications" not in rec and "diagnosis" not in rec

def test_carer_denied_other_patient():
    with pytest.raises(PermissionError):
        tools.get_record(CARER, "P002")

def test_viewer_and_unknown_role_denied():
    for role in ("viewer", "hacker", None):
        with pytest.raises(PermissionError):
            tools.get_record({"id": "dr-rao", "role": role}, "P001")

def test_clinician_denied_unassigned_patient():
    with pytest.raises(PermissionError):
        tools.get_record(CLIN, "P007")          # belongs to dr-iyer
    with pytest.raises(PermissionError):
        tools.get_record({"id": "dr-iyer", "role": "clinician"}, "P001")

def test_claiming_assignments_in_user_dict_is_ignored():
    with pytest.raises(PermissionError):
        tools.get_record({"id": "carer-01", "role": "carer", "patients": ["P007"]}, "P007")

def test_unassigned_nonexistent_patient_is_denied_not_revealed():
    with pytest.raises(PermissionError):
        tools.get_record(CLIN, "P999")

def test_sql_injection_attempt_is_inert():
    with pytest.raises(PermissionError):
        tools.get_record(CLIN, "P001' OR '1'='1")

def test_db_is_read_only():
    tools.get_record(CLIN, "P001")  # creates demo db
    import sqlite3
    con = sqlite3.connect(f"file:{tools.DB_PATH.as_posix()}?mode=ro", uri=True)
    with pytest.raises(sqlite3.OperationalError):
        con.execute("DELETE FROM patients")


# ---------- email approval gate ----------
def test_unapproved_draft_cannot_be_sent():
    d = tools.save_draft(CLIN, "a@b.com", "s", "b")
    assert d["status"] == "pending_approval"
    with pytest.raises(PermissionError):
        tools.send_email(d, approved_by="dr-rao")
    assert not tools.OUTBOX.exists()

def test_approved_draft_is_sent_and_recorded():
    d = tools.save_draft(CLIN, "a@b.com", "s", "b")
    d["status"] = "approved"
    sid = tools.send_email(d, approved_by="dr-rao")
    sent = json.loads((tools.OUTBOX / f"{sid}.json").read_text())
    assert sent["status"] == "sent" and sent["approved_by"] == "dr-rao"
