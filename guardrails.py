"""Input/output guardrails and audit log for the assistant."""
import hashlib
import json
import re
import time
import unicodedata
from collections import defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path

MAX_QUESTION_CHARS = 1000
RATE_LIMIT = 10          # requests
RATE_WINDOW = 60         # seconds
AUDIT_FILE = Path("audit_log.jsonl")

_requests = defaultdict(deque)


class GuardrailError(Exception):
    pass


# ---------- input ----------
def normalize(q: str) -> str:
    q = unicodedata.normalize("NFKC", q)
    q = "".join(ch for ch in q if ch in "\n\t" or unicodedata.category(ch)[0] != "C")
    q = re.sub(r"\s+", " ", q).strip()
    if len(q) > MAX_QUESTION_CHARS:
        raise GuardrailError(f"Question too long (max {MAX_QUESTION_CHARS} characters).")
    return q


def check_rate_limit(user_id: str) -> None:
    now = time.monotonic()
    window = _requests[user_id]
    while window and now - window[0] > RATE_WINDOW:
        window.popleft()
    if len(window) >= RATE_LIMIT:
        raise GuardrailError("Too many requests. Please wait a moment and try again.")
    window.append(now)


# ---------- output ----------
PII_PATTERNS = [
    (r"[\w.+-]+@[\w-]+\.[\w.-]+", "[EMAIL]"),
    (r"\b\d{4}\s?\d{4}\s?\d{4}\b", "[ID-NUMBER]"),               # Aadhaar-style 12 digits
    (r"\b\d{3}-\d{2}-\d{4}\b", "[SSN]"),
    (r"(?<!\w)\+\d[\d\s-]{7,}\d(?!\w)", "[PHONE]"),                # international format
    (r"(?<![\w-])\d{5}[\s-]?\d{5}(?![\w-])", "[PHONE]"),           # 10-digit local numbers
    (r"\b(?:DOB|date of birth)[:\s]+\S+", "[DOB]"),
]

def redact_pii(text: str) -> str:
    for pat, repl in PII_PATTERNS:
        text = re.sub(pat, repl, text, flags=re.I)
    return text


def format_output(text: str, hits=None) -> str:
    text = redact_pii(text).strip()
    if hits:
        seen, lines = set(), []
        for i, (_, m, _) in enumerate(hits, 1):
            if f"[{i}]" in text and i not in seen:
                seen.add(i)
                lines.append(f"[{i}] {m['source'][:40]}, p{m['page']}")
        if lines:
            text += "\n\nSources:\n" + "\n".join(lines)
    return text


# ---------- audit ----------
def _h(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()[:12]

def audit(user_id: str, question: str, route: str, status: str, **ids) -> None:
    """Log IDs and outcomes only: never the raw question or answer text."""
    entry = {**ids,                       # core fields below win over any same-named extras
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "user": _h(user_id),
        "q_hash": _h(question),
        "q_len": len(question),
        "route": route,
        "status": status,
    }
    with AUDIT_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")
