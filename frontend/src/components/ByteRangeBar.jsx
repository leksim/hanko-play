export default function ByteRangeBar({ start, end, total }) {
  if (!total) return null;
  const startPct = (start / total) * 100;
  const gapPct = ((end - start) / total) * 100;
  const endPct = 100 - startPct - gapPct;

  return (
    <div>
      <div className="flex h-6 w-full overflow-hidden rounded border border-gray-300 dark:border-gray-700 text-[10px] leading-6 text-white">
        <div
          className="bg-emerald-600 text-center truncate"
          style={{ width: `${startPct}%` }}
          title={`Signed bytes before /Contents: 0 - ${start}`}
        />
        <div
          className="bg-amber-500 text-center truncate"
          style={{ width: `${gapPct}%` }}
          title={`Placeholder gap (/Contents, not signed): ${start} - ${end}`}
        />
        <div
          className="bg-emerald-600 text-center truncate"
          style={{ width: `${endPct}%` }}
          title={`Signed bytes after /Contents: ${end} - ${total}`}
        />
      </div>
      <div className="flex justify-between text-xs text-gray-500 dark:text-gray-400 mt-1">
        <span className="flex items-center gap-1">
          <span className="inline-block h-2 w-2 rounded-sm bg-emerald-600" />
          ByteRange (signed)
        </span>
        <span className="flex items-center gap-1">
          <span className="inline-block h-2 w-2 rounded-sm bg-amber-500" />
          /Contents placeholder (not signed)
        </span>
      </div>
    </div>
  );
}
