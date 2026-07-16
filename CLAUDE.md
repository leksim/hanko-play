# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project status

Implemented and working end-to-end (backend + frontend + tests), verified against a real browser and a real `openssl` subprocess — see [README.md](README.md) for setup/dev/test commands and an architecture summary. `BUILD.md` remains the authoritative spec; read it in full before making non-trivial changes, and keep this file and the README in sync with it if it evolves. One documented scope cut: the optional SoftHSM2/PKCS#11 signing path from BUILD.md is not implemented (see README's "Known scope cut").

## What this is

A local training/playground web app demonstrating pyHanko's **interrupted signing** workflow end-to-end with **real cryptography — nothing simulated**. User uploads a PDF, places a signature field visually, the server prepares the document and exposes the real to-be-signed data, an external signer (OpenSSL CLI and/or SoftHSM2) produces the actual signature, and the app embeds it and validates with pyHanko.

Primary reference — verify every pyHanko call against this, don't rely on memory:
https://docs.pyhanko.eu/en/latest/lib-guide/signing.html#interrupted-signing

Also consult:
- https://docs.pyhanko.eu/en/latest/lib-guide/sig-fields.html (signature field creation with coordinates)
- https://docs.pyhanko.eu/en/latest/lib-guide/validation.html (validation step)

## Stack (decided — do not deviate)

- **Backend:** Python 3.11+, FastAPI + uvicorn, pyHanko (latest), `cryptography` (demo PKI generation), `asn1crypto` (comes with pyHanko).
- **Frontend:** React + Vite + Tailwind, single-page wizard. pdf.js renders the uploaded PDF and lets the user click-drag a rectangle to place the signature field. pdf.js canvas y-axis is top-down; PDF user space is bottom-up — convert correctly when sending coordinates to the backend.
- **No database.** Session state lives on disk under `./sessions/<uuid>/` (prepared PDF temp file, serialized state JSON, DER blobs). The app must survive a backend restart mid-flow — everything needed to resume is deserialized from disk.
- Runs on **macOS and Linux**. `Makefile` with `setup`, `dev`, `dev-backend`, `dev-frontend`, `test`, `clean` targets at the repo root. No Docker requirement.

## The signing flow (this is the core — get it exactly right)

Mirrors the "Basic interrupted signing example" in the pyHanko docs.

**Step A — Prepare (server):**
1. `IncrementalPdfFileWriter` on the uploaded PDF.
2. `fields.append_signature_field` with a `SigFieldSpec` from the user's box coordinates (or reuse an existing empty field the user picked).
3. Build `signers.PdfSigner` with `PdfSignatureMetadata(field_name=..., md_algorithm='sha256')` and an `ExternalSigner(signing_cert=..., cert_registry=..., signature_value=<placeholder sized to key>)`.
4. `prep_digest, tbs_document, output = await pdf_signer.async_digest_doc_for_signing(w)`.
5. `signed_attrs = await ext_signer.signed_attrs(prep_digest.document_digest, 'sha256', use_pades=False)`.
6. Persist to the session dir: the `output` stream, `signed_attrs.dump()` as DER, and whatever fields of `prep_digest` are needed to reconstruct it (check the API for what `PreparedByteRangeDigest` needs).

**Step B — External signing (real, two UI paths):**
- **Manual (the teaching moment):** show the document digest (hex, labeled "informational, NOT what gets signed"), a download link for `signed_attrs.der`, the SHA-256 of the DER-encoded signed attributes (labeled "this is what your key actually signs"), the exact OpenSSL command for the demo key (e.g. `openssl dgst -sha256 -sign session_key.pem -out sig.bin signed_attrs.der` — verify it works for both RSA PKCS#1 v1.5 and ECDSA P-256), and an upload control for `sig.bin`.
- **Automated:** a button that shells out to `openssl` via `subprocess` against the same session key — still real external signing, not a mock. Optional/feature-flagged: SoftHSM2 via `python-pkcs11` or `pkcs11-tool`; must not block the main flow if SoftHSM isn't installed.

**Step C — Embed & validate (server):**
1. Reconstruct `ExternalSigner` with `signature_value=<uploaded sig bytes>`, same cert/registry.
2. `sig_cms = await ext_signer.async_sign_prescribed_attributes('sha256', signed_attrs=signed_attrs)` (reload `signed_attrs` from DER with the correct asn1crypto type).
3. `prep_digest.fill_with_cms(output_handle, sig_cms)`.
4. Run pyHanko validation immediately; render intact/valid flags, signer CN, coverage, ByteRange. Surface failures honestly (e.g. "cryptographically unsound" if the user signed the wrong bytes) with a hint about the likely cause (doc digest vs. signed-attrs digest confusion).
5. Offer the signed PDF for download.

**Multi-signer:** "Add another signature" starts a new cycle on the just-signed output as the new input — sequential incremental revisions, never parallel. UI shows a timeline of each embedded signature and its validation status.

## Demo PKI (real certs, generated locally)

- Generate with `cryptography`: a demo root CA + end-entity signing cert, on first run or per-session via a UI toggle. Support both **RSA-2048** and **ECDSA P-256** (placeholder `signature_value` size must match key — RSA-2048 → 256 bytes; verify safe placeholder size / whether `bytes_reserved` needs to be explicit for ECDSA).
- Write the private key PEM into the session dir and expose it for download (needed for the manual OpenSSL path).
- Feed the CA into the `cert_registry`/`ValidationContext` as a trust root so validation can build the chain.

## UI structure

Wizard with a visible stepper: **1 Upload → 2 Place field → 3 Key & cert → 4 Prepare (digest view) → 5 Sign externally → 6 Embed & validate → 7 Download / add signer**.

- Each step has a collapsible "What just happened?" panel explaining the pyHanko concept in play (ByteRange, `/Contents` placeholder, signed attributes vs. document digest, CMS structure). Render the byte-range layout as a visual bar (signed bytes vs. placeholder gap).
- Hex viewers for digests: monospace, copyable.
- Pretty-print raw API objects where instructive (e.g. parsed CMS `SignerInfo` after embedding).
- Errors are first-class UI states, not vanishing toasts.

## Non-negotiables

1. **No simulated signatures anywhere.** Every embedded signature comes from OpenSSL, SoftHSM, or user-uploaded bytes. No `bytes(256)` ever ends up in a final document.
2. **Verify the pyHanko API against the live docs before use** — fetch and check, don't guess method signatures. If the installed pyHanko version's API differs from the docs, pin the matching version and record it in `requirements.txt`.
3. **One end-to-end pytest** exercising the whole flow headlessly against the FastAPI app: upload a generated sample PDF → place field → prepare → sign the signed-attrs DER via `subprocess` OpenSSL → upload signature → assert pyHanko validation reports intact **and** trusted against the demo root. Run for both RSA and ECDSA. This test is the proof nothing is mocked — it must pass before declaring any work done.
4. Sequential multi-sign must be tested too: two signatures, both valid, first still valid after the second is added.
5. Keep signing logic in a single well-commented `signing_flow.py`, separate from FastAPI routes, structured as two stateless functions so it could later be called from Elixir via erlport: `prepare(session_dir, pdf_path, field_spec, key_params) -> state` and `finish(session_dir, signature_bytes) -> signed_pdf_path`. Document this seam in the README.

## Suggested build order

1. `signing_flow.py` + demo PKI generation + the pytest e2e test with OpenSSL subprocess signing — get real signing working and tested before any UI.
2. FastAPI routes wrapping the two stateless functions + session persistence.
3. React wizard: upload + pdf.js field placement.
4. Digest/sign/upload/embed/validate screens.
5. Multi-signer loop, educational panels, polish.

Do step 1 fully — including a passing test — before touching the frontend.
