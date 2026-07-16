import { useState } from "react";

export default function HexViewer({ label, hex, sublabel }) {
  const [copied, setCopied] = useState(false);
  const grouped = hex.match(/.{1,2}/g)?.join(" ") ?? "";

  const copy = async () => {
    await navigator.clipboard.writeText(hex);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  return (
    <div className="rounded-lg border border-gray-200 dark:border-gray-800 p-3 bg-gray-50 dark:bg-gray-900/50">
      <div className="flex items-center justify-between mb-1">
        <span className="text-xs font-medium text-gray-700 dark:text-gray-300">
          {label}
        </span>
        <button
          onClick={copy}
          className="text-xs px-2 py-0.5 rounded border border-gray-300 dark:border-gray-700 hover:bg-gray-100 dark:hover:bg-gray-800 transition"
        >
          {copied ? "Copied!" : "Copy"}
        </button>
      </div>
      {sublabel && (
        <p className="text-xs text-gray-500 dark:text-gray-400 mb-1">
          {sublabel}
        </p>
      )}
      <div className="font-mono text-xs break-all max-h-32 overflow-y-auto text-gray-800 dark:text-gray-200">
        {grouped}
      </div>
    </div>
  );
}
