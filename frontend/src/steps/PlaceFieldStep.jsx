import { useState } from "react";
import PdfFieldPicker from "../components/PdfFieldPicker";
import InfoPanel from "../components/InfoPanel";
import { pdfUrl } from "../api";

export default function PlaceFieldStep({
  sessionId,
  emptyFields,
  defaultFieldName,
  onFieldChosen,
}) {
  const [mode, setMode] = useState(emptyFields.length ? "existing" : "new");
  const [existingName, setExistingName] = useState(emptyFields[0] ?? "");
  const [fieldName, setFieldName] = useState(defaultFieldName);
  const [placedBox, setPlacedBox] = useState(null);

  const canContinue =
    mode === "existing" ? !!existingName : !!placedBox && !!fieldName;

  const handleContinue = () => {
    if (mode === "existing") {
      onFieldChosen({ field_name: existingName, use_existing: true });
    } else {
      onFieldChosen({
        field_name: fieldName,
        use_existing: false,
        page: placedBox.page,
        box: placedBox.box,
      });
    }
  };

  return (
    <div className="space-y-4">
      <h2 className="text-lg font-semibold">Place the signature field</h2>

      {emptyFields.length > 0 && (
        <div className="flex gap-4 text-sm">
          <label className="flex items-center gap-1.5">
            <input
              type="radio"
              checked={mode === "existing"}
              onChange={() => setMode("existing")}
            />
            Use an existing empty field
          </label>
          <label className="flex items-center gap-1.5">
            <input
              type="radio"
              checked={mode === "new"}
              onChange={() => setMode("new")}
            />
            Place a new field
          </label>
        </div>
      )}

      {mode === "existing" ? (
        <select
          value={existingName}
          onChange={(e) => setExistingName(e.target.value)}
          className="rounded border border-gray-300 dark:border-gray-700 bg-transparent px-3 py-1.5 text-sm"
        >
          {emptyFields.map((name) => (
            <option key={name} value={name}>
              {name}
            </option>
          ))}
        </select>
      ) : (
        <>
          <label className="block text-sm">
            Field name{" "}
            <input
              value={fieldName}
              onChange={(e) => setFieldName(e.target.value)}
              className="ml-2 rounded border border-gray-300 dark:border-gray-700 bg-transparent px-2 py-1 text-sm"
            />
          </label>
          <PdfFieldPicker
            url={pdfUrl(sessionId)}
            onBoxSelected={setPlacedBox}
          />
          {placedBox && (
            <p className="text-xs text-gray-500">
              Box (PDF points, bottom-left origin): [
              {placedBox.box.join(", ")}]
            </p>
          )}
        </>
      )}

      <button
        disabled={!canContinue}
        onClick={handleContinue}
        className="rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-40"
      >
        Continue
      </button>

      <InfoPanel title="Canvas vs. PDF coordinates">
        <p>
          pdf.js draws on a canvas where y=0 is the top of the page. PDF user
          space (what pyHanko's <code>SigFieldSpec.box</code> expects) has
          y=0 at the <em>bottom</em>. The box you drag is converted by
          flipping the y-axis using the page height before it's sent to the
          server.
        </p>
      </InfoPanel>
    </div>
  );
}
