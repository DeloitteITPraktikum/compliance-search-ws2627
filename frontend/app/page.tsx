"use client";

import Image from "next/image";
import Link from "next/link";
import { useEffect, useRef, useState, type CSSProperties } from "react";
import { startIllustration } from "./illustration";
import { FileIcon, topics } from "./sources";
import "./landing.css";

export default function Landing() {
  const [language, setLanguage] = useState<"en" | "de">("en");
  const [menu, setMenu] = useState("");
  const [mobileNav, setMobileNav] = useState(false);
  const [how, setHow] = useState(false);
  const [selected, setSelected] = useState(0);
  const [paused, setPaused] = useState(false);
  const flow = useRef<ReturnType<typeof startIllustration> | null>(null);
  const faq = useRef<HTMLDialogElement>(null);
  const t = (en: string, de: string) => (language === "en" ? en : de);
  const searchUrl = language === "de" ? "/search?lang=de" : "/search";
  const searchLabel = t("Start searching", "Zur Suche");
  const example = (key: string) => ({ pathname: "/search", query: { example: key, lang: language } });

  useEffect(() => {
    const animation = startIllustration(topics);
    flow.current = animation;
    const frame = requestAnimationFrame(() => setPaused(animation.paused));
    function dismiss(event: Event) {
      if (!(event.target instanceof Element) || !event.target.closest(".drop")) setMenu("");
      if (!(event.target instanceof Element) || !event.target.closest("#nav, #hamburger"))
        setMobileNav(false);
    }
    function escape(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setMenu("");
        setMobileNav(false);
      }
    }
    document.addEventListener("pointerdown", dismiss);
    document.addEventListener("keydown", escape);
    return () => {
      cancelAnimationFrame(frame);
      animation.destroy();
      document.removeEventListener("pointerdown", dismiss);
      document.removeEventListener("keydown", escape);
    };
  }, []);

  useEffect(() => {
    flow.current?.story(how, selected);
  }, [how, selected]);

  const languageOptions = (["en", "de"] as const).map((lang) => (
    <button
      key={lang}
      data-lang={lang}
      lang={lang}
      aria-pressed={lang === language}
      onClick={() => {
        setLanguage(lang);
        setMobileNav(false);
        setMenu("");
      }}
    >
      {lang === "en" ? "English" : "Deutsch"}
    </button>
  ));
  const steps = [
    [
      t("Ask in English or German", "Frage stellen"),
      t(
        "Write your question in your own words. You don’t need an article number.",
        "Stellen Sie Ihre Frage auf Deutsch oder Englisch. Die Artikelnummer müssen Sie nicht kennen.",
      ),
    ],
    [
      t("Find matching passages", "Passende Textstellen finden"),
      t(
        "RegLens searches for relevant passages across both languages, even when a document uses different terms.",
        "RegLens sucht in beiden Sprachen nach passenden Textstellen, auch wenn ein Dokument andere Begriffe verwendet.",
      ),
    ],
    [
      t("Check the answer", "Antwort überprüfen"),
      t(
        "Open a citation to compare the answer with the wording on the original page.",
        "Mit einem Klick auf den Beleg sehen Sie den Originalwortlaut und können das PDF öffnen.",
      ),
    ],
  ];
  const questions = [
    [
      t("Which documents can I search?", "Welche Dokumente kann ich durchsuchen?"),
      t(
        "The collection includes EU financial regulations, BaFin circulars and European Banking Authority guidelines.",
        "Der Bestand umfasst EU-Finanzvorschriften, BaFin-Rundschreiben und Leitlinien der Europäischen Bankenaufsicht.",
      ),
    ],
    [
      t("Can I ask in a different language?", "Kann ich in einer anderen Sprache fragen?"),
      t(
        "Yes. Ask in English or German. Quotations stay in their original language.",
        "Ja. Stellen Sie Fragen auf Deutsch oder Englisch. Zitate bleiben in der Originalsprache.",
      ),
    ],
    [
      t("What if the sources don’t answer my question?", "Was passiert, wenn ein Beleg fehlt?"),
      t(
        "If the collection has no supporting passage, RegLens says so.",
        "Wenn der Bestand keine passende Textstelle enthält, weist RegLens darauf hin.",
      ),
    ],
  ];

  return (
    <div id="study" lang={language} className={paused ? "still" : ""}>
      <div
        id="landing"
        data-page={how ? "how" : "home"}
        style={{ "--selected": topics[selected].color } as CSSProperties}
      >
        <div className="frame">
          <header>
            <button className="brand" onClick={() => setHow(false)}>
              <Image className="wordmark" src="/deloitte.svg" alt="Deloitte" width={143} height={27} />
              <span className="product">RegLens</span>
            </button>
            <nav id="nav" className={mobileNav ? "open" : ""} aria-label={t("Main", "Hauptmenü")}>
              <button
                onClick={() => {
                  setHow(true);
                  setMobileNav(false);
                }}
              >
                <i className="navmark weave" />
                {t("How it works", "So funktioniert’s")}
              </button>
              <div className="drop sources">
                <button
                  aria-expanded={menu === "sources"}
                  aria-controls="sources"
                  onClick={() => setMenu(menu === "sources" ? "" : "sources")}
                >
                  <i className="navmark leaf" />
                  {t("Sources", "Quellen")}
                  <span className="caret" />
                </button>
                <div className="options" id="sources" hidden={menu !== "sources"}>
                  {topics.map((topic) => (
                    <Link key={topic.key} href={example(topic.key)}>
                      <FileIcon color={topic.color} paper={topic.paper} />
                      <span>
                        {topic.name}
                        <small>{topic.label[language]}</small>
                      </span>
                    </Link>
                  ))}
                </div>
              </div>
              <button
                onClick={() => {
                  setMobileNav(false);
                  faq.current?.showModal();
                  flow.current?.sync();
                }}
              >
                <i className="navmark flower" />
                FAQ
              </button>
              <div className="phone-languages">{languageOptions}</div>
            </nav>
            <div className="tools">
              <div className="drop languages">
                <button
                  aria-expanded={menu === "language"}
                  aria-controls="language"
                  onClick={() => setMenu(menu === "language" ? "" : "language")}
                >
                  <svg
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="1.6"
                    aria-hidden="true"
                  >
                    <circle cx="12" cy="12" r="9.5" />
                    <ellipse cx="12" cy="12" rx="4" ry="9.5" />
                    <path d="M2.5 12h19" />
                  </svg>
                  {language.toUpperCase()}
                  <span className="caret" />
                </button>
                <div className="options" id="language" hidden={menu !== "language"}>
                  {languageOptions}
                </div>
              </div>
              <Link className="cta open-search" href={searchUrl}>
                {searchLabel}
                <span className="tile" aria-hidden="true">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1">
                    <path d="M5 19 18.5 5.5M5 5.5h13.5V19" />
                  </svg>
                </span>
              </Link>
              <button
                id="hamburger"
                aria-controls="nav"
                aria-expanded={mobileNav}
                aria-label={t("Menu", "Menü")}
                onClick={() => setMobileNav(!mobileNav)}
              >
                <svg viewBox="0 0 24 24" stroke="currentColor" strokeWidth="1.9" aria-hidden="true">
                  <path d="M2 8h20M2 16h20" />
                </svg>
              </button>
            </div>
          </header>
          <main>
            <section id={how ? "story" : "hero"} className="intro">
              {how ? (
                <>
                  <div className="story-top">
                    <button className="back" onClick={() => setHow(false)}>
                      ← {t("Overview", "Übersicht")}
                    </button>
                  </div>
                  <h1>{t("How it works", "So funktioniert’s")}</h1>
                  <ol className="steps">
                    {steps.map(([title, body]) => (
                      <li key={title}>
                        <h2>{title}</h2>
                        <p>{body}</p>
                      </li>
                    ))}
                  </ol>
                </>
              ) : (
                <>
                  <div className="kicker">
                    {t("AI for regulatory research", "KI für regulatorische Recherche")}
                  </div>
                  <h1>
                    <span>{t("Ask a question.", "Fragen stellen.")}</span>
                    <span>{t("Trace the answer.", "Quellen prüfen.")}</span>
                  </h1>
                  <p>
                    {t(
                      "Search EU financial regulations and BaFin guidance in English or German. Check each answer against the exact passage it cites.",
                      "Durchsuchen Sie EU-Finanzvorschriften und BaFin-Rundschreiben auf Deutsch oder Englisch. Prüfen Sie jede Antwort direkt an der zitierten Textstelle.",
                    )}
                  </p>
                </>
              )}
              <Link className="cta explore" href={example(topics[selected].key)}>
                {t("Explore an example", "Beispiel ansehen")}
                <span className="tile" aria-hidden="true">
                  <svg viewBox="0 0 24 24" fill="currentColor">
                    <path d="M6 3.8 20 12 6 20.2Z" />
                  </svg>
                </span>
              </Link>
            </section>
            <section id="diagram" aria-label={t("Explore a regulatory source", "Dokument auswählen")}>
              <canvas id="streams" aria-hidden="true" />
              <div id="documents">
                {topics.map((topic, i) => (
                  <Link
                    key={topic.key}
                    className="doc"
                    href={example(topic.key)}
                    onClick={(event) => {
                      if (how) {
                        event.preventDefault();
                        setSelected(i);
                      }
                    }}
                    aria-current={how && i === selected ? "true" : undefined}
                    style={
                      {
                        "--tone": topic.color,
                        left: (how ? 16 + 34 * i : topic.x / 7) + "%",
                        top: (how ? 36 : topic.y / 7) + "%",
                      } as CSSProperties
                    }
                  >
                    <FileIcon color={topic.color} paper={topic.paper} />
                    {topic.name}
                    <span className="plus" aria-hidden="true">
                      +
                    </span>
                  </Link>
                ))}
              </div>
              {how && (
                <div id="stages" className="unfolding">
                  <div className="question-node">{t("Your question", "Ihre Frage")}</div>
                  <div className="match-node">
                    <small>{t("Source match", "Fundstelle")}</small>
                    {topics[selected].name}
                  </div>
                  <Link className="result-node" href={example(topics[selected].key)}>
                    {t("Try it", "Ausprobieren")} <b>→</b>
                  </Link>
                </div>
              )}
              <button
                id="pause"
                aria-label={paused ? t("Play", "Abspielen") : t("Pause", "Pausieren")}
                onClick={() => {
                  flow.current?.setPause(!paused);
                  setPaused(!paused);
                }}
              >
                <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
                  <path d={paused ? "M6 4 20 12 6 20Z" : "M6 5h4v14H6zm8 0h4v14h-4z"} />
                </svg>
              </button>
            </section>
          </main>
        </div>
        <canvas id="tide" aria-hidden="true" />
      </div>
      <dialog
        id="detail"
        data-kind="faq"
        ref={faq}
        aria-labelledby="dialog-title"
        onClose={() => flow.current?.sync()}
      >
        <div className="sheet">
          <button id="close" aria-label={t("Close", "Schließen")} onClick={() => faq.current?.close()}>
            ×
          </button>
          <h2 id="dialog-title">{t("Frequently asked questions", "Häufige Fragen")}</h2>
          <div className="answers">
            {questions.map(([question, answer]) => (
              <details key={question}>
                <summary>{question}</summary>
                <p>{answer}</p>
              </details>
            ))}
          </div>
          <Link className="cta" href={searchUrl}>
            {searchLabel} →
          </Link>
        </div>
      </dialog>
    </div>
  );
}
