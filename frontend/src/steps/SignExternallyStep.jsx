import { useState } from "react";
import { signWithOpenssl, signedAttrsUrl, signerKeyUrl, bytesToBase64 } from "../api";
import InfoPanel from "../components/InfoPanel";

export default function SignExternallyStep({ sessionId, prepared, onSigned }) {
  const [mode, setMode] = useState("automated");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const runAutomated = async () => {
    setBusy(true);
    setError(null);
    try {
      const { signature_base64 } = await signWithOpenssl(
        sessionId,
        prepared.revision
      );
      onSigned(signature_base64);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const handleUpload = async (file) => {
    if (!file) return;
    const buf = new Uint8Array(await file.arrayBuffer());
    onSigned(bytesToBase64(buf));
  };

  return (
    <div className="space-y-4">
      <h2 className="text-lg font-semibold">Sign externally</h2>

      <div className="flex gap-4 text-sm">
        <label className="flex items-center gap-1.5">
          <input
            type="radio"
            checked={mode === "automated"}
            onChange={() => setMode("automated")}
          />
          Automated (shell out to local OpenSSL)
        </label>
        <label className="flex items-center gap-1.5">
          <input
            type="radio"
            checked={mode === "manual"}
            onChange={() => setMode("manual")}
          />
          Manual (do it yourself)
        </label>
      </div>

      {mode === "automated" ? (
        <div className="space-y-2">
          <p className="text-sm text-gray-600 dark:text-gray-400">
            This runs the exact same <code>openssl dgst -sign</code> command
            shown below, via <code>subprocess</code>, against this session's
            demo private key. It's real signing, not a mock — the server
            never fabricates the signature bytes.
          </p>
          <code className="block text-xs bg-gray-100 dark:bg-gray-900 rounded p-2 overflow-x-auto">
            {prepared.openssl_command}
          </code>
          <button
            disabled={busy}
            onClick={runAutomated}
            className="rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
          >
            {busy ? "Signing…" : "Sign with local OpenSSL"}
          </button>
        </div>
      ) : (
        <div className="space-y-3">
          <ol className="list-decimal list-inside text-sm space-y-2 text-gray-700 dark:text-gray-300">
            <li>
              Download{" "}
              <a
                className="text-indigo-600 underline"
                href={signedAttrsUrl(sessionId, prepared.revision)}
                download
              >
                signed_attrs.der
              </a>{" "}
              and the{" "}
              <a
                className="text-indigo-600 underline"
                href={signerKeyUrl(sessionId, prepared.revision)}
                download
              >
                demo private key
              </a>
              .
            </li>
            <li>
              Run this command in a terminal:
              <code className="block mt-1 text-xs bg-gray-100 dark:bg-gray-900 rounded p-2 overflow-x-auto">
                {prepared.openssl_command}
              </code>
            </li>
            <li>Upload the resulting signature file below.</li>
          </ol>
          <input
            type="file"
            onChange={(e) => handleUpload(e.target.files?.[0])}
            className="text-sm"
          />
        </div>
      )}

      {error && <p className="text-sm text-red-600">{error}</p>}

      <InfoPanel title="Why 'external' signing at all?">
        <p>
          In a real deployment the private key never touches the app server —
          it might live on a smart card, an HSM, or a remote signing API. The
          server's job is only to prepare the digest, hand off{" "}
          <code>signed_attrs.der</code>, and later embed whatever signature
          comes back. This step simulates that hand-off honestly: even the
          "automated" button is a separate <code>openssl</code> process, not
          in-process code faking a signature.
        </p>
      </InfoPanel>
    </div>
  );
}
