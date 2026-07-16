const STEPS = [
  "Upload",
  "Place field",
  "Key & cert",
  "Prepare",
  "Sign externally",
  "Embed & validate",
  "Download",
];

export default function Stepper({ current }) {
  return (
    <ol className="flex flex-wrap gap-2 mb-8">
      {STEPS.map((label, i) => {
        const step = i + 1;
        const state =
          step === current ? "current" : step < current ? "done" : "todo";
        return (
          <li key={label} className="flex items-center gap-2">
            <span
              className={
                "flex h-7 w-7 items-center justify-center rounded-full text-sm font-medium " +
                (state === "current"
                  ? "bg-indigo-600 text-white"
                  : state === "done"
                    ? "bg-indigo-100 text-indigo-700 dark:bg-indigo-950 dark:text-indigo-300"
                    : "bg-gray-100 text-gray-400 dark:bg-gray-800 dark:text-gray-500")
              }
            >
              {state === "done" ? "✓" : step}
            </span>
            <span
              className={
                "text-sm hidden sm:inline " +
                (state === "current"
                  ? "font-semibold text-gray-900 dark:text-gray-100"
                  : "text-gray-500 dark:text-gray-400")
              }
            >
              {label}
            </span>
            {step < STEPS.length && (
              <span className="text-gray-300 dark:text-gray-700 mx-1">
                &rarr;
              </span>
            )}
          </li>
        );
      })}
    </ol>
  );
}
