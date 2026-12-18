import { useLayoutEffect, useRef, useState } from "react";
import { Document, Page, pdfjs } from "react-pdf";
import "react-pdf/dist/Page/TextLayer.css";
import type { Citation } from "./source-panel";

pdfjs.GlobalWorkerOptions.workerSrc = new URL(
  "pdfjs-dist/build/pdf.worker.min.mjs",
  import.meta.url,
).toString();

function searchable(text: string) {
  // PDF text runs can split words, insert spaces or hyphenate at line breaks.
  return text
    .normalize("NFKC")
    .toLowerCase()
    .replace(/[^\p{L}\p{N}]/gu, "");
}

async function quotePosition(page: pdfjs.PDFPageProxy, quote: string) {
  const viewport = page.getViewport({ scale: 1 });
  const { items } = await page.getTextContent();
  let text = "";
  const runs = [];
  for (const item of items) {
    if (!("str" in item)) continue;
    const value = searchable(item.str);
    if (!value) continue;
    text += value;
    const [, y] = viewport.convertToViewportPoint(item.transform[4], item.transform[5]);
    runs.push({ end: text.length, y: y - item.height / 2 });
  }
  const needle = searchable(quote);
  const start = text.indexOf(needle);
  if (!needle || start < 0) return null;
  const first = runs.find((run) => run.end > start)!;
  const last = runs.find((run) => run.end >= start + needle.length)!;
  return (first.y + last.y) / (2 * viewport.height);
}

type Target = { count: number; ratio: number; position: number | null };

export default function CitationPdf({
  file,
  title,
  source,
  german,
}: {
  file: string;
  title: string;
  source: Citation;
  german: boolean;
}) {
  const [target, setTarget] = useState<Target>();
  const [failed, setFailed] = useState(false);

  async function locate(pdf: pdfjs.PDFDocumentProxy) {
    try {
      const page = await pdf.getPage(source.page);
      const { width, height } = page.getViewport({ scale: 1 });
      const position = await quotePosition(page, source.quote).catch(() => null);
      setTarget({ count: pdf.numPages, ratio: height / width, position });
    } catch {
      setFailed(true);
    }
  }

  return (
    <div className="pdf-viewer">
      {failed ? (
        <iframe title={title} src={file + "#page=" + source.page + "&toolbar=0&view=FitH"} />
      ) : (
        <Document
          suspense={false}
          file={file}
          onLoadSuccess={locate}
          onLoadError={() => setFailed(true)}
          loading={german ? "PDF wird geladen …" : "Loading PDF …"}
        >
          {target && <Pages target={target} page={source.page} title={title} german={german} />}
        </Document>
      )}
    </div>
  );
}

function Pages({
  target,
  page,
  title,
  german,
}: {
  target: Target;
  page: number;
  title: string;
  german: boolean;
}) {
  const scroll = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ width: 0, height: 0 });
  const [scrollTop, setScrollTop] = useState<number>();
  useLayoutEffect(() => {
    const element = scroll.current!;
    const observer = new ResizeObserver(() => {
      setSize({ width: element.clientWidth, height: element.clientHeight });
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  const width = Math.max(0, size.width - 24);
  const height = Math.round(width * target.ratio);
  const stride = height + 8;
  const total = stride * target.count;
  const center = (page - 1) * stride + (target.position ?? 0.5) * height;
  const destination = !width ? 0 : Math.max(0, Math.min(total - size.height, center - size.height / 2));

  useLayoutEffect(() => {
    scroll.current!.scrollTop = destination;
  }, [destination]);

  // Keep the scrollbar stable for long regulations, rendering one extra page on either side.
  const top = scrollTop ?? destination;
  const first = Math.max(0, Math.floor(top / stride) - 1);
  const end = Math.min(target.count, Math.ceil((top + size.height) / stride) + 1);
  const sheets = [];
  for (let i = first; width && i < end; i++) {
    sheets.push(
      <div key={i} className="pdf-sheet" style={{ top: i * stride, width, height }}>
        <Sheet number={i + 1} width={width} height={height} />
      </div>,
    );
  }

  return (
    <>
      <div
        ref={scroll}
        className="pdf-scroll"
        role="region"
        aria-label={title}
        tabIndex={0}
        onScroll={(event) => setScrollTop(event.currentTarget.scrollTop)}
      >
        <div style={{ height: total, position: "relative" }}>{sheets}</div>
      </div>
      {Math.abs(top - destination) > 8 && (
        <button
          type="button"
          className="pdf link pdf-return"
          onClick={() => {
            scroll.current!.scrollTop = destination;
            scroll.current!.focus({ preventScroll: true });
          }}
        >
          {target.position === null
            ? german
              ? "Zur zitierten Seite"
              : "Back to cited page"
            : german
              ? "Zurück zum Zitat"
              : "Back to quote"}
        </button>
      )}
    </>
  );
}

function Sheet({ number, width, height }: { number: number; width: number; height: number }) {
  const [ratio, setRatio] = useState(0);
  // Suspending the viewer when a page loads would rerun its centering effect.
  return (
    <Page
      suspense={false}
      pageNumber={number}
      width={ratio ? Math.min(width, height / ratio) : width}
      loading={null}
      renderAnnotationLayer={false}
      onLoadSuccess={(page) => {
        const viewport = page.getViewport({ scale: 1 });
        setRatio(viewport.height / viewport.width);
      }}
    />
  );
}
