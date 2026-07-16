"""
End-to-end test of the FastAPI layer itself (not just signing_flow directly):
upload -> prepare -> sign via the automated openssl route -> finish -> verify
the download and timeline endpoints. Confirms the HTTP plumbing around the
already-proven signing_flow module works too.
"""
import base64

from fastapi.testclient import TestClient

from app import sessions
from app.main import app
from .pdf_fixtures import make_blank_pdf


def test_full_wizard_flow_over_http(tmp_path, monkeypatch):
    monkeypatch.setattr(sessions, "SESSIONS_ROOT", tmp_path / "sessions")

    with TestClient(app) as client:
        r = client.post("/api/sessions")
        assert r.status_code == 200
        session_id = r.json()["session_id"]

        pdf_path = make_blank_pdf(tmp_path / "input.pdf")
        with open(pdf_path, "rb") as f:
            r = client.post(
                f"/api/sessions/{session_id}/upload",
                files={"file": ("input.pdf", f, "application/pdf")},
            )
        assert r.status_code == 200
        assert r.json()["empty_fields"] == []

        r = client.post(
            f"/api/sessions/{session_id}/prepare",
            json={
                "field_name": "Signature1",
                "page": 0,
                "box": [50, 50, 250, 100],
                "key_type": "rsa2048",
            },
        )
        assert r.status_code == 200
        prepared = r.json()
        assert prepared["field_name"] == "Signature1"

        r = client.post(f"/api/sessions/{session_id}/sign-with-openssl/1")
        assert r.status_code == 200
        sig_b64 = r.json()["signature_base64"]
        assert base64.b64decode(sig_b64)

        r = client.post(
            f"/api/sessions/{session_id}/finish", json={"signature_base64": sig_b64}
        )
        assert r.status_code == 200
        result = r.json()
        assert result["bottom_line"] is True

        r = client.get(f"/api/sessions/{session_id}/download")
        assert r.status_code == 200
        assert r.content.startswith(b"%PDF")

        r = client.get(f"/api/sessions/{session_id}/timeline")
        assert r.status_code == 200
        revisions = r.json()["revisions"]
        assert len(revisions) == 1
        assert revisions[0]["field_name"] == "Signature1"
        assert revisions[0]["bottom_line"] is True
