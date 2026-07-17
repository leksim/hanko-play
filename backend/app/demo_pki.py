"""
Generates a throwaway root CA + end-entity signing certificate for the
playground, entirely with the `cryptography` library (no pyHanko involved
in key generation — pyHanko only ever sees the resulting certificates).

Everything here is demo-only PKI: short-lived, no revocation infrastructure,
no passphrase on the private key. Never reuse this for anything real.
"""
from __future__ import annotations

import datetime
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.x509.oid import NameOID

KeyType = Literal["rsa2048", "ecdsa_p256"]


@dataclass
class DemoPKI:
    key_type: KeyType
    root_cert_pem: bytes
    leaf_cert_pem: bytes
    leaf_key_pem: bytes

    root_cert_path: Path
    leaf_cert_path: Path
    leaf_key_path: Path


def _make_key(key_type: KeyType):
    if key_type == "rsa2048":
        return rsa.generate_private_key(public_exponent=65537, key_size=2048)
    elif key_type == "ecdsa_p256":
        return ec.generate_private_key(ec.SECP256R1())
    raise ValueError(f"Unsupported key_type: {key_type}")


def _signing_hash(key_type: KeyType):
    # Both RSA and ECDSA demo certs use SHA-256, matching the md_algorithm
    # used for the PDF signature itself.
    return hashes.SHA256()


def generate_demo_pki(pki_dir: Path, key_type: KeyType) -> DemoPKI:
    """
    Generates a fresh root CA + end-entity cert/key pair and writes them to
    disk under pki_dir. Returns a DemoPKI describing the result.

    Scoped per-revision (not per-session): each signing round lets the user
    pick RSA or ECDSA again, so the key material has to actually match that
    choice rather than silently reusing whatever was generated for an
    earlier round in the same session.
    """
    now = datetime.datetime.now(datetime.timezone.utc)

    root_key = _make_key(key_type)
    root_name = x509.Name(
        [
            x509.NameAttribute(NameOID.COMMON_NAME, "pyHanko Playground Demo Root CA"),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "pyHanko Playground"),
        ]
    )
    root_cert = (
        x509.CertificateBuilder()
        .subject_name(root_name)
        .issuer_name(root_name)
        .public_key(root_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=5))
        .not_valid_after(now + datetime.timedelta(days=1))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=False,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=True,
                crl_sign=True,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(root_key.public_key()),
            critical=False,
        )
        .sign(root_key, _signing_hash(key_type))
    )

    leaf_key = _make_key(key_type)
    leaf_name = x509.Name(
        [
            x509.NameAttribute(NameOID.COMMON_NAME, "Demo Signer"),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "pyHanko Playground"),
        ]
    )
    leaf_cert = (
        x509.CertificateBuilder()
        .subject_name(leaf_name)
        .issuer_name(root_name)
        .public_key(leaf_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=5))
        .not_valid_after(now + datetime.timedelta(days=1))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=True,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=False,
                crl_sign=False,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(leaf_key.public_key()),
            critical=False,
        )
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(root_key.public_key()),
            critical=False,
        )
        .sign(root_key, _signing_hash(key_type))
    )

    root_cert_pem = root_cert.public_bytes(serialization.Encoding.PEM)
    leaf_cert_pem = leaf_cert.public_bytes(serialization.Encoding.PEM)
    leaf_key_pem = leaf_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )

    pki_dir.mkdir(parents=True, exist_ok=True)
    root_cert_path = pki_dir / "root_ca.pem"
    leaf_cert_path = pki_dir / "signer_cert.pem"
    leaf_key_path = pki_dir / "signer_key.pem"
    root_cert_path.write_bytes(root_cert_pem)
    leaf_cert_path.write_bytes(leaf_cert_pem)
    leaf_key_path.write_bytes(leaf_key_pem)

    return DemoPKI(
        key_type=key_type,
        root_cert_pem=root_cert_pem,
        leaf_cert_pem=leaf_cert_pem,
        leaf_key_pem=leaf_key_pem,
        root_cert_path=root_cert_path,
        leaf_cert_path=leaf_cert_path,
        leaf_key_path=leaf_key_path,
    )


def issue_leaf_for_external_key(
    pki_dir: Path,
    key_type: KeyType,
    spki_der: bytes,
    subject_cn: str = "eCitizen Document Signer",
) -> DemoPKI:
    """
    Like generate_demo_pki, but the end-entity (leaf) certificate is issued
    around an *externally held* public key -- the device's hardware-backed
    ECDSA P-256 key whose private half never leaves the Keystore/Secure
    Enclave. The server therefore never possesses the signing key; it only
    binds the supplied public key into a cert chained to the demo root CA.

    `spki_der` is a DER-encoded X.509 SubjectPublicKeyInfo (exactly what
    Android's `PublicKey.getEncoded()` / iOS SecKey external representation,
    re-wrapped as SPKI, produce).

    No signer_key.pem is written -- an empty placeholder is left so the
    unchanged load_demo_pki()/finish() path can still read the directory.
    """
    now = datetime.datetime.now(datetime.timezone.utc)

    device_pubkey = serialization.load_der_public_key(spki_der)

    # Root CA is still server-generated (this stands in for your real PKI's
    # issuing CA). Only the leaf is bound to the device's public key.
    root_key = _make_key(key_type)
    root_name = x509.Name(
        [
            x509.NameAttribute(NameOID.COMMON_NAME, "eCitizen Demo Issuing CA"),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "eCitizen"),
        ]
    )
    root_cert = (
        x509.CertificateBuilder()
        .subject_name(root_name)
        .issuer_name(root_name)
        .public_key(root_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=5))
        .not_valid_after(now + datetime.timedelta(days=1))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=False,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=True,
                crl_sign=True,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(root_key.public_key()),
            critical=False,
        )
        .sign(root_key, _signing_hash(key_type))
    )

    leaf_name = x509.Name(
        [
            x509.NameAttribute(NameOID.COMMON_NAME, subject_cn),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "eCitizen"),
        ]
    )
    leaf_cert = (
        x509.CertificateBuilder()
        .subject_name(leaf_name)
        .issuer_name(root_name)
        .public_key(device_pubkey)  # <-- the device's public key, not ours
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=5))
        .not_valid_after(now + datetime.timedelta(days=1))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=True,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=False,
                crl_sign=False,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(device_pubkey),
            critical=False,
        )
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(root_key.public_key()),
            critical=False,
        )
        .sign(root_key, _signing_hash(key_type))
    )

    root_cert_pem = root_cert.public_bytes(serialization.Encoding.PEM)
    leaf_cert_pem = leaf_cert.public_bytes(serialization.Encoding.PEM)

    pki_dir.mkdir(parents=True, exist_ok=True)
    root_cert_path = pki_dir / "root_ca.pem"
    leaf_cert_path = pki_dir / "signer_cert.pem"
    leaf_key_path = pki_dir / "signer_key.pem"
    root_cert_path.write_bytes(root_cert_pem)
    leaf_cert_path.write_bytes(leaf_cert_pem)
    # No private key server-side: leave an empty placeholder so the existing
    # load_demo_pki()/finish() path (which reads but never uses the leaf key
    # in the external-signer flow) keeps working unchanged.
    leaf_key_path.write_bytes(b"")

    return DemoPKI(
        key_type=key_type,
        root_cert_pem=root_cert_pem,
        leaf_cert_pem=leaf_cert_pem,
        leaf_key_pem=b"",
        root_cert_path=root_cert_path,
        leaf_cert_path=leaf_cert_path,
        leaf_key_path=leaf_key_path,
    )


def load_demo_pki(pki_dir: Path, key_type: KeyType) -> DemoPKI:
    """Reloads a previously-generated DemoPKI from disk (for resuming after a restart)."""
    root_cert_path = pki_dir / "root_ca.pem"
    leaf_cert_path = pki_dir / "signer_cert.pem"
    leaf_key_path = pki_dir / "signer_key.pem"
    return DemoPKI(
        key_type=key_type,
        root_cert_pem=root_cert_path.read_bytes(),
        leaf_cert_pem=leaf_cert_path.read_bytes(),
        leaf_key_pem=leaf_key_path.read_bytes(),
        root_cert_path=root_cert_path,
        leaf_cert_path=leaf_cert_path,
        leaf_key_path=leaf_key_path,
    )
