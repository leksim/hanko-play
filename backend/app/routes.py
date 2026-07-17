from __future__ import annotations

import base64
import json
import subprocess
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from . import device_keys, sessions, signing_flow

router = APIRouter(prefix="/api")


class CreateSessionResponse(BaseModel):
    session_id: str


class UploadResponse(BaseModel):
    empty_fields: list[str]


class PrepareRequest(BaseModel):
    field_name: str
    page: int = 0
    box: Optional[tuple[float, float, float, float]] = None
    use_existing: bool = False
    key_type: str = "rsa2048"
    # Base64 DER SubjectPublicKeyInfo of the device's hardware key. When set,
    # the server binds the leaf cert to this key and holds no private key --
    # the phone is the external signer.
    device_public_key_b64: Optional[str] = None
    # Alternatively, reference a previously registered device key by id
    # (see POST /api/device-keys) so the web side never handles the raw key.
    device_key_id: Optional[str] = None


class RegisterDeviceKeyRequest(BaseModel):
    public_key_b64: str
    label: Optional[str] = None


class FinishRequest(BaseModel):
    signature_base64: str


class TimelineEntry(BaseModel):
    revision: int
    field_name: str
    key_type: str
    intact: bool
    valid: bool
    trusted: bool
    bottom_line: bool
    signer_cn: str
    coverage: str


def _session_or_404(session_id: str) -> Path:
    if not sessions.session_exists(session_id):
        raise HTTPException(status_code=404, detail="Session not found")
    return sessions.session_dir(session_id)


@router.post("/device-keys")
def register_device_key(body: RegisterDeviceKeyRequest):
    """The phone registers its hardware public key once; the web side later
    references it by id so no key is copy-pasted between devices."""
    try:
        return device_keys.register(body.public_key_b64, body.label)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/device-keys")
def list_device_keys():
    return {"keys": device_keys.list_all()}


@router.get("/device-keys/latest")
def latest_device_key():
    rec = device_keys.latest()
    if rec is None:
        raise HTTPException(status_code=404, detail="No device keys registered")
    return rec


@router.get("/sessions/pending")
def list_pending_sessions():
    return {"pending": sessions.list_pending()}


@router.get("/sessions/latest-pending")
def latest_pending_session():
    pending = sessions.list_pending()
    if not pending:
        raise HTTPException(status_code=404, detail="No sessions awaiting signature")
    return pending[0]


@router.post("/sessions", response_model=CreateSessionResponse)
def create_session():
    session_id = sessions.create_session()
    return CreateSessionResponse(session_id=session_id)


@router.post("/sessions/{session_id}/upload", response_model=UploadResponse)
async def upload_pdf(session_id: str, file: UploadFile = File(...)):
    d = _session_or_404(session_id)
    pdf_path = d / "input.pdf"
    pdf_path.write_bytes(await file.read())

    meta = sessions.read_meta(session_id)
    meta["current_pdf"] = "input.pdf"
    meta["original_filename"] = file.filename
    sessions.write_meta(session_id, meta)

    empty_fields = signing_flow.list_empty_signature_fields(pdf_path)
    return UploadResponse(empty_fields=empty_fields)


@router.get("/sessions/{session_id}/pdf")
def get_current_pdf(session_id: str):
    d = _session_or_404(session_id)
    meta = sessions.read_meta(session_id)
    current = meta.get("current_pdf")
    if not current:
        raise HTTPException(status_code=404, detail="No PDF uploaded yet")
    return FileResponse(d / current, media_type="application/pdf")


@router.post("/sessions/{session_id}/prepare")
async def prepare(session_id: str, body: PrepareRequest):
    d = _session_or_404(session_id)
    meta = sessions.read_meta(session_id)
    current = meta.get("current_pdf")
    if not current:
        raise HTTPException(status_code=400, detail="No PDF uploaded yet")

    field_spec = {
        "field_name": body.field_name,
        "page": body.page,
        "use_existing": body.use_existing,
    }
    if body.box is not None:
        field_spec["box"] = body.box

    key_params = {"key_type": body.key_type}
    device_pubkey = body.device_public_key_b64
    if not device_pubkey and body.device_key_id:
        rec = device_keys.get(body.device_key_id)
        if rec is None:
            raise HTTPException(status_code=404, detail="Unknown device_key_id")
        device_pubkey = rec["public_key_b64"]
    if device_pubkey:
        key_params["device_public_key_b64"] = device_pubkey

    result = await signing_flow.prepare(d, d / current, field_spec, key_params)
    return result


@router.get("/sessions/{session_id}/signed-attrs/{revision}.der")
def download_signed_attrs(session_id: str, revision: int):
    d = _session_or_404(session_id)
    path = d / f"signed_attrs_{revision}.der"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(path, media_type="application/octet-stream", filename=path.name)


@router.get("/sessions/{session_id}/signer-key/{revision}.pem")
def download_signer_key(session_id: str, revision: int):
    d = _session_or_404(session_id)
    path = d / f"pki_{revision}" / "signer_key.pem"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(path, media_type="application/x-pem-file", filename=path.name)


@router.post("/sessions/{session_id}/sign-with-openssl/{revision}")
def sign_with_openssl(session_id: str, revision: int):
    """
    The 'automated' external-signing path: shells out to the real openssl
    binary against this session's own demo key. Still a real, independent
    signing operation -- pyHanko/this process never sees the private key
    used here beyond having generated it earlier and handed it off.
    """
    d = _session_or_404(session_id)
    key_path = d / f"pki_{revision}" / "signer_key.pem"
    attrs_path = d / f"signed_attrs_{revision}.der"
    if not key_path.exists() or not attrs_path.exists():
        raise HTTPException(status_code=400, detail="Prepare a signature first")

    sig_path = d / f"sig_{revision}.bin"
    try:
        subprocess.run(
            [
                "openssl",
                "dgst",
                "-sha256",
                "-sign",
                str(key_path),
                "-out",
                str(sig_path),
                str(attrs_path),
            ],
            check=True,
            capture_output=True,
        )
    except subprocess.CalledProcessError as e:
        raise HTTPException(
            status_code=500, detail=f"openssl failed: {e.stderr.decode(errors='replace')}"
        )
    return {"signature_base64": base64.b64encode(sig_path.read_bytes()).decode("ascii")}


@router.post("/sessions/{session_id}/finish")
async def finish(session_id: str, body: FinishRequest):
    d = _session_or_404(session_id)
    try:
        signature_bytes = base64.b64decode(body.signature_base64)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid base64 signature")

    state = json.loads((d / signing_flow.STATE_FILENAME).read_text())

    result = await signing_flow.finish(d, signature_bytes)

    meta = sessions.read_meta(session_id)
    signed_path = Path(result["signed_pdf_path"])
    meta["current_pdf"] = signed_path.name
    meta["revisions"].append(
        {
            "revision": state["revision"],
            "field_name": state["field_name"],
            "key_type": state["key_type"],
            "intact": result["intact"],
            "valid": result["valid"],
            "trusted": result["trusted"],
            "bottom_line": result["bottom_line"],
            "signer_cn": result["signer_cn"],
            "coverage": result["coverage"],
            "signed_pdf": signed_path.name,
        }
    )
    sessions.write_meta(session_id, meta)
    return result


@router.get("/sessions/{session_id}/timeline")
def get_timeline(session_id: str):
    _session_or_404(session_id)
    meta = sessions.read_meta(session_id)
    return {"revisions": meta["revisions"]}


@router.get("/sessions/{session_id}/download")
def download_signed_pdf(session_id: str):
    d = _session_or_404(session_id)
    meta = sessions.read_meta(session_id)
    current = meta.get("current_pdf")
    if not current or not current.startswith("signed_"):
        raise HTTPException(status_code=400, detail="No signed PDF yet")
    return FileResponse(d / current, media_type="application/pdf", filename="signed.pdf")
