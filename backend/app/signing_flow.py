"""
Core interrupted-signing logic, kept deliberately free of any FastAPI/HTTP
concerns so it can be called from anywhere (a route handler, a test, or --
per the seam this module is designed around -- an external process via
erlport from Elixir).

Two stateless entry points, mirroring pyHanko's "Basic interrupted signing
example" (https://docs.pyhanko.eu/en/latest/lib-guide/signing.html#interrupted-signing):

    prepare(session_dir, pdf_path, field_spec, key_params) -> state
    finish(session_dir, signature_bytes) -> signed_pdf_path

All state that "step 2" (finish) needs is read back from session_dir, not
passed in-memory -- this is what lets the flow survive a process restart
between the two calls, and it's the property that makes this genuinely an
"interrupted" signing flow rather than a synchronous one just split into two
function calls.

No signature is ever produced in this module except by embedding whatever
signature bytes the caller obtained externally (OpenSSL, SoftHSM, or a
manual upload) -- see ExternalSigner below, which never performs a real
cryptographic operation itself.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Optional, TypedDict

from asn1crypto import cms
from pyhanko.keys import load_cert_from_pemder
from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
from pyhanko.pdf_utils.reader import PdfFileReader
from pyhanko.sign.fields import SigFieldSpec, append_signature_field, enumerate_sig_fields
from pyhanko.sign.signers import ExternalSigner, PdfSignatureMetadata, PdfSigner
from pyhanko.sign.signers.pdf_byterange import PreparedByteRangeDigest
from pyhanko.sign.validation import EmbeddedPdfSignature, async_validate_pdf_signature
from pyhanko_certvalidator import ValidationContext
from pyhanko_certvalidator.registry import SimpleCertificateStore

from . import demo_pki

KeyType = demo_pki.KeyType
MD_ALGORITHM = "sha256"

STATE_FILENAME = "state.json"


class FieldSpec(TypedDict, total=False):
    # Either place a brand-new field at the given box on the given page...
    field_name: str
    page: int
    box: tuple  # (llx, lly, urx, ury)
    # ...or set use_existing=True to sign an existing empty field named
    # field_name instead of creating a new one.
    use_existing: bool


class KeyParams(TypedDict, total=False):
    key_type: KeyType
    # When present, the leaf cert is issued around this device-held public key
    # (base64 DER SubjectPublicKeyInfo) and no server-side signing key exists.
    # The device (hardware Keystore/Secure Enclave) is the external signer.
    device_public_key_b64: str


@dataclass
class PrepareResult:
    revision: int
    field_name: str
    key_type: str
    md_algorithm: str
    document_digest_hex: str
    signed_attrs_der_hex: str
    signed_attrs_sha256_hex: str
    openssl_command: str
    signer_cert_pem: str
    signer_key_pem: str
    root_cert_pem: str
    reserved_region_start: int
    reserved_region_end: int
    total_size: int

    def to_dict(self) -> dict:
        return {
            "revision": self.revision,
            "field_name": self.field_name,
            "key_type": self.key_type,
            "md_algorithm": self.md_algorithm,
            "document_digest_hex": self.document_digest_hex,
            "signed_attrs_der_hex": self.signed_attrs_der_hex,
            "signed_attrs_sha256_hex": self.signed_attrs_sha256_hex,
            "openssl_command": self.openssl_command,
            "signer_cert_pem": self.signer_cert_pem,
            "signer_key_pem": self.signer_key_pem,
            "root_cert_pem": self.root_cert_pem,
            "reserved_region_start": self.reserved_region_start,
            "reserved_region_end": self.reserved_region_end,
            "total_size": self.total_size,
        }


@dataclass
class FinishResult:
    signed_pdf_path: str
    intact: bool
    valid: bool
    trusted: bool
    bottom_line: bool
    signer_cn: str
    coverage: str

    def to_dict(self) -> dict:
        return {
            "signed_pdf_path": self.signed_pdf_path,
            "intact": self.intact,
            "valid": self.valid,
            "trusted": self.trusted,
            "bottom_line": self.bottom_line,
            "signer_cn": self.signer_cn,
            "coverage": self.coverage,
        }


def _work_pdf_path(session_dir: Path, revision: int) -> Path:
    return session_dir / f"work_{revision}.pdf"


def _signed_attrs_path(session_dir: Path, revision: int) -> Path:
    return session_dir / f"signed_attrs_{revision}.der"


def _pki_dir(session_dir: Path, revision: int) -> Path:
    return session_dir / f"pki_{revision}"


def _next_revision(session_dir: Path) -> int:
    existing = sorted(session_dir.glob("signed_*.pdf"))
    return len(existing) + 1


def _hash_of_sha256(data: bytes) -> str:
    import hashlib

    return hashlib.sha256(data).hexdigest()


def _openssl_sign_command(key_type: str, key_filename: str, attrs_filename: str, sig_filename: str) -> str:
    # Both RSA (PKCS#1 v1.5) and ECDSA (DER-encoded r,s) signatures produced
    # by `openssl dgst -sign` are exactly what pyHanko/CMS expects here --
    # there is no algorithm-specific flag needed beyond the digest choice.
    return f"openssl dgst -sha256 -sign {key_filename} -out {sig_filename} {attrs_filename}"


def list_empty_signature_fields(pdf_path: Path) -> list:
    """Lists names of existing, empty signature fields the user could reuse."""
    with open(pdf_path, "rb") as inf:
        reader = PdfFileReader(inf)
        return [
            name
            for name, _value, _ref in enumerate_sig_fields(reader, filled_status=False)
        ]


async def prepare(
    session_dir: Path,
    pdf_path: Path,
    field_spec: FieldSpec,
    key_params: KeyParams,
) -> dict:
    """
    Step A of the interrupted signing flow. Prepares the document up to and
    including the point where the /ByteRange digest is computed, and derives
    the signed attributes that must actually be cryptographically signed.
    Persists everything needed to resume in `finish()` to session_dir.
    """
    session_dir = Path(session_dir)
    session_dir.mkdir(parents=True, exist_ok=True)

    key_type: KeyType = key_params.get("key_type", "rsa2048")
    revision = _next_revision(session_dir)
    field_name = field_spec.get("field_name") or f"Signature{revision}"

    device_pubkey_b64 = key_params.get("device_public_key_b64")
    if device_pubkey_b64:
        # Device-held-key path: leaf cert is bound to the phone's hardware
        # public key; the server never has the private key. The phone is the
        # external signer (in place of the openssl/demo-key path).
        import base64

        pki = demo_pki.issue_leaf_for_external_key(
            _pki_dir(session_dir, revision),
            key_type,
            base64.b64decode(device_pubkey_b64),
        )
    else:
        pki = demo_pki.generate_demo_pki(_pki_dir(session_dir, revision), key_type)

    signer_cert = load_cert_from_pemder(str(pki.leaf_cert_path))
    root_cert = load_cert_from_pemder(str(pki.root_cert_path))
    cert_registry = SimpleCertificateStore.from_certs([root_cert])

    with open(pdf_path, "rb") as inf:
        w = IncrementalPdfFileWriter(inf)

        if not field_spec.get("use_existing"):
            box = tuple(field_spec.get("box", (0, 0, 0, 0)))
            page = field_spec.get("page", 0)
            append_signature_field(
                w, SigFieldSpec(sig_field_name=field_name, on_page=page, box=box)
            )

        # Placeholder ExternalSigner: signature_value is left at its default
        # (a 256-byte zero placeholder), which only ever drives the /Contents
        # size estimate and dry-run digest -- it never reaches the final file.
        placeholder_signer = ExternalSigner(
            signing_cert=signer_cert,
            cert_registry=cert_registry,
        )
        pdf_signer = PdfSigner(
            PdfSignatureMetadata(field_name=field_name, md_algorithm=MD_ALGORITHM),
            signer=placeholder_signer,
        )

        prep_digest, tbs_document, output = await pdf_signer.async_digest_doc_for_signing(w)

        signed_attrs = await placeholder_signer.signed_attrs(
            prep_digest.document_digest, MD_ALGORITHM, use_pades=False
        )

    work_path = _work_pdf_path(session_dir, revision)
    output.seek(0)
    work_path.write_bytes(output.read())

    signed_attrs_der = signed_attrs.dump()
    _signed_attrs_path(session_dir, revision).write_bytes(signed_attrs_der)

    state = {
        "revision": revision,
        "field_name": field_name,
        "key_type": key_type,
        "md_algorithm": MD_ALGORITHM,
        "document_digest_hex": prep_digest.document_digest.hex(),
        "reserved_region_start": prep_digest.reserved_region_start,
        "reserved_region_end": prep_digest.reserved_region_end,
    }
    (session_dir / STATE_FILENAME).write_text(json.dumps(state, indent=2))

    signed_attrs_sha256_hex = _hash_of_sha256(signed_attrs_der)
    openssl_command = _openssl_sign_command(
        key_type,
        str(pki.leaf_key_path.name),
        _signed_attrs_path(session_dir, revision).name,
        f"sig_{revision}.bin",
    )

    result = PrepareResult(
        revision=revision,
        field_name=field_name,
        key_type=key_type,
        md_algorithm=MD_ALGORITHM,
        document_digest_hex=prep_digest.document_digest.hex(),
        signed_attrs_der_hex=signed_attrs_der.hex(),
        signed_attrs_sha256_hex=signed_attrs_sha256_hex,
        openssl_command=openssl_command,
        signer_cert_pem=pki.leaf_cert_pem.decode("ascii"),
        signer_key_pem=pki.leaf_key_pem.decode("ascii"),
        root_cert_pem=pki.root_cert_pem.decode("ascii"),
        reserved_region_start=prep_digest.reserved_region_start,
        reserved_region_end=prep_digest.reserved_region_end,
        total_size=work_path.stat().st_size,
    )
    return result.to_dict()


async def finish(session_dir: Path, signature_bytes: bytes) -> dict:
    """
    Step C of the interrupted signing flow. Reloads everything persisted by
    `prepare()`, embeds the externally-produced signature into the CMS
    object, fills it into the reserved /Contents region, and immediately
    validates the result with pyHanko.
    """
    session_dir = Path(session_dir)
    state = json.loads((session_dir / STATE_FILENAME).read_text())

    revision = state["revision"]
    field_name = state["field_name"]
    key_type: KeyType = state["key_type"]
    md_algorithm = state["md_algorithm"]

    pki = demo_pki.load_demo_pki(_pki_dir(session_dir, revision), key_type)
    signer_cert = load_cert_from_pemder(str(pki.leaf_cert_path))
    root_cert = load_cert_from_pemder(str(pki.root_cert_path))
    cert_registry = SimpleCertificateStore.from_certs([root_cert])

    prep_digest = PreparedByteRangeDigest(
        document_digest=bytes.fromhex(state["document_digest_hex"]),
        reserved_region_start=state["reserved_region_start"],
        reserved_region_end=state["reserved_region_end"],
    )
    signed_attrs_der = _signed_attrs_path(session_dir, revision).read_bytes()
    signed_attrs = cms.CMSAttributes.load(signed_attrs_der)

    real_signer = ExternalSigner(
        signing_cert=signer_cert,
        cert_registry=cert_registry,
        signature_value=signature_bytes,
    )
    sig_cms = await real_signer.async_sign_prescribed_attributes(
        md_algorithm, signed_attrs
    )

    work_path = _work_pdf_path(session_dir, revision)
    signed_path = session_dir / f"signed_{revision}.pdf"
    signed_path.write_bytes(work_path.read_bytes())

    with open(signed_path, "r+b") as f:
        prep_digest.fill_with_cms(f, sig_cms)

    with open(signed_path, "rb") as f:
        reader = PdfFileReader(f)
        embedded_sig = next(
            (s for s in reader.embedded_signatures if s.field_name == field_name),
            reader.embedded_signatures[-1],
        )
        validation_context = ValidationContext(
            trust_roots=[root_cert], allow_fetching=False
        )
        status = await async_validate_pdf_signature(
            embedded_sig, signer_validation_context=validation_context
        )

    result = FinishResult(
        signed_pdf_path=str(signed_path),
        intact=status.intact,
        valid=status.valid,
        trusted=status.trusted,
        bottom_line=status.bottom_line,
        signer_cn=status.signing_cert.subject.native.get("common_name", status.signing_cert.subject.human_friendly),
        coverage=status.coverage.name if status.coverage else "UNCLEAR",
    )
    return result.to_dict()
