import { useState } from "react";
import { uploadPdf } from "../api";
import InfoPanel from "../components/InfoPanel";

export default function UploadStep({ sessionId, onUploaded }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const handleFile = async (file) => {
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      const { empty_fields } = await uploadPdf(sessionId, file);
      onUploaded({ emptyFields: empty_fields, filename: file.name });
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4">
      <h2 className="text-lg font-semibold">Upload a PDF to sign</h2>
      <label className="flex flex-col items-center justify-center gap-2 rounded-lg border-2 border-dashed border-gray-300 dark:border-gray-700 p-10 cursor-pointer hover:border-indigo-400 transition">
        <span className="text-sm text-gray-600 dark:text-gray-400">
          {busy ? "Uploading…" : "Click to choose a PDF file"}
        </span>
        <input
          type="file"
          accept="application/pdf"
          className="hidden"
          disabled={busy}
          onChange={(e) => handleFile(e.target.files?.[0])}
        />
      </label>
      {error && <p className="text-sm text-red-600">{error}</p>}
      <InfoPanel title="Why does signing need an upload step at all?">
        <p>
          pyHanko signs PDFs by adding an <em>incremental update</em>: the
          original bytes are never touched, and a new revision is appended
          that adds a signature field and its value. This is why interrupted
          signing works — the "prepare" step can write out everything except
          the actual signature bytes, then pause.
        </p>
      </InfoPanel>
    </div>
  );
}
