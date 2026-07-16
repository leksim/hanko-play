import { useEffect, useRef, useState } from "react";
import * as pdfjsLib from "pdfjs-dist";
import pdfjsWorker from "pdfjs-dist/build/pdf.worker.mjs?url";

pdfjsLib.GlobalWorkerOptions.workerSrc = pdfjsWorker;

const SCALE = 1.3;

/**
 * Renders page 0 of the PDF at `url` on a canvas and lets the user
 * click-drag a rectangle to place a signature field.
 *
 * pdf.js canvas space has y=0 at the TOP, growing down. PDF user space
 * (what pyHanko's SigFieldSpec.box expects) has y=0 at the BOTTOM of the
 * page, growing up. We flip y using the page height on the way out.
 */
export default function PdfFieldPicker({ url, onBoxSelected }) {
  const canvasRef = useRef(null);
  const [pageSize, setPageSize] = useState(null); // in PDF points
  const [dragStart, setDragStart] = useState(null);
  const [box, setBox] = useState(null); // in canvas pixels, for drawing

  useEffect(() => {
    let cancelled = false;
    async function render() {
      const doc = await pdfjsLib.getDocument({ url }).promise;
      const page = await doc.getPage(1);
      const viewport = page.getViewport({ scale: SCALE });
      const canvas = canvasRef.current;
      if (!canvas || cancelled) return;
      canvas.width = viewport.width;
      canvas.height = viewport.height;
      const ctx = canvas.getContext("2d");
      await page.render({ canvasContext: ctx, viewport }).promise;
      if (cancelled) return;
      const unscaledViewport = page.getViewport({ scale: 1 });
      setPageSize({
        width: unscaledViewport.width,
        height: unscaledViewport.height,
      });
    }
    render();
    return () => {
      cancelled = true;
    };
  }, [url]);

  const canvasPointFromEvent = (e) => {
    const rect = canvasRef.current.getBoundingClientRect();
    return { x: e.clientX - rect.left, y: e.clientY - rect.top };
  };

  const handleMouseDown = (e) => {
    if (!pageSize) return;
    setDragStart(canvasPointFromEvent(e));
    setBox(null);
  };

  const handleMouseMove = (e) => {
    if (!dragStart) return;
    const p = canvasPointFromEvent(e);
    setBox({
      x: Math.min(dragStart.x, p.x),
      y: Math.min(dragStart.y, p.y),
      w: Math.abs(p.x - dragStart.x),
      h: Math.abs(p.y - dragStart.y),
    });
  };

  const handleMouseUp = () => {
    setDragStart(null);
    if (!box || !pageSize || box.w < 5 || box.h < 5) return;
    // Canvas px -> PDF points, then flip y (canvas top-down -> PDF bottom-up).
    const llx = box.x / SCALE;
    const urx = (box.x + box.w) / SCALE;
    const canvasBottomY = box.y + box.h;
    const lly = pageSize.height - canvasBottomY / SCALE;
    const ury = pageSize.height - box.y / SCALE;
    onBoxSelected({
      box: [llx, lly, urx, ury].map((n) => Math.round(n)),
      page: 0,
    });
  };

  return (
    <div className="space-y-2">
      <p className="text-sm text-gray-600 dark:text-gray-400">
        {pageSize
          ? "Click and drag on the page to place the signature field."
          : "Loading page…"}
      </p>
      <div className="relative inline-block border border-gray-300 dark:border-gray-700 shadow-sm">
        <canvas
          ref={canvasRef}
          data-ready={pageSize ? "true" : "false"}
          onMouseDown={handleMouseDown}
          onMouseMove={handleMouseMove}
          onMouseUp={handleMouseUp}
          className={pageSize ? "cursor-crosshair block" : "block opacity-50"}
        />
        {box && (
          <div
            className="absolute border-2 border-indigo-600 bg-indigo-500/20 pointer-events-none"
            style={{ left: box.x, top: box.y, width: box.w, height: box.h }}
          />
        )}
      </div>
    </div>
  );
}
