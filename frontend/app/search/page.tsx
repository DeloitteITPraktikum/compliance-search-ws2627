"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState, useSyncExternalStore, type FormEvent } from "react";
import { topics } from "../sources";
import { FileIcon, RegLensIcon } from "../icons";
import { useDocumentLanguage } from "../use-document-language";
import { ChatHistory, type ChatSummary } from "./chat-history";
import { SourcePanel, type Citation } from "./source-panel";
import "./search.css";

type Reply = { answer: string; citations: Citation[] };
type Turn = { question: string; reply: Reply };
type Selection = { reply: Reply; index: number };
type SavedChat = { turns: { question: string; response: Reply }[] };
type LoginResponse = { access_token: string };

const SESSION_TOKEN_KEY = "reglens-access-token";
const SESSION_TOKEN_CHANGE_EVENT = "reglens-session-token-change";

function subscribeToSessionToken(onChange: () => void) {
  window.addEventListener(SESSION_TOKEN_CHANGE_EVENT, onChange);
  return () => window.removeEventListener(SESSION_TOKEN_CHANGE_EVENT, onChange);
}

function getSessionToken() {
  return window.sessionStorage.getItem(SESSION_TOKEN_KEY);
}

function getServerSessionToken() {
  return undefined;
}

function updateSessionToken(token: string | null) {
  if (token) {
    window.sessionStorage.setItem(SESSION_TOKEN_KEY, token);
  } else {
    window.sessionStorage.removeItem(SESSION_TOKEN_KEY);
  }
  window.dispatchEvent(new Event(SESSION_TOKEN_CHANGE_EVENT));
}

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
  useDocumentLanguage(german ? "de" : "en");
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
  const accessToken = useSyncExternalStore(
    subscribeToSessionToken,
    getSessionToken,
    getServerSessionToken,
  );
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [loginPending, setLoginPending] = useState(false);
  const [loginError, setLoginError] = useState("");
  const [draft, setDraft] = useState(initial);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [pending, setPending] = useState("");
  const [error, setError] = useState("");
  const [selection, setSelection] = useState<Selection | null>(null);
  const [compact, setCompact] = useState(false);
  // Set by the first question of a chat, so the backend can save all its questions together.
  const [chatId, setChatId] = useState<string | null>(null);
  const [chats, setChats] = useState<ChatSummary[] | null>();
  const [chatsRequest, setChatsRequest] = useState(0);
  const [opening, setOpening] = useState<string | null>(null);
  const [historyOpen, setHistoryOpen] = useState(false); // small screens only
  const input = useRef<HTMLTextAreaElement>(null);
  const thread = useRef<HTMLDivElement>(null);
  const request = useRef<AbortController | null>(null);
  const empty = turns.length === 0 && !pending;

  useEffect(() => {
    const field = input.current;
    if (!field) return;
    const fit = () => {
      field.style.height = "auto";
      field.style.height = field.scrollHeight + "px";
    };
    fit();
    window.addEventListener("resize", fit);
    return () => window.removeEventListener("resize", fit);
  }, [accessToken, draft, empty, compact, selection]);

  useEffect(() => {
    if (pending) thread.current?.lastElementChild?.scrollIntoView({ block: "start" });
  }, [pending]);

  useEffect(() => {
    if (chatId) thread.current?.lastElementChild?.scrollIntoView({ block: "start" });
  }, [chatId]);

  useEffect(() => () => request.current?.abort(), []);

  useEffect(() => {
    if (!accessToken) return;
    const controller = new AbortController();
    async function load() {
      try {
        const response = await fetch("/chats", {
          headers: { Authorization: `Bearer ${accessToken}` },
          signal: controller.signal,
        });
        if (!response.ok) throw new Error();
        const result: ChatSummary[] = await response.json();
        setChats(result);
      } catch {
        // An expired session also ends here. The next question or opened chat asks for a new login.
        if (!controller.signal.aborted) setChats(null);
      }
    }
    load();
    return () => controller.abort();
  }, [accessToken, chatsRequest]);

  /** Empty the workspace and stop waiting for a running request. */
  function clearChat() {
    request.current?.abort();
    request.current = null;
    setChatId(null);
    setTurns([]);
    setPending("");
    setOpening(null);
    setSelection(null);
    setError("");
  }

  function reset() {
    clearChat();
    setDraft("");
    setHistoryOpen(false);
    input.current?.focus();
  }

  /** Leave nothing of this user on the page, because someone else may sign in next. */
  function endSession(message: string) {
    clearChat();
    setDraft("");
    setChats(undefined);
    setHistoryOpen(false);
    updateSessionToken(null);
    setLoginError(message);
  }

  function expireSession() {
    endSession(t("Your session expired. Please sign in again.", "Deine Sitzung ist abgelaufen. Bitte melde dich erneut an."));
  }

  async function openChat(id: string) {
    setHistoryOpen(false);
    if (id === chatId) return;
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    setPending("");
    setError("");
    setOpening(id);
    try {
      const response = await fetch("/chats/" + id, {
        headers: { Authorization: `Bearer ${accessToken}` },
        signal: controller.signal,
      });
      if (response.status === 401) return expireSession();
      if (!response.ok) throw new Error();
      const chat: SavedChat = await response.json();
      setTurns(chat.turns.map(({ question, response }) => ({ question, reply: response })));
      setChatId(id);
      setSelection(null);
    } catch {
      if (!controller.signal.aborted) {
        setError(t("Couldn’t open the chat. Please try again.", "Der Chat konnte nicht geöffnet werden. Bitte erneut versuchen."));
      }
    } finally {
      if (!controller.signal.aborted) {
        request.current = null;
        setOpening(null);
      }
    }
  }

  async function removeChat(chat: ChatSummary) {
    // Before the request, because the user may open another chat while it runs.
    if (chat.id === chatId) reset();
    try {
      const response = await fetch("/chats/" + chat.id, {
        method: "DELETE",
        headers: { Authorization: `Bearer ${accessToken}` },
      });
      if (response.status === 401) return expireSession();
      // 404: the chat is already gone, for example deleted in another tab.
      if (!response.ok && response.status !== 404) throw new Error();
      setChats((previous) => previous && previous.filter(({ id }) => id !== chat.id));
    } catch {
      setError(t("Couldn’t delete the chat. Please try again.", "Der Chat konnte nicht gelöscht werden. Bitte erneut versuchen."));
    }
  }

  async function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (loginPending) return;
    setLoginPending(true);
    setLoginError("");
    try {
      const response = await fetch("/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username, password }),
      });
      if (response.status === 401) {
        setLoginError(t("Incorrect username or password.", "Benutzername oder Passwort ist falsch."));
        return;
      }
      if (!response.ok) throw new Error("Login request failed.");
      const result: LoginResponse = await response.json();
      if (typeof result.access_token !== "string" || !result.access_token) {
        throw new Error("Login response did not contain an access token.");
      }
      updateSessionToken(result.access_token);
      setPassword("");
    } catch {
      setLoginError(
        t(
          "Login failed. Check that the backend is available and try again.",
          "Anmeldung fehlgeschlagen. Prüfe, ob das Backend erreichbar ist, und versuche es erneut.",
        ),
      );
    } finally {
      setLoginPending(false);
    }
  }

  function logout() {
    endSession("");
  }

  async function ask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const question = draft.trim();
    if (!accessToken || !question || request.current) return;
    const controller = new AbortController();
    request.current = controller;
    const id = chatId ?? crypto.randomUUID();
    setChatId(id);
    setError("");
    setPending(question);
    setDraft("");
    try {
      const response = await fetch("/ask", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${accessToken}`,
        },
        body: JSON.stringify({ question, chat_id: id }),
        signal: controller.signal,
      });
      if (response.status === 401) return expireSession();
      if (!response.ok) throw new Error();
      const reply: Reply = await response.json();
      if (typeof reply.answer !== "string" || !Array.isArray(reply.citations)) throw new Error();
      setTurns((previous) => [...previous, { question, reply }]);
      if (response.headers.get("X-Chat-Saved") === "false") {
        setError(t("This answer couldn’t be saved to your history.", "Diese Antwort konnte nicht gespeichert werden."));
      } else {
        // Move the chat to the top here instead of requesting the whole list after each answer.
        setChats((previous) => previous && [
          previous.find((chat) => chat.id === id) ?? { id, title: question },
          ...previous.filter((chat) => chat.id !== id),
        ]);
        if (!chats) setChatsRequest((count) => count + 1);
      }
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
  const overviewUrl = german ? "/?lang=de" : "/";
  const home = t("Overview", "Übersicht");
  const sidebar = historyOpen
    ? t("Close history", "Verlauf schließen")
    : compact
    ? t("Expand sidebar", "Seitenleiste öffnen")
    : t("Collapse sidebar", "Seitenleiste einklappen");
  const placeholder = empty
    ? t("Ask a question or enter a reference", "Frage oder Fundstelle eingeben")
    : t("Ask another question", "Weitere Frage stellen");

  if (accessToken === undefined) {
    return (
      <div id="study" lang={german ? "de" : "en"} data-space="auth">
        <main id="research">
          <p className="auth-loading">{t("Loading…", "Wird geladen …")}</p>
        </main>
      </div>
    );
  }

  if (!accessToken) {
    return (
      <div id="study" lang={german ? "de" : "en"} data-space="auth">
        <main id="research">
          <section className="auth-card" aria-labelledby="auth-title">
            <Link href={overviewUrl} className="auth-brand">RegLens</Link>
            <h1 id="auth-title">{t("Sign in to ask", "Anmelden, um Fragen zu stellen")}</h1>
            <p>
              {t(
                "Use your Compliance Search account to continue.",
                "Melde dich mit deinem Compliance-Search-Konto an, um fortzufahren.",
              )}
            </p>
            <form onSubmit={login}>
              <label htmlFor="auth-username">{t("Username", "Benutzername")}</label>
              <input
                id="auth-username"
                name="username"
                autoComplete="username"
                required
                value={username}
                onChange={(event) => setUsername(event.target.value)}
              />
              <label htmlFor="auth-password">{t("Password", "Passwort")}</label>
              <div className="auth-password-field">
                <input
                  id="auth-password"
                  name="password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
                  required
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                />
                <button
                  className="auth-password-toggle"
                  type="button"
                  aria-label={showPassword ? t("Hide password", "Passwort ausblenden") : t("Show password", "Passwort anzeigen")}
                  aria-controls="auth-password"
                  aria-pressed={showPassword}
                  onClick={() => setShowPassword((visible) => !visible)}
                >
                  <svg
                    viewBox="0 0 24 24"
                    width="19"
                    height="19"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="1.7"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    aria-hidden="true"
                  >
                    {showPassword ? (
                      <>
                        <path d="M3 3l18 18" />
                        <path d="M10.6 10.6a2 2 0 0 0 2.8 2.8" />
                        <path d="M9.9 5.2A10.7 10.7 0 0 1 12 5c5.2 0 8.6 5.4 9 6-.3.5-1.6 2.5-4 3.8" />
                        <path d="M6.2 6.2C3.9 7.6 2.4 10 2 11c.4.6 3.8 6 10 6 1 0 2-.2 2.8-.5" />
                      </>
                    ) : (
                      <>
                        <path d="M2 12s3.6-6 10-6 10 6 10 6-3.6 6-10 6-10-6-10-6Z" />
                        <circle cx="12" cy="12" r="2.5" />
                      </>
                    )}
                  </svg>
                </button>
              </div>
              {loginError && <p className="auth-error" role="alert">{loginError}</p>}
              <button type="submit" disabled={loginPending}>
                {loginPending ? t("Signing in…", "Anmeldung läuft …") : t("Sign in", "Anmelden")}
              </button>
            </form>
          </section>
        </main>
      </div>
    );
  }

  return (
    <div
      id="study"
      lang={german ? "de" : "en"}
      data-space={empty ? "search" : "chat"}
      className={compact ? "compact" : ""}
      data-history={historyOpen ? "open" : undefined}
      data-evidence={selection ? "open" : undefined}
      onKeyDown={(event) => {
        if (event.key !== "Escape") return;
        setSelection(null);
        setHistoryOpen(false);
      }}
    >
      <div className="workspace">
        <div
          id="desk-slot"
          onClick={(event) => {
            if (event.target === event.currentTarget) setHistoryOpen(false);
          }}
        >
          <aside id="sidebar" aria-label="Navigation">
            <div className="side-top">
              <Link href={overviewUrl} className="product-name">
                <RegLensIcon size={31} />
                RegLens
              </Link>
              <button
                className="rail-icon"
                title={sidebar}
                aria-label={sidebar}
                onClick={() => (historyOpen ? setHistoryOpen(false) : setCompact(!compact))}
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
              <Link href={overviewUrl} className="side-item" title={home} aria-label={home}>
                ← <span>{home}</span>
              </Link>
            </div>
            <ChatHistory
              chats={chats}
              active={chatId}
              opening={opening}
              answering={!!pending}
              german={german}
              open={openChat}
              remove={removeChat}
            />
          </aside>
        </div>
        <main id="research">
          <button id="logout" type="button" onClick={logout}>
            {t("Sign out", "Abmelden")}
          </button>
          <h1 className="visually-hidden">RegLens</h1>
          <div id="chat-bar">
            <button
              id="open-history"
              className="square"
              aria-label={t("Open history", "Verlauf öffnen")}
              aria-controls="sidebar"
              aria-expanded={historyOpen}
              onClick={() => setHistoryOpen(true)}
            >
              ☰
            </button>
            <Link href={overviewUrl} id="open-side" aria-label={home}>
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
                    disabled={!!pending || !!opening || !draft.trim()}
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
            accessToken={accessToken}
            expireSession={expireSession}
          />
        )}
      </div>
    </div>
  );
}
