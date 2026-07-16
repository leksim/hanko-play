"""
End-to-end proof that nothing in this app is mocked: every signature that
ends up embedded in a PDF here is produced by a real `openssl` subprocess
call against a real private key, never by pyHanko or by test code.
"""
import subprocess
from pathlib import Path

import pytest

from app import signing_flow
from .pdf_fixtures import make_blank_pdf


def _openssl_sign(session_dir: Path, prepared: dict, revision: int) -> bytes:
    """Runs the exact style of command the UI would show the user, for real."""
    key_path = session_dir / f"pki_{revision}" / "signer_key.pem"
    attrs_path = session_dir / f"signed_attrs_{revision}.der"
    sig_path = session_dir / f"sig_{revision}.bin"
    assert key_path.exists()
    assert attrs_path.exists()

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
    return sig_path.read_bytes()


@pytest.mark.asyncio
@pytest.mark.parametrize("key_type", ["rsa2048", "ecdsa_p256"])
async def test_prepare_sign_embed_validate_real_crypto(tmp_path, key_type):
    session_dir = tmp_path / "session"
    pdf_path = make_blank_pdf(tmp_path / "input.pdf")

    prepared = await signing_flow.prepare(
        session_dir,
        pdf_path,
        field_spec={"field_name": "Signature1", "page": 0, "box": (50, 50, 250, 100)},
        key_params={"key_type": key_type},
    )

    assert prepared["field_name"] == "Signature1"
    assert prepared["key_type"] == key_type
    assert len(prepared["document_digest_hex"]) == 64  # sha256 hex digest
    assert prepared["signed_attrs_der_hex"]
    assert "openssl dgst -sha256 -sign" in prepared["openssl_command"]

    sig_bytes = _openssl_sign(session_dir, prepared, revision=1)
    # Prove it's a real signature and not a stand-in: never all-zero, and
    # never literally the placeholder value pyHanko used for size estimation.
    assert sig_bytes != bytes(len(sig_bytes))
    assert any(b != 0 for b in sig_bytes)

    result = await signing_flow.finish(session_dir, sig_bytes)

    assert result["intact"] is True
    assert result["valid"] is True
    assert result["trusted"] is True
    assert result["bottom_line"] is True
    assert result["signer_cn"] == "Demo Signer"
    assert Path(result["signed_pdf_path"]).exists()


@pytest.mark.asyncio
async def test_wrong_bytes_signed_is_rejected(tmp_path):
    """
    Signing the raw document digest instead of the DER-encoded signed
    attributes (a common real-world mistake) must be caught by validation,
    not silently accepted -- this is the "teaching moment" failure mode
    the playground is meant to surface.
    """
    session_dir = tmp_path / "session"
    pdf_path = make_blank_pdf(tmp_path / "input.pdf")

    prepared = await signing_flow.prepare(
        session_dir,
        pdf_path,
        field_spec={"field_name": "Signature1", "page": 0, "box": (50, 50, 250, 100)},
        key_params={"key_type": "rsa2048"},
    )

    # Sign the *document digest* directly instead of signed_attrs.der.
    key_path = session_dir / f"pki_{prepared['revision']}" / "signer_key.pem"
    digest_path = session_dir / "wrong_input.bin"
    digest_path.write_bytes(bytes.fromhex(prepared["document_digest_hex"]))
    sig_path = session_dir / "wrong_sig.bin"
    subprocess.run(
        [
            "openssl",
            "dgst",
            "-sha256",
            "-sign",
            str(key_path),
            "-out",
            str(sig_path),
            str(digest_path),
        ],
        check=True,
        capture_output=True,
    )

    result = await signing_flow.finish(session_dir, sig_path.read_bytes())
    assert result["valid"] is False
    assert result["bottom_line"] is False


@pytest.mark.asyncio
@pytest.mark.parametrize("key_type", ["rsa2048", "ecdsa_p256"])
async def test_sequential_multi_sign(tmp_path, key_type):
    """Two signatures on the same document, sequentially; both remain valid."""
    pdf_path = make_blank_pdf(tmp_path / "input.pdf")

    session_dir_1 = tmp_path / "session1"
    prepared_1 = await signing_flow.prepare(
        session_dir_1,
        pdf_path,
        field_spec={"field_name": "Signature1", "page": 0, "box": (50, 50, 250, 100)},
        key_params={"key_type": key_type},
    )
    sig_1 = _openssl_sign(session_dir_1, prepared_1, revision=1)
    result_1 = await signing_flow.finish(session_dir_1, sig_1)
    assert result_1["bottom_line"] is True

    once_signed_pdf = Path(result_1["signed_pdf_path"])

    session_dir_2 = tmp_path / "session2"
    prepared_2 = await signing_flow.prepare(
        session_dir_2,
        once_signed_pdf,
        field_spec={"field_name": "Signature2", "page": 0, "box": (300, 50, 500, 100)},
        key_params={"key_type": key_type},
    )
    sig_2 = _openssl_sign(session_dir_2, prepared_2, revision=1)
    result_2 = await signing_flow.finish(session_dir_2, sig_2)
    assert result_2["bottom_line"] is True

    twice_signed_pdf = Path(result_2["signed_pdf_path"])

    # Re-validate the FIRST signature against the final, twice-signed
    # document to prove it's still intact after the second revision.
    from pyhanko.pdf_utils.reader import PdfFileReader
    from pyhanko.sign.validation import async_validate_pdf_signature
    from pyhanko_certvalidator import ValidationContext
    from pyhanko.keys import load_cert_from_pemder

    root_cert = load_cert_from_pemder(str(session_dir_1 / "pki_1" / "root_ca.pem"))
    with open(twice_signed_pdf, "rb") as f:
        reader = PdfFileReader(f)
        sigs = {s.field_name: s for s in reader.embedded_signatures}
        assert set(sigs) == {"Signature1", "Signature2"}
        status_1 = await async_validate_pdf_signature(
            sigs["Signature1"],
            signer_validation_context=ValidationContext(
                trust_roots=[root_cert], allow_fetching=False
            ),
        )
        assert status_1.bottom_line is True
