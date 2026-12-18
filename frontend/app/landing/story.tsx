import { Fragment, type CSSProperties } from "react";
import { sourceFor, type Language } from "../sources";
import { citationsFor, example } from "./example";
import { Highlight, Marks, PagePhoto } from "./documents";
import { FileIcon } from "../icons";
import { AnswerPreview, CitedAnswer } from "./answer-preview";
import { GlassStack } from "./glass-stack";
import "./story.css";

type StoryProps = { language: Language };

function Transcript({ language }: StoryProps) {
  return (
    <div className="rl-transcript">
      <h2>{example.question[language]}</h2>
      <p>{example.citations.map((ref, i) => ref.statement[language] + " [" + (i + 1) + "]").join(" ")}</p>
      <ol>
        {citationsFor(language).map((ref) => (
          <li key={ref.doc}>
            <cite>
              {sourceFor(ref.doc).name} · {ref.label[language]} · {language === "de" ? "S." : "p."}{" "}
              {ref.page_start}
            </cite>
            <blockquote lang={ref.lang}>
              <Highlight text={ref.quote} phrase={ref.highlight} />
            </blockquote>
          </li>
        ))}
      </ol>
    </div>
  );
}

function Magnifier({ className }: { className?: string }) {
  return (
    <svg
      className={className}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
    >
      <circle cx="10.5" cy="10.5" r="7.5" />
      <path d="m16 16 6 6" />
    </svg>
  );
}

function Question({ language }: StoryProps) {
  return (
    <section className="rl-scene" id="rl-question">
      <div className="rl-plate">
        <div className="rl-blueprint" />
        <div className="rl-input-wrap">
          <div className="rl-query">
            <div className="rl-phrase">
              <Magnifier className="rl-magnify" />
              <h2>
                {example.question[language].split(" ").map((word, i) => (
                  <Fragment key={i}>
                    {i > 0 && " "}
                    <span>{word}</span>
                  </Fragment>
                ))}
              </h2>
            </div>
            <span className="rl-send">
              <svg
                width="26"
                height="26"
                viewBox="0 0 24 24"
                stroke="currentColor"
                fill="none"
                strokeWidth="2.1"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <path d="M12 20V4M5 11l7-7 7 7" />
              </svg>
            </span>
          </div>
        </div>
      </div>
      <div className="rl-scroll-cue">
        <span>{language === "de" ? "Weiter scrollen" : "Scroll to continue"}</span>
        <svg width="16" height="24" fill="none" stroke="currentColor" strokeWidth="1.45" viewBox="0 0 16 24">
          <path d="M8 1v20m-6-6 6 6 6-6" />
        </svg>
      </div>
    </section>
  );
}

function Synthesis({ language }: StoryProps) {
  return (
    <div className="rl-engine">
      <div className="rl-process">
        <div className="rl-vellum" />
        <svg className="rl-wires" fill="none">
          {/* Each source has one path in and out. The question has its own path in. */}
          {Array.from({ length: example.citations.length * 2 + 1 }, (_, i) => (
            <Fragment key={i}>
              <path opacity=".49" strokeWidth="1.25" />
              <path
                className="rl-current"
                strokeWidth="2.65"
                strokeLinecap="round"
                strokeDasharray=".29 1"
                pathLength="1"
              />
            </Fragment>
          ))}
        </svg>
        <div className="rl-feeds">
          {citationsFor(language).map((ref) => {
            const source = sourceFor(ref.doc);
            return (
              <div key={ref.doc} className="rl-feed" style={{ "--tone": source.color } as CSSProperties}>
                <div>
                  <FileIcon doc={ref.doc} />
                  {source.name}
                  <small>{ref.label[language]}</small>
                </div>
                <p>{ref.topic[language]}</p>
              </div>
            );
          })}
        </div>
        <div className="rl-prompt">
          <Magnifier />
          <span>{example.question[language]}</span>
        </div>
        <div className="rl-press">
          <GlassStack />
        </div>
      </div>
      <div className="rl-output">
        <p className="rl-printed">
          <CitedAnswer language={language} />
        </p>
      </div>
    </div>
  );
}

export function Story({ language, onReturn }: StoryProps & { onReturn: () => void }) {
  const de = language === "de";
  const first = example.citations[0];
  return (
    <>
      <section id="rl-journey" tabIndex={-1} aria-label={de ? "Beispielsuche" : "Example search"}>
        <div className="rl-stage">
          <a className="rl-top" inert href="#landing" onClick={onReturn}>
            <svg
              width="20"
              height="20"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.6"
              viewBox="0 0 20 20"
              aria-hidden="true"
            >
              <path d="M10 17V3M4 9l6-6 6 6" />
            </svg>
            <span>{de ? "Nach oben" : "Back to top"}</span>
          </a>
          <Transcript language={language} />
          <div className="rl-scenes" aria-hidden="true">
            <Question language={language} />
            <section className="rl-scene" id="rl-search">
              <div className="rl-caption">
                <h2>{de ? "Die Bedeutung zählt." : "Searching by meaning."}</h2>
                <p>
                  {de
                    ? "RegLens findet passende Quellen auf Deutsch und Englisch."
                    : "RegLens finds relevant sources in English and German."}
                </p>
              </div>
              <div className="rl-plate">
                <canvas id="rl-field" />
              </div>
            </section>
            <section className="rl-scene" id="rl-compose">
              <div className="rl-caption">
                <h2>
                  {de ? "Das Sprachmodell nutzt beide Quellen." : "The language model combines both sources."}
                </h2>
                <p>
                  {de
                    ? "Jeder Teil der Antwort hat einen eigenen Beleg."
                    : "Each part of the answer comes with its own citation."}
                </p>
              </div>
              <div className="rl-plate">
                <Synthesis language={language} />
              </div>
            </section>
            <section className="rl-scene" id="rl-answer">
              <div className="rl-caption">
                <h2>{de ? "Die Antwort nachprüfen." : "Trace the answer."}</h2>
                <p>
                  {de
                    ? "Jeder Beleg zeigt Dokument, Fassung und Seite der Quelle."
                    : "Each citation points to the document, edition and page behind the answer."}
                </p>
              </div>
              <div className="rl-plate">
                <AnswerPreview language={language} />
              </div>
            </section>
          </div>
        </div>
      </section>
      <div className="rl-bridge" hidden aria-hidden="true">
        <PagePhoto doc={first.doc} />
        <Marks lines={first.excerptLines} />
      </div>
    </>
  );
}
