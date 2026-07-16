import { useState } from "react";

export default function InfoPanel({ title, children, defaultOpen = false }) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <div className="rounded-lg border border-indigo-200 dark:border-indigo-900 bg-indigo-50/50 dark:bg-indigo-950/30 my-4">
      <button
        onClick={() => setOpen((o) => !o)}
        className="w-full flex items-center justify-between px-4 py-2 text-left"
      >
        <span className="text-sm font-medium text-indigo-800 dark:text-indigo-300">
          What just happened? — {title}
        </span>
        <span className="text-indigo-500 text-sm">{open ? "▲" : "▼"}</span>
      </button>
      {open && (
        <div className="px-4 pb-3 text-sm text-indigo-900/80 dark:text-indigo-200/80 leading-relaxed space-y-2">
          {children}
        </div>
      )}
    </div>
  );
}
