import { useState } from "react";
import InfoPanel from "../components/InfoPanel";

const OPTIONS = [
  { value: "rsa2048", label: "RSA-2048", desc: "PKCS#1 v1.5 signature, fixed 256-byte size." },
  { value: "ecdsa_p256", label: "ECDSA P-256", desc: "DER-encoded (r,s) signature, ~70 bytes." },
  {
    value: "phone",
    label: "Phone (hardware key)",
    desc: "ECDSA P-256 held in the phone's Keystore. The phone signs this document.",
  },
];

export default function KeyCertStep({ onKeyTypeChosen }) {
  const [keyType, setKeyType] = useState("rsa2048");

  return (
    <div className="space-y-4">
      <h2 className="text-lg font-semibold">Choose a key algorithm</h2>
      <p className="text-sm text-gray-600 dark:text-gray-400">
        RSA/ECDSA generate a demo key locally for this session. "Phone" instead
        binds the certificate to a device key already registered from the
        eCitizen app — the phone will produce the signature.
      </p>
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        {OPTIONS.map((opt) => (
          <label
            key={opt.value}
            className={
              "rounded-lg border p-4 cursor-pointer transition " +
              (keyType === opt.value
                ? "border-indigo-500 bg-indigo-50 dark:bg-indigo-950/40"
                : "border-gray-200 dark:border-gray-800")
            }
          >
            <input
              type="radio"
              className="sr-only"
              checked={keyType === opt.value}
              onChange={() => setKeyType(opt.value)}
            />
            <div className="font-medium text-sm">{opt.label}</div>
            <div className="text-xs text-gray-500 mt-1">{opt.desc}</div>
          </label>
        ))}
      </div>
      <button
        onClick={() => onKeyTypeChosen(keyType)}
        className="rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white"
      >
        Continue
      </button>
      <InfoPanel title="Why does the key algorithm matter here?">
        <p>
          pyHanko picks a default CMS signature mechanism from your
          certificate's public key type: RSA certs get{" "}
          <code>sha256_rsa</code> (PKCS#1 v1.5), EC certs get{" "}
          <code>sha256_ecdsa</code>. Conveniently, <code>openssl dgst -sign</code>{" "}
          produces exactly these formats natively for both key types, so the
          same external-signing command works unmodified either way.
        </p>
      </InfoPanel>
    </div>
  );
}
