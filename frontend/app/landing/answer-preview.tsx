import { Fragment } from "react";
import { sourceFor, type Language } from "../sources";
import { Highlight, Marks, PagePhoto } from "./documents";
import { RegLensIcon, FileIcon } from "../icons";
import { example } from "./example";
import "./preview.css";

// The final word and its citation travel together, including at a line break.
export function CitedAnswer({ language }: { language: Language }) {
  return example.citations.map(({ doc, statement }, index) => {
    const words = statement[language].split(" ");
    const last = words.pop();
    const n = index + 1;
    return (
      <Fragment key={doc}>
        {index > 0 && " "}
        {words.map((word, i) => (
          <Fragment key={i}>
            <span className="rv-word">{word}</span>{" "}
          </Fragment>
        ))}
        <span className="rv-claim">
          <span className="rv-word">{last}</span>{" "}
          <span className="rv-word rv-cite" data-n={n}>
            {n}
          </span>
        </span>
      </Fragment>
    );
  });
}

export function AnswerPreview({ language }: { language: Language }) {
  const german = language === "de";
  const ref = example.citations[0];
  const date = new Intl.DateTimeFormat(german ? "de-DE" : "en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  }).format(new Date(ref.version));
  return (
    <div id="rl-reveal">
      <div className="rv-screen">
        <div className="rv-ui">
          <div className="rv-left">
            <div className="rv-logo">
              <RegLensIcon />
              <span>RegLens</span>
            </div>
            <div className="rv-docs">
              <span>{german ? "Dokumente" : "Documents"}</span>
              {example.citations.map(({ doc }) => (
                <div key={doc}>
                  <FileIcon doc={doc} />
                  <span>
                    {doc === "eba" ? (german ? "EBA-Leitlinien" : "EBA guidelines") : sourceFor(doc).name}
                  </span>
                </div>
              ))}
            </div>
            <div className="rv-user">
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.65"
                strokeLinecap="round"
              >
                <circle cx="12" cy="8" r="3.8" />
                <path d="M4.6 20v-1a7.5 4.5 0 0 1 14.8 0v1" />
              </svg>
              <span>Analyst</span>
            </div>
          </div>
          <div className="rv-center">
            <div className="rv-title">
              <span>{ref.topic[language]}</span>
              <span className="rv-example">{german ? "Beispiel" : "Example"}</span>
            </div>
            <div className="rv-question">{example.question[language]}</div>
            <div className="rv-answer-spacer" />
            <div className="rv-composer">
              <span>{german ? "Frage stellen" : "Ask a question"}</span>
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <path d="M12 19V5M5 12l7-7 7 7" />
              </svg>
            </div>
          </div>
          <div className="rv-right">
            <div className="rv-tabs">
              <span>{german ? "Quellen" : "Sources"}</span>
              {example.citations.map(({ doc }, i) => (
                <span className="rv-cite" key={doc}>
                  {i + 1}
                </span>
              ))}
            </div>
            <div className="rv-doc-header">
              <span className="rv-paper-icon">
                <FileIcon doc={ref.doc} />
              </span>
              <div>
                <span className="rv-doc-title">
                  {sourceFor(ref.doc).name} · {ref.label[language]}
                </span>
                <span className="rv-doc-caption">
                  {date} · {ref.lang.toUpperCase()} · {german ? "PDF-Seite" : "PDF page"} {ref.page_start}
                </span>
              </div>
            </div>
            <div className="rv-snippet">
              <blockquote className="rv-excerpt" lang={ref.lang}>
                <span className="rv-full">
                  „<Highlight text={ref.quote} phrase={ref.highlight} />“
                </span>
                <span className="rv-short" hidden>
                  „… <mark>{ref.highlight}</mark> …“
                </span>
              </blockquote>
            </div>
            <div className="rv-page">
              <span className="rv-scan" data-doc={ref.doc}>
                <PagePhoto doc={ref.doc} />
                <span className="rv-coords">
                  <Marks lines={[...ref.excerptLines, ...ref.emphasisLines]} />
                </span>
              </span>
            </div>
          </div>
        </div>
        <p className="rv-answer">
          <CitedAnswer language={language} />
        </p>
      </div>
    </div>
  );
}
