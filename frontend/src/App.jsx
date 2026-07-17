import { useEffect, useRef, useState } from "react";
import { createSession, prepare, finish, getLatestDeviceKey } from "./api";
import Stepper from "./components/Stepper";
import UploadStep from "./steps/UploadStep";
import PlaceFieldStep from "./steps/PlaceFieldStep";
import KeyCertStep from "./steps/KeyCertStep";
import PrepareStep from "./steps/PrepareStep";
import SignExternallyStep from "./steps/SignExternallyStep";
import WaitForPhoneStep from "./steps/WaitForPhoneStep";
import EmbedValidateStep from "./steps/EmbedValidateStep";
import DownloadStep from "./steps/DownloadStep";

const IDLE = { status: "idle" };

export default function App() {
  const [sessionId, setSessionId] = useState(null);
  const [step, setStep] = useState(1);
  const [emptyFields, setEmptyFields] = useState([]);
  const [fieldSpec, setFieldSpec] = useState(null);
  const [error, setError] = useState(null);
  const [prepareState, setPrepareState] = useState(IDLE);
  const [finishState, setFinishState] = useState(IDLE);
  const [signatureCount, setSignatureCount] = useState(0);
  const [phoneMode, setPhoneMode] = useState(false);

  // Guards React 19 StrictMode's dev-only double-invoke of mount effects.
  // No cancellation flag here on purpose: the ref alone is enough since
  // this component's single, stable instance should just let the one real
  // request resolve normally, whichever of the two (fake vs. real) mount
  // passes happens to still be "current" when it does.
  const sessionRequestedRef = useRef(false);
  useEffect(() => {
    if (sessionRequestedRef.current) return;
    sessionRequestedRef.current = true;
    createSession()
      .then((r) => setSessionId(r.session_id))
      .catch((e) => setError(e.message));
  }, []);

  const handleKeyTypeChosen = (keyType) => {
    setStep(4);
    setPrepareState({ status: "loading" });

    if (keyType === "phone") {
      setPhoneMode(true);
      // Bind the cert to the device key the phone already registered.
      getLatestDeviceKey()
        .then((key) =>
          prepare(sessionId, {
            ...fieldSpec,
            key_type: "ecdsa_p256",
            device_key_id: key.device_key_id,
          })
        )
        .then((result) => setPrepareState({ status: "done", result }))
        .catch((e) =>
          setPrepareState({
            status: "error",
            error:
              e.message +
              " — has the phone tapped 'Register signing key' yet?",
          })
        );
      return;
    }

    setPhoneMode(false);
    prepare(sessionId, { ...fieldSpec, key_type: keyType })
      .then((result) => setPrepareState({ status: "done", result }))
      .catch((e) => setPrepareState({ status: "error", error: e.message }));
  };

  // Phone signed + called /finish itself; adopt the timeline entry as result.
  const handlePhoneSigned = (timelineEntry) => {
    setFinishState({ status: "done", result: timelineEntry });
    setSignatureCount((c) => c + 1);
    setStep(6);
  };

  const handleSigned = (signatureBase64) => {
    setStep(6);
    setFinishState({ status: "loading" });
    finish(sessionId, signatureBase64)
      .then((result) => {
        setFinishState({ status: "done", result });
        setSignatureCount((c) => c + 1);
      })
      .catch((e) => setFinishState({ status: "error", error: e.message }));
  };

  const resetForAnotherSignature = () => {
    setEmptyFields([]);
    setFieldSpec(null);
    setPrepareState(IDLE);
    setFinishState(IDLE);
    setPhoneMode(false);
    setStep(2);
  };

  return (
    <div className="mx-auto max-w-3xl px-4 py-8 text-gray-900 dark:text-gray-100">
      <h1 className="text-2xl font-bold mb-1">
        pyHanko Interrupted Signing Playground
      </h1>
      <p className="text-sm text-gray-500 mb-6">
        Every signature in this app is produced by real cryptography — never
        simulated.
      </p>

      {error && <p className="text-sm text-red-600 mb-4">{error}</p>}

      {sessionId && (
        <div className="mb-6 flex items-center gap-2 rounded-md border border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-gray-800/50 px-3 py-2 text-sm">
          <span className="text-gray-500">Session ID</span>
          <code className="font-mono text-gray-900 dark:text-gray-100 break-all">
            {sessionId}
          </code>
          <button
            type="button"
            onClick={() => navigator.clipboard?.writeText(sessionId)}
            className="ml-auto shrink-0 rounded border border-gray-300 dark:border-gray-600 px-2 py-0.5 text-xs hover:bg-gray-100 dark:hover:bg-gray-700"
            title="Copy session ID"
          >
            Copy
          </button>
        </div>
      )}

      {!sessionId ? (
        <p className="text-sm text-gray-500">Starting session…</p>
      ) : (
        <>
          <Stepper current={step} />

          {step === 1 && (
            <UploadStep
              sessionId={sessionId}
              onUploaded={({ emptyFields }) => {
                setEmptyFields(emptyFields);
                setStep(2);
              }}
            />
          )}

          {step === 2 && (
            <PlaceFieldStep
              sessionId={sessionId}
              emptyFields={emptyFields}
              defaultFieldName={`Signature${signatureCount + 1}`}
              onFieldChosen={(spec) => {
                setFieldSpec(spec);
                setStep(3);
              }}
            />
          )}

          {step === 3 && <KeyCertStep onKeyTypeChosen={handleKeyTypeChosen} />}

          {step === 4 && (
            <PrepareStep
              state={prepareState}
              onContinue={() => setStep(5)}
            />
          )}

          {step === 5 &&
            prepareState.status === "done" &&
            (phoneMode ? (
              <WaitForPhoneStep
                sessionId={sessionId}
                prepared={prepareState.result}
                onPhoneSigned={handlePhoneSigned}
              />
            ) : (
              <SignExternallyStep
                sessionId={sessionId}
                prepared={prepareState.result}
                onSigned={handleSigned}
              />
            ))}

          {step === 6 && (
            <EmbedValidateStep
              state={finishState}
              onContinue={() => setStep(7)}
            />
          )}

          {step === 7 && (
            <DownloadStep
              sessionId={sessionId}
              onAddAnother={resetForAnotherSignature}
            />
          )}
        </>
      )}
    </div>
  );
}
