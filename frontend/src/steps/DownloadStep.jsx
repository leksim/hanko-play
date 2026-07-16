import { useEffect, useState } from "react";
import { getTimeline, downloadUrl } from "../api";

export default function DownloadStep({ sessionId, onAddAnother }) {
  const [timeline, setTimeline] = useState([]);

  useEffect(() => {
    getTimeline(sessionId).then((t) => setTimeline(t.revisions));
  }, [sessionId]);

  return (
    <div className="space-y-4">
      <h2 className="text-lg font-semibold">Done</h2>

      <a
        href={downloadUrl(sessionId)}
        download="signed.pdf"
        className="inline-block rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white"
      >
        Download signed PDF
      </a>
      <button
        onClick={onAddAnother}
        className="ml-3 rounded-md border border-gray-300 dark:border-gray-700 px-4 py-2 text-sm font-medium"
      >
        Add another signature
      </button>

      <div>
        <h3 className="text-sm font-semibold mb-2">Signature timeline</h3>
        <ol className="space-y-2">
          {timeline.map((rev) => (
            <li
              key={rev.revision}
              className="flex items-center gap-3 text-sm rounded border border-gray-200 dark:border-gray-800 p-2"
            >
              <span className="font-mono text-xs text-gray-400">
                #{rev.revision}
              </span>
              <span className="font-medium">{rev.field_name}</span>
              <span className="text-xs text-gray-500">{rev.key_type}</span>
              <span
                className={
                  "ml-auto rounded-full px-2 py-0.5 text-xs " +
                  (rev.bottom_line
                    ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300"
                    : "bg-red-100 text-red-800 dark:bg-red-950 dark:text-red-300")
                }
              >
                {rev.bottom_line ? "valid" : "invalid"}
              </span>
            </li>
          ))}
        </ol>
      </div>
    </div>
  );
}
