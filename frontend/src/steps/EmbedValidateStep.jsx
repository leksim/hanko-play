import InfoPanel from "../components/InfoPanel";

function StatusPill({ ok, label }) {
  return (
    <span
      className={
        "inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-medium " +
        (ok
          ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300"
          : "bg-red-100 text-red-800 dark:bg-red-950 dark:text-red-300")
      }
    >
      {ok ? "✓" : "✗"} {label}
    </span>
  );
}

export default function EmbedValidateStep({ state, onContinue }) {
  if (state.status === "loading")
    return <p className="text-sm text-gray-500">Embedding and validating…</p>;
  if (state.status === "error")
    return <p className="text-sm text-red-600">{state.error}</p>;
  if (state.status !== "done") return null;

  const result = state.result;
  const failed = !result.bottom_line;

  return (
    <div className="space-y-4">
      <h2 className="text-lg font-semibold">Embed & validate</h2>

      <div className="flex flex-wrap gap-2">
        <StatusPill ok={result.intact} label="Intact" />
        <StatusPill ok={result.valid} label="Cryptographically valid" />
        <StatusPill ok={result.trusted} label="Trusted (demo root)" />
        <StatusPill ok={result.bottom_line} label="Overall" />
      </div>

      <dl className="text-sm grid grid-cols-[auto_1fr] gap-x-3 gap-y-1">
        <dt className="text-gray-500">Signer</dt>
        <dd>{result.signer_cn}</dd>
        <dt className="text-gray-500">Coverage</dt>
        <dd>{result.coverage}</dd>
      </dl>

      {failed && (
        <div className="rounded-lg border border-amber-300 bg-amber-50 dark:bg-amber-950/30 dark:border-amber-800 p-3 text-sm text-amber-900 dark:text-amber-200">
          <p className="font-medium mb-1">This signature didn't validate.</p>
          <p>
            The most common cause in this playground: the uploaded signature
            was computed over the raw document digest instead of{" "}
            <code>signed_attrs.der</code>. pyHanko correctly rejects this as
            cryptographically unsound rather than silently accepting it —
            that's the point of this exercise. Go back and re-sign{" "}
            <code>signed_attrs.der</code> instead.
          </p>
        </div>
      )}

      <button
        onClick={() => onContinue(result)}
        className="rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white"
      >
        Continue
      </button>

      <InfoPanel title="What does 'trusted' mean here?">
        <p>
          The demo root CA generated for this session is passed to pyHanko's{" "}
          <code>ValidationContext</code> as an explicit trust root. In a real
          deployment, this would be your organization's actual trusted CA
          list (or the OS trust store) — never a certificate generated
          on-the-fly like this demo one.
        </p>
      </InfoPanel>
    </div>
  );
}
