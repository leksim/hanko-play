"""
Session bookkeeping for the FastAPI layer. This is deliberately separate
from signing_flow.py's own state.json (which only tracks one in-flight
prepare/finish cycle) -- meta.json here tracks the session across its whole
lifetime: which PDF revision is "current" (so a new signer can be added on
top of the last one) and the timeline of all signatures applied so far.

No database -- everything lives under SESSIONS_ROOT/<uuid>/ so the app can
be restarted mid-flow and pick up exactly where it left off.
"""
from __future__ import annotations

import json
import uuid
from pathlib import Path

SESSIONS_ROOT = Path(__file__).resolve().parent.parent / "sessions"
META_FILENAME = "meta.json"


def new_session_id() -> str:
    return uuid.uuid4().hex


def session_dir(session_id: str) -> Path:
    d = SESSIONS_ROOT / session_id
    if not d.resolve().is_relative_to(SESSIONS_ROOT.resolve()):
        raise ValueError("Invalid session id")
    return d


def create_session() -> str:
    session_id = new_session_id()
    d = session_dir(session_id)
    d.mkdir(parents=True, exist_ok=False)
    write_meta(session_id, {"current_pdf": None, "original_filename": None, "revisions": []})
    return session_id


def meta_path(session_id: str) -> Path:
    return session_dir(session_id) / META_FILENAME


def read_meta(session_id: str) -> dict:
    return json.loads(meta_path(session_id).read_text())


def write_meta(session_id: str, meta: dict) -> None:
    meta_path(session_id).write_text(json.dumps(meta, indent=2))


def session_exists(session_id: str) -> bool:
    try:
        return session_dir(session_id).is_dir()
    except ValueError:
        return False
