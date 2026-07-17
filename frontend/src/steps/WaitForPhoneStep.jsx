import { useEffect, useRef, useState } from "react";
import { getTimeline } from "../api";
import InfoPanel from "../components/InfoPanel";

/**
 * The document is prepared and bound to the phone's hardware key. The phone
 * (eCitizen app → About → Sign) fetches the raw, signs, and calls /finish
 * itself. Here we just poll the timeline until that revision shows up, then
 * hand its validation result up.
 */
export default function WaitForPhoneStep({ sessionId, prepared, onPhoneSigned }) {
  const [error, setError] = useState(null);
  const doneRef = useRef(false);

  useEffect(() => {
    let timer;
    const poll = async () => {
      try {
        const { revisions } = await getTimeline(sessionId);
        const entry = revisions.find((r) => r.revision === prepared.revision);
        if (entry && !doneRef.current) {
          doneRef.current = true;
          onPhoneSigned(entry);
          return;
        }
      } catch (e) {
        setError(e.message);
      }
      timer = setTimeout(poll, 2000);
    };
    poll();
    return () => clearTimeout(timer);
  }, [sessionId, prepared.revision, onPhoneSigned]);

  return (
    <div className="space-y-4">
      <h2 className="text-lg font-semibold">Waiting for the phone to sign…</h2>
      <div className="flex items-center gap-3 rounded-md border border-indigo-200 dark:border-indigo-900 bg-indigo-50 dark:bg-indigo-950/40 p-4">
        <span className="inline-block h-4 w-4 animate-spin rounded-full border-2 border-indigo-500 border-t-transparent" />
        <p className="text-sm text-gray-700 dark:text-gray-300">
          On the eCitizen app open <strong>Profile → About</strong> and tap{" "}
          <strong>Sign</strong> (leave the session field blank). Session{" "}
          <code className="font-mono">{sessionId}</code> is ready.
        </p>
      </div>

      {error && <p className="text-sm text-red-600">{error}</p>}

      <InfoPanel title="What's happening now?">
        <p>
          The certificate for this signature is bound to the phone's
          hardware-held ECDSA P-256 public key, so only that phone can produce a
          matching signature. The server exposes <code>signed_attrs.der</code>;
          the phone signs it in its secure element and posts the signature to{" "}
          <code>/finish</code>. This page just watches the timeline for the
          result.
        </p>
      </InfoPanel>
    </div>
  );
}