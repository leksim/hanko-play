"""
Lightweight registry of device signing keys (public halves only).

The phone POSTs its hardware public key here once; the web side can then look
it up by id (or grab the latest) and feed it into `prepare` -- so nobody has
to copy-paste a base64 blob between devices.

No database, matching the rest of the app: one JSON file per key under
DEVICE_KEYS_ROOT/. Only the *public* key is ever stored here; the private key
never leaves the device's secure hardware.
"""
from __future__ import annotations

import base64
import datetime
import json
import uuid
from pathlib import Path

from cryptography.hazmat.primitives import serialization

DEVICE_KEYS_ROOT = Path(__file__).resolve().parent.parent / "device_keys"


def _key_path(device_key_id: str) -> Path:
    p = DEVICE_KEYS_ROOT / f"{device_key_id}.json"
    if not p.resolve().is_relative_to(DEVICE_KEYS_ROOT.resolve()):
        raise ValueError("Invalid device key id")
    return p


def register(public_key_b64: str, label: str | None = None) -> dict:
    """
    Stores a device public key (base64 DER SubjectPublicKeyInfo). Validates
    that it actually parses as a public key before accepting it.
    """
    try:
        spki_der = base64.b64decode(public_key_b64)
        serialization.load_der_public_key(spki_der)  # raises on garbage
    except Exception as e:  # noqa: BLE001
        raise ValueError(f"Not a valid DER SubjectPublicKeyInfo: {e}") from e

    DEVICE_KEYS_ROOT.mkdir(parents=True, exist_ok=True)
    device_key_id = uuid.uuid4().hex
    record = {
        "device_key_id": device_key_id,
        "label": label or "device",
        "public_key_b64": public_key_b64,
        "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }
    _key_path(device_key_id).write_text(json.dumps(record, indent=2))
    return record


def get(device_key_id: str) -> dict | None:
    p = _key_path(device_key_id)
    if not p.exists():
        return None
    return json.loads(p.read_text())


def list_all() -> list[dict]:
    if not DEVICE_KEYS_ROOT.exists():
        return []
    records = [json.loads(p.read_text()) for p in DEVICE_KEYS_ROOT.glob("*.json")]
    records.sort(key=lambda r: r["created_at"], reverse=True)
    return records


def latest() -> dict | None:
    records = list_all()
    return records[0] if records else None