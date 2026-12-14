"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState, type FormEvent } from "react";
import { FileIcon, topics } from "../sources";
import { SourcePanel, type Citation } from "./source-panel";
import "./search.css";

type Reply = { answer: string; citations: Citation[] };
type Turn = { question: string; reply: Reply };
type Selection = { reply: Reply; index: number };

export default function Tool() {
  return (
    <Suspense>
      <Search />
    </Suspense>
  );
}

function Search() {
  const params = useSearchParams();
  const german = params.get("lang") === "de";
  const topic = topics.find((item) => item.key === params.get("example"));
  return (
    <Workspace
      key={params.toString()}
      german={german}
      initial={topic?.question[german ? "de" : "en"] ?? ""}
    />
  );
}

function Workspace({ german, initial }: { german: boolean; initial: string }) {
  const t = (en: string, de: string) => (german ? de : en);
  const [draft, setDraft] = useState(initial);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [pending, setPending] = useState("");
  const [error, setError] = useState("");
  const [selection, setSelection] = useState<Selection | null>(null);
  const [compact, setCompact] = useState(false);
  const input = useRef<HTMLTextAreaElement>(null);
  const thread = useRef<HTMLDivElement>(null);
  const request = useRef<AbortController | null>(null);
  const empty = turns.length === 0 && !pending;

  useEffect(() => {
    const field = input.current!;
    const fit = () => {
      field.style.height = "auto";
      field.style.height = field.scrollHeight + "px";
    };
    fit();
    window.addEventListener("resize", fit);
    return () => window.removeEventListener("resize", fit);
  }, [draft, empty, compact, selection]);

  useEffect(() => {
    if (pending) thread.current?.lastElementChild?.scrollIntoView({ block: "start" });
  }, [pending]);

  useEffect(() => () => request.current?.abort(), []);

  function reset() {
    request.current?.abort();
    request.current = null;
    setTurns([]);
    setPending("");
    setSelection(null);
    setError("");
    setDraft("");
    input.current?.focus();
  }

  async function ask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const question = draft.trim();
    if (!question || request.current) return;
    const controller = new AbortController();
    request.current = controller;
    setError("");
    setPending(question);
    setDraft("");
    try {
      const response = await fetch("/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question }),
        signal: controller.signal,
      });
      if (!response.ok) throw new Error();
      const reply: Reply = await response.json();
      if (typeof reply.answer !== "string" || !Array.isArray(reply.citations)) throw new Error();
      setTurns((previous) => [...previous, { question, reply }]);
    } catch {
      if (!controller.signal.aborted) {
        setDraft(question);
        setError(
          t(
            "Couldn’t load the answer. Please try again.",
            "Die Antwort konnte nicht geladen werden. Bitte erneut versuchen.",
          ),
        );
      }
    } finally {
      if (!controller.signal.aborted) {
        request.current = null;
        setPending("");
      }
    }
  }

  const newLabel = t("New chat", "Neuer Chat");
  const home = t("Overview", "Übersicht");
  const sidebar = compact
    ? t("Expand sidebar", "Seitenleiste öffnen")
    : t("Collapse sidebar", "Seitenleiste einklappen");
  const placeholder = empty
    ? t("Ask a question or enter a reference", "Frage oder Fundstelle eingeben")
    : t("Ask another question", "Weitere Frage stellen");

  return (
    <div
      id="study"
      lang={german ? "de" : "en"}
      data-space={empty ? "search" : "chat"}
      className={compact ? "compact" : ""}
      data-evidence={selection ? "open" : undefined}
      onKeyDown={(event) => {
        if (event.key === "Escape") setSelection(null);
      }}
    >
      <div className="workspace">
        <div id="desk-slot">
          <aside id="sidebar" aria-label="Navigation">
            <div className="side-top">
              <Link href="/" className="product-name">
                <svg viewBox="0 0 34 34" width="31" height="31" fill="none" aria-hidden="true">
                  <rect width="34" height="34" rx="9" fill="#103f33" />
                  <circle cx="15" cy="14.8" r="8" stroke="#adf157" strokeWidth="2.45" />
                  <path d="m21 20.8 6.1 6" stroke="#adf157" strokeWidth="2.7" strokeLinecap="round" />
                  <path d="M12 12.5h6M12 16.7h4" stroke="#f3fff0" strokeWidth="1.75" strokeLinecap="round" />
                </svg>
                RegLens
              </Link>
              <button
                className="rail-icon"
                title={sidebar}
                aria-label={sidebar}
                onClick={() => setCompact(!compact)}
              >
                <svg
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.7"
                  width="21"
                  aria-hidden="true"
                >
                  <rect x="3" y="4" width="18" height="16" rx="3" />
                  <path d="M9 4v16" />
                </svg>
              </button>
            </div>
            <div className="side-actions">
              <button className="side-item primary" onClick={reset} title={newLabel} aria-label={newLabel}>
                <svg
                  width="20"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.8"
                  strokeLinecap="round"
                  aria-hidden="true"
                >
                  <path d="M12 5H6a3 3 0 0 0-3 3v10a3 3 0 0 0 3 3h10a3 3 0 0 0 3-3v-6M10 14l1-4 8-8 3 3-8 8z" />
                </svg>
                <span>{newLabel}</span>
              </button>
              <Link href="/" className="side-item" title={home} aria-label={home}>
                ← <span>{home}</span>
              </Link>
            </div>
          </aside>
        </div>
        <main id="research">
          <h1 className="visually-hidden">RegLens</h1>
          <div id="chat-bar">
            <Link href="/" id="open-side" aria-label={home}>
              ← RegLens
            </Link>
            <div className="chat-info">
              <span>{turns[0]?.question ?? pending}</span>
              <button id="mobile-new" className="square" onClick={reset} aria-label={newLabel}>
                ＋
              </button>
            </div>
          </div>
          <div id="thread" hidden={empty} tabIndex={0} role="region" aria-label={t("Answers", "Antworten")}>
            <div id="exchanges" className="column" aria-live="polite" ref={thread}>
              {turns.map(({ question, reply }, index) => (
                <section key={index} className="turn">
                  <div className="user-line">
                    <div className="user-bubble">{question}</div>
                  </div>
                  <div className="reply">
                    <p className="answer words" dir="auto">
                      {reply.answer.split(/(\[\d+\])/).map((part, i) => {
                        if (i % 2 === 0) return part;
                        const number = Number(part.slice(1, -1));
                        const citation = reply.citations[number - 1];
                        if (!citation) return part;
                        return (
                          <button
                            key={i}
                            className="cite"
                            aria-label={t("Source ", "Quelle ") + number + ", " + citation.article}
                            aria-expanded={selection?.reply === reply && selection.index === number - 1}
                            onClick={() => setSelection({ reply, index: number - 1 })}
                          >
                            {number}
                          </button>
                        );
                      })}
                    </p>
                    {reply.citations.length > 0 && (
                      <div className="reply-actions">
                        <button
                          className="reference-link"
                          aria-expanded={selection?.reply === reply}
                          onClick={() =>
                            setSelection(selection?.reply === reply ? null : { reply, index: 0 })
                          }
                        >
                          <FileIcon />
                          {t("Sources", "Quellen")} · {reply.citations.length}
                        </button>
                      </div>
                    )}
                  </div>
                </section>
              ))}
              {pending && (
                <section className="turn">
                  <div className="user-line">
                    <div className="user-bubble">{pending}</div>
                  </div>
                  <div className="reply waiting" role="status">
                    <span className="motion-dots" aria-hidden="true">
                      <i />
                      <i />
                      <i />
                    </span>
                    <span className="loading-label">
                      {t("Searching the documents …", "Dokumente werden durchsucht …")}
                    </span>
                  </div>
                </section>
              )}
            </div>
          </div>
          <div id="entry">
            <div className="column">
              <form id="composer" onSubmit={ask}>
                <div className="query">
                  <span className="search-icon" aria-hidden="true">
                    <svg
                      width="25"
                      viewBox="0 0 24 24"
                      fill="none"
                      stroke="currentColor"
                      strokeWidth="1.75"
                      strokeLinecap="round"
                    >
                      <circle cx="10.5" cy="10.5" r="7.5" />
                      <path d="m16 16 5 5" />
                    </svg>
                  </span>
                  <textarea
                    id="question"
                    ref={input}
                    rows={1}
                    value={draft}
                    readOnly={!!pending}
                    aria-label={placeholder}
                    placeholder={placeholder}
                    enterKeyHint="send"
                    onChange={(event) => setDraft(event.target.value)}
                    onKeyDown={(event) => {
                      if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                        event.preventDefault();
                        event.currentTarget.form?.requestSubmit();
                      }
                    }}
                  />
                  <button
                    type="submit"
                    id="send"
                    disabled={!!pending || !draft.trim()}
                    aria-label={t("Send", "Senden")}
                  >
                    <svg
                      viewBox="0 0 24 24"
                      fill="none"
                      stroke="currentColor"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      aria-hidden="true"
                    >
                      <path d="M12 20V4m-7 7 7-7 7 7" />
                    </svg>
                  </button>
                  <i className="glint" aria-hidden="true" />
                </div>
              </form>
              {error && <p role="alert">{error}</p>}
              {!empty && (
                <p id="reminder">
                  {t(
                    "Each question is answered independently. Check the original sources.",
                    "Jede Frage wird einzeln beantwortet. Prüfen Sie die Originalquellen.",
                  )}
                </p>
              )}
            </div>
          </div>
        </main>
        {selection && (
          <SourcePanel
            citations={selection.reply.citations}
            selected={selection.index}
            german={german}
            select={(index) => setSelection({ reply: selection.reply, index })}
            close={() => setSelection(null)}
          />
        )}
      </div>
    </div>
  );
}
