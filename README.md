# pyHanko Interrupted Signing Playground

A local training/playground web app that demonstrates pyHanko's
[interrupted signing](https://docs.pyhanko.eu/en/latest/lib-guide/signing.html#interrupted-signing)
workflow end-to-end with **real cryptography — nothing simulated**.

Upload a PDF, place a signature field visually, and the server prepares the
document and exposes the real to-be-signed data. The signature itself is
produced by an actual external signer (OpenSSL, run either automatically or
by hand) and then embedded back into the PDF and validated with pyHanko.
Every step along the way explains the pyHanko/PDF-signing concept in play.

See [BUILD.md](BUILD.md) for the full design spec and [CLAUDE.md](CLAUDE.md)
for architecture notes aimed at an AI coding assistant working in this repo.

## Requirements

- Python 3.11–3.13 (tested against 3.13; pin your own version if the
  installed pyHanko/cryptography wheels don't yet support 3.14+)
- Node.js 18+
- The `openssl` CLI on your `PATH` (present by default on macOS and Linux)

## Setup

```
make setup
```

This creates `backend/.venv`, installs the pinned Python dependencies from
`backend/requirements.txt`, and runs `npm install` in `frontend/`.

## Running it

```
make dev
```

Starts the FastAPI backend on `http://127.0.0.1:8000` and the Vite dev
server on `http://127.0.0.1:5173` together (Ctrl+C stops both). The frontend
proxies `/api` requests to the backend, so just open
`http://127.0.0.1:5173`.

To run them separately (e.g. in two terminals):

```
make dev-backend
make dev-frontend
```

## Testing

```
make test
```

Runs the backend's pytest suite, including the end-to-end test that proves
nothing is mocked: it drives the full prepare → sign (via a real `openssl`
subprocess) → embed → validate flow for both RSA-2048 and ECDSA P-256, plus
a sequential multi-signature scenario and a deliberately-wrong-input case
that pyHanko should reject.

## Architecture

- **`backend/app/signing_flow.py`** — the core interrupted-signing logic,
  kept free of any FastAPI/HTTP concerns. Exposes exactly two stateless
  entry points:

  ```
  prepare(session_dir, pdf_path, field_spec, key_params) -> state
  finish(session_dir, signature_bytes) -> signed_pdf_path
  ```

  Everything `finish()` needs is persisted to `session_dir` by `prepare()`
  rather than passed in memory, which is what lets the flow survive a
  backend restart in between the two calls. This module is deliberately
  structured so it could later be called from Elixir via erlport as two
  stateless functions, without needing to touch FastAPI at all.

- **`backend/app/demo_pki.py`** — generates a throwaway root CA + end-entity
  signing certificate (RSA-2048 or ECDSA P-256) per signing round, using the
  `cryptography` library. Scoped per-revision, not per-session: each
  signing round in the wizard lets the user pick the algorithm again, so
  the key material has to actually match that choice.

- **`backend/app/routes.py`** / **`main.py`** — the FastAPI layer. No
  database — all session state lives on disk under `backend/sessions/<uuid>/`
  (prepared PDF, DER blobs, generated PKI, a small `state.json` /
  `meta.json`), so the app can be restarted mid-flow.

- **`frontend/src/App.jsx`** — orchestrates the 7-step wizard (Upload →
  Place field → Key & cert → Prepare → Sign externally → Embed & validate →
  Download). Side-effecting API calls (`prepare`, `finish`) are triggered
  from user-gesture event handlers rather than `useEffect` on mount, which
  sidesteps React 19 Strict Mode's dev-only double-invoke of effects (those
  calls aren't idempotent — each one creates a new revision).

- **`frontend/src/components/PdfFieldPicker.jsx`** — renders the PDF with
  pdf.js and lets the user click-drag a rectangle to place the signature
  field, converting from pdf.js's top-down canvas coordinates to PDF user
  space's bottom-up coordinates.

## Non-negotiables (see BUILD.md for the full list)

- No simulated signatures ever land in a final PDF — every signature comes
  from OpenSSL (automated or manual) or a user-uploaded file.
- The "wrong bytes signed" failure mode (signing the document digest
  instead of `signed_attrs.der`) is surfaced honestly as a validation
  failure, with an explanation — that's a deliberate teaching moment, not a
  bug to hide.

## Known scope cut

The SoftHSM2/PKCS#11 external-signing path mentioned in BUILD.md as a
nice-to-have is not implemented. The manual and automated OpenSSL paths
cover the "real external signer" requirement; SoftHSM2 support would be a
natural follow-up, feature-flagged so it doesn't block the main flow when
SoftHSM isn't installed.
