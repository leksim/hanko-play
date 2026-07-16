import HexViewer from "../components/HexViewer";
import ByteRangeBar from "../components/ByteRangeBar";
import InfoPanel from "../components/InfoPanel";

export default function PrepareStep({ state, onContinue }) {
  if (state.status === "loading")
    return <p className="text-sm text-gray-500">Preparing document…</p>;
  if (state.status === "error")
    return <p className="text-sm text-red-600">{state.error}</p>;
  if (state.status !== "done") return null;

  const result = state.result;

  return (
    <div className="space-y-4">
      <h2 className="text-lg font-semibold">Document prepared</h2>
      <p className="text-sm text-gray-600 dark:text-gray-400">
        The document's <code>/ByteRange</code> digest has been computed and a
        placeholder reserved in <code>/Contents</code>. Nothing has been
        signed yet.
      </p>

      <ByteRangeBar
        start={result.reserved_region_start}
        end={result.reserved_region_end}
        total={result.total_size}
      />

      <HexViewer
        label="Document digest (SHA-256 of the /ByteRange)"
        sublabel="Informational — this is NOT what gets cryptographically signed."
        hex={result.document_digest_hex}
      />
      <HexViewer
        label="Signed attributes, DER-encoded (signed_attrs.der)"
        sublabel="This is what your private key actually signs."
        hex={result.signed_attrs_der_hex}
      />
      <div className="text-xs text-gray-500">
        SHA-256 of signed_attrs.der:{" "}
        <span className="font-mono">{result.signed_attrs_sha256_hex}</span>
      </div>

      <button
        onClick={() => onContinue(result)}
        className="rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white"
      >
        Continue to external signing
      </button>

      <InfoPanel title="Document digest vs. signed attributes" defaultOpen>
        <p>
          A CMS/PKCS#7 signature (as used in PDF signing) doesn't sign the
          document digest directly. Instead, it wraps that digest — along
          with other metadata — into a DER-encoded{" "}
          <code>SET OF Attribute</code> structure ("signed attributes"), and{" "}
          <em>that</em> structure is what gets hashed and signed. Signing the
          raw document digest instead of <code>signed_attrs.der</code> is the
          single most common mistake when implementing external/remote PDF
          signing — try it in the next step to see how pyHanko catches it.
        </p>
      </InfoPanel>
    </div>
  );
}
