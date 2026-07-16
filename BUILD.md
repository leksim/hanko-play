# Build: pyHanko Interrupted Signing Playground

## What this is

A local training/playground web app that demonstrates pyHanko's **interrupted signing** workflow end-to-end with **real cryptography — nothing simulated**. The user uploads a PDF, places a signature field visually, the server prepares the document and exposes the real to-be-signed data, the signature is produced by an actual external signer (OpenSSL CLI and/or SoftHSM2), and the app embeds the returned signature into the PDF and validates it with pyHanko.

Primary reference (read this before writing signing code, and verify every pyHanko call against it — do not rely on memory):
https://docs.pyhanko.eu/en/latest/lib-guide/signing.html#interrupted-signing

Also consult:

- https://docs.pyhanko.eu/en/latest/lib-guide/sig-fields.html (field creation with coordinates)
- https://docs.pyhanko.eu/en/latest/lib-guide/validation.html (validation step)

## Stack (decided — do not deviate)

- **Backend:** Python 3.11+, FastAPI + uvicorn, pyHanko (latest), `cryptography` for demo PKI generation, `asn1crypto` (comes with pyHanko).
- **Frontend:** React + Vite + Tailwind, single-page wizard. Use **pdf.js** to render the uploaded PDF and let the user click-drag a rectangle on a page to place the signature field (send page number + PDF-space coordinates to the backend; remember pdf.js canvas y-axis is top-down while PDF user space is bottom-up — convert correctly).
- **No database.** Session state lives on disk under `./sessions/<uuid>/` (prepared PDF temp file, serialized state JSON, DER blobs). The app must survive a backend restart mid-flow: everything needed for step 2 is deserialized from disk.
- Must run on **macOS and Linux**. Provide a `Makefile` or `justfile` with `setup`, `dev`, `test` targets and a README with exact commands. Do not use Docker as a requirement (optional compose file is fine).

## The signing flow to implement (this is the core — get it exactly right)

This mirrors the "Basic interrupted signing example" in the docs:

**Step A — Prepare (server):**

1. `IncrementalPdfFileWriter` on the uploaded PDF.
2. `fields.append_signature_field` with a `SigFieldSpec` using the user's box coordinates (skip if the user chose an existing empty field — list existing empty sig fields and let them pick).
3. Build `signers.PdfSigner` with `PdfSignatureMetadata(field_name=..., md_algorithm='sha256')` and an `ExternalSigner(signing_cert=..., cert_registry=..., signature_value=<placeholder sized to key>)`.
4. `prep_digest, tbs_document, output = await pdf_signer.async_digest_doc_for_signing(w)`.
5. `signed_attrs = await ext_signer.signed_attrs(prep_digest.document_digest, 'sha256', use_pades=False)`.
6. Persist to the session dir: the `output` stream to a file, `signed_attrs.dump()` as DER, and the fields of `prep_digest` needed to reconstruct it (verify in the API docs what `PreparedByteRangeDigest` needs; serialize/deserialize it faithfully).

**Step B — External signing (real, two paths in the UI):**

- **Manual path (the teaching moment):** the UI shows, with copy buttons:
  - the document digest (hex) — labeled clearly as _informational, NOT what gets signed_,
  - a download link for `signed_attrs.der`,
  - the SHA-256 of the DER-encoded signed attributes — labeled as _this is what your key actually signs_,
  - the **exact** OpenSSL command for the generated demo key, e.g. `openssl dgst -sha256 -sign session_key.pem -out sig.bin signed_attrs.der` (verify the precise flags produce a signature pyHanko accepts for both RSA PKCS#1 v1.5 and ECDSA P-256; test both),
  - an upload control for `sig.bin`.
- **Automated path:** a "Sign with local OpenSSL" button that shells out to the `openssl` binary via `subprocess` against the same session key — this is still real external signing, not a mock. Optionally (nice-to-have, feature-flag it): a SoftHSM2 path using `python-pkcs11` or `pkcs11-tool`, with setup instructions in the README; do not block the main flow on SoftHSM being installed.

**Step C — Embed & validate (server):**

1. Reconstruct `ExternalSigner` with `signature_value=<uploaded sig bytes>`, same cert/registry.
2. `sig_cms = await ext_signer.async_sign_prescribed_attributes('sha256', signed_attrs=signed_attrs)` (reload `signed_attrs` from DER with the correct asn1crypto type — verify which one in the docs/source).
3. `prep_digest.fill_with_cms(output_handle, sig_cms)`.
4. Immediately run pyHanko validation on the result and render the outcome in the UI: intact/valid flags, signer CN, coverage, ByteRange. Show failures honestly (e.g. if the user uploads a signature over the wrong bytes, surface pyHanko's "cryptographically unsound" result — that's a feature of the playground, add a hint explaining the likely cause: signed the doc digest instead of the signed-attrs digest).
5. Offer the signed PDF for download.

**Multi-signer:** after embedding, offer "Add another signature" which starts a new cycle on the just-signed output as the new input (sequential incremental revisions — never parallel). The UI should show a signature timeline listing each embedded signature and its validation status.

## Demo PKI (real certs, generated locally)

- On first run (or per session, user's choice via UI toggle), generate with the `cryptography` library: a demo root CA + an end-entity signing cert. Support **RSA-2048** and **ECDSA P-256** (user picks; placeholder `signature_value` size must match — RSA-2048 → 256 bytes; for ECDSA verify what placeholder size is safe and whether `bytes_reserved` should be passed explicitly).
- Write the private key PEM into the session dir and expose it for download so the manual OpenSSL path works.
- Feed the CA into the `cert_registry` / validation context so validation can build the chain (use the demo root as a trust root in the `ValidationContext`).

## UI requirements

Wizard with a visible stepper: **1 Upload → 2 Place field → 3 Key & cert → 4 Prepare (digest view) → 5 Sign externally → 6 Embed & validate → 7 Download / add signer**.

- Make it genuinely educational: at each step, a collapsible "What just happened?" panel explaining the pyHanko concept (ByteRange, /Contents placeholder, signed attributes vs document digest, CMS structure). Render the byte-range layout as a simple visual bar (signed bytes vs placeholder gap).
- Hex viewers for digest values, monospace, copyable.
- Show raw API objects where instructive (e.g. pretty-print the parsed CMS `SignerInfo` after embedding).
- Handle errors as first-class UI states, not toasts that vanish.

## Non-negotiables

1. **No simulated signatures anywhere.** Every signature embedded must come from OpenSSL, SoftHSM, or user-uploaded bytes. No `bytes(256)` ever ends up in a final document.
2. **Verify the pyHanko API against the linked docs before use** — fetch the docs, don't guess method signatures. If the installed pyHanko version's API differs from the docs page, pin the version that matches and record it in `requirements.txt`.
3. **Write one end-to-end integration test** (pytest) that runs the whole flow headlessly against the FastAPI app: upload a generated sample PDF → place field → prepare → sign the signed-attrs DER with `subprocess` OpenSSL → upload signature → assert pyHanko validation reports intact **and** trusted (against the demo root). Run it for both RSA and ECDSA. This test is the proof that nothing is mocked. Run it and make it pass before declaring done.
4. Sequential multi-sign must be tested too: two signatures, both valid, first signature still valid after second is added.
5. Keep the backend signing logic in a single well-commented module (`signing_flow.py`) separate from FastAPI routes, so it can later be called from Elixir via erlport as two stateless functions: `prepare(session_dir, pdf_path, field_spec, key_params) -> state` and `finish(session_dir, signature_bytes) -> signed_pdf_path`. Document this seam in the README.

## Suggested order of work

1. `signing_flow.py` + demo PKI generation + the pytest e2e test with OpenSSL subprocess (get real signing working before any UI).
2. FastAPI routes wrapping the two stateless functions + session persistence.
3. React wizard: upload + pdf.js field placement.
4. Digest/sign/upload/embed/validate screens.
5. Multi-signer loop, educational panels, polish.

Do step 1 fully — including a passing test — before touching the frontend.
