import dynamic from "next/dynamic";
import { useEffect, useEffectEvent, useRef, useState } from "react";
import { FileIcon } from "../icons";

const CitationPdf = dynamic(() => import("./citation-pdf"), { ssr: false });

export type Citation = {
  document_id: string;
  version: string;
  article: string;
  page: number;
  page_start: number;
  page_end: number;
  quote: string;
};

type Metadata = {
  id: string;
  title: string;
  version_date: string;
  attribution: string;
  binding_note: string;
};

export function SourcePanel({
  citations,
  selected,
  select,
  close,
  german,
  accessToken,
  expireSession,
}: {
  citations: Citation[];
  selected: number;
  select: (index: number) => void;
  close: () => void;
  german: boolean;
  accessToken: string;
  expireSession: () => void;
}) {
  const title = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    const trigger = document.activeElement;
    title.current?.focus();
    return () => {
      if (trigger instanceof HTMLElement) trigger.focus();
    };
  }, []);

  const source = citations[selected];
  return (
    <aside id="evidence-panel" aria-labelledby="evidence-title">
      <div className="evidence-bar">
        <h2 tabIndex={-1} ref={title} id="evidence-title">
          {german ? "Quellen" : "Sources"}
        </h2>
        <div id="evidence-switch">
          {citations.map((citation, i) => (
            <button
              key={i}
              className="pick-source"
              aria-pressed={selected === i}
              title={citation.article}
              onClick={() => select(i)}
            >
              {i + 1}
            </button>
          ))}
        </div>
        <button className="evidence-icon" aria-label={german ? "Schließen" : "Close"} onClick={close}>
          ×
        </button>
      </div>
      <Passage
        key={source.document_id + ":" + source.version}
        source={source}
        german={german}
        accessToken={accessToken}
        expireSession={expireSession}
      />
    </aside>
  );
}

function Passage({
  source,
  german,
  accessToken,
  expireSession,
}: {
  source: Citation;
  german: boolean;
  accessToken: string;
  expireSession: () => void;
}) {
  const [metadata, setMetadata] = useState<Metadata | null | undefined>(undefined);
  // Links and iframes cannot send the access token, so the PDF is fetched once and used as a blob URL.
  const [file, setFile] = useState<string | null | undefined>(undefined);
  // The passage can span several pages. The preview reports the one with the quote.
  const [located, setLocated] = useState<{ source: Citation; page: number }>();
  const path = "/documents/" + encodeURIComponent(source.document_id);
  const pdf = file + "#page=" + (located?.source === source ? located.page : source.page);

  const onExpired = useEffectEvent(expireSession);

  useEffect(() => {
    const controller = new AbortController();
    let blobUrl: string | undefined;
    async function request(url: string) {
      const response = await fetch(url, {
        headers: { Authorization: `Bearer ${accessToken}` },
        signal: controller.signal,
      });
      if (response.status === 401 && !controller.signal.aborted) onExpired();
      if (!response.ok) throw new Error();
      return response;
    }
    async function load() {
      try {
        const response = await request(path);
        const data: Metadata = await response.json();
        if (data.id !== source.document_id || data.version_date !== source.version) throw new Error();
        setMetadata(data);
      } catch {
        if (!controller.signal.aborted) setMetadata(null);
        return;
      }
      try {
        const pdf = await (await request(path + "/file")).blob();
        if (controller.signal.aborted) return;
        blobUrl = URL.createObjectURL(pdf);
        setFile(blobUrl);
      } catch {
        if (!controller.signal.aborted) setFile(null);
      }
    }
    load();
    return () => {
      controller.abort();
      if (blobUrl) URL.revokeObjectURL(blobUrl);
    };
  }, [path, source.document_id, source.version, accessToken]);

  return (
    <div className="evidence-body">
      <div id="evidence-intro">
        <div className="evidence-id">
          <FileIcon />
          <div>
            <h3>{source.article}</h3>
            <p>
              {source.document_id} · Version {source.version}
            </p>
            <p>
              {german ? "PDF-Seite" : "PDF page"} {source.page_start}
              {source.page_end !== source.page_start && "–" + source.page_end}
            </p>
          </div>
        </div>
        <div className="snippet">
          <div key={source.quote} id="wording">
            <blockquote dir="auto">
              <mark>{source.quote}</mark>
            </blockquote>
          </div>
        </div>
      </div>
      <div id="evidence-footer">
        {metadata === undefined && (
          <p role="status">{german ? "Quelle wird geladen …" : "Loading source …"}</p>
        )}
        {metadata === null && (
          <p role="alert">
            {german
              ? "Die zitierte Fassung und ihre Quellenhinweise sind nicht verfügbar."
              : "This edition and its source notice are unavailable."}
          </p>
        )}
        {metadata && (
          <>
            <div className="evidence-notice notice">
              <p>
                <strong>{metadata.title}</strong>
              </p>
              <p>{metadata.attribution}</p>
              <p>{metadata.binding_note}</p>
            </div>
            {file && (
              <a className="pdf link" href={pdf} target="_blank" rel="noopener noreferrer">
                {german ? "PDF öffnen" : "Open PDF"} ↗
              </a>
            )}
            {file === undefined && <p role="status">{german ? "PDF wird geladen …" : "Loading PDF …"}</p>}
            {file === null && (
              <p role="alert">{german ? "Das PDF ist nicht verfügbar." : "The PDF is unavailable."}</p>
            )}
          </>
        )}
      </div>
      {metadata && file && (
        <CitationPdf
          key={source.page_start + "-" + source.page_end + ":" + source.quote}
          file={file}
          title={metadata.title}
          source={source}
          german={german}
          onLocate={(page) => setLocated({ source, page })}
        />
      )}
    </div>
  );
}
