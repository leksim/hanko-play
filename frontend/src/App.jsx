import { useEffect, useRef, useState } from "react";
import { createSession, prepare, finish } from "./api";
import Stepper from "./components/Stepper";
import UploadStep from "./steps/UploadStep";
import PlaceFieldStep from "./steps/PlaceFieldStep";
import KeyCertStep from "./steps/KeyCertStep";
import PrepareStep from "./steps/PrepareStep";
import SignExternallyStep from "./steps/SignExternallyStep";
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
    prepare(sessionId, { ...fieldSpec, key_type: keyType })
      .then((result) => setPrepareState({ status: "done", result }))
      .catch((e) => setPrepareState({ status: "error", error: e.message }));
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

          {step === 5 && prepareState.status === "done" && (
            <SignExternallyStep
              sessionId={sessionId}
              prepared={prepareState.result}
              onSigned={handleSigned}
            />
          )}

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
