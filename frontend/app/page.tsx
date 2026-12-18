"use client";

import Image from "next/image";
import Link from "next/link";
import { useLayoutEffect, useRef, useState, type CSSProperties } from "react";
import { startIllustration } from "./illustration";
import { sourceFor, sourceName, topics, type Language } from "./sources";
import { startStory } from "./landing/animate-story";
import { Story } from "./landing/story";
import { Library } from "./landing/library";
import { Highlight } from "./landing/documents";
import { FileIcon, SearchArrow } from "./icons";
import { useDocumentLanguage } from "./use-document-language";
import "./landing.css";

type Menu = "nav" | "language";
type Animation = ReturnType<typeof startIllustration>;

export default function Landing() {
  const page = useRef<HTMLDivElement>(null);
  const illustration = useRef<Animation | null>(null);
  const story = useRef<ReturnType<typeof startStory> | null>(null);
  const [language, setLanguage] = useState<Language>("en");
  useDocumentLanguage(language);
  const [menu, setMenu] = useState<Menu | null>(null);
  const [selected, setSelected] = useState(-1);
  const focusIntro = useRef(false);
  const t = (en: string, de: string) => (language === "en" ? en : de);
  const topic = topics[selected];
  const search = language === "de" ? "/search?lang=de" : "/search";
  const destination = topic ? { pathname: "/search", query: { example: topic.key, lang: language } } : search;

  function select(index: number, focus = true) {
    focusIntro.current = focus;
    setSelected(index);
  }

  useLayoutEffect(() => {
    const root = page.current!;
    const mobile = matchMedia("(max-width:680px)");
    const events = new AbortController();
    const { signal } = events;
    const closeMenus = () => setMenu(null);
    const restoreLanguage = () => {
      const language = new URLSearchParams(location.search).get("lang");
      setLanguage(language === "de" ? "de" : "en");
    };
    restoreLanguage();
    window.addEventListener("popstate", restoreLanguage, { signal });
    mobile.addEventListener("change", closeMenus, { signal });
    const dismiss = (event: Event) => {
      if (!(event.target instanceof Element) || !event.target.closest("#nav, #hamburger, .languages"))
        closeMenus();
    };
    document.addEventListener("pointerdown", dismiss, { signal });
    document.addEventListener("focusin", dismiss, { signal });

    document.documentElement.dataset.scrollBehavior = "smooth";
    const picture = startIllustration(root, topics);
    const tour = startStory(root, closeMenus);
    illustration.current = picture;
    story.current = tour;

    return () => {
      events.abort();
      picture.destroy();
      tour.destroy();
      closeMenus();
      delete document.documentElement.dataset.scrollBehavior;
    };
  }, []);

  useLayoutEffect(() => {
    story.current?.setLanguage(language);
  }, [language]);

  useLayoutEffect(() => {
    illustration.current?.select(selected);
    if (!focusIntro.current) return;
    focusIntro.current = false;
    const intro = page.current!.querySelector(selected < 0 ? "#hero" : "#example")!;
    intro.querySelector("h1")!.focus({ preventScroll: true });
    const header = page.current!.querySelector("header")!;
    if (intro.firstElementChild!.getBoundingClientRect().top < header.offsetHeight) {
      window.scrollTo({ top: 0, behavior: "instant" });
    }
  }, [selected]);

  useLayoutEffect(() => {
    if (menu === "nav")
      page.current!.querySelector<HTMLAnchorElement>("#nav a")!.focus({ preventScroll: true });
  }, [menu]);

  function closeMenu(root: Element) {
    root.querySelector<HTMLButtonElement>(`[data-menu=${menu}]`)?.focus({ preventScroll: true });
    setMenu(null);
  }

  function changeLanguage(lang: Language, button: HTMLButtonElement) {
    const url = new URL(location.href);
    if (lang === "de") url.searchParams.set("lang", lang);
    else url.searchParams.delete("lang");
    window.history.replaceState(null, "", url);
    setLanguage(lang);
    closeMenu(button.closest("header")!);
  }

  const languages = (["en", "de"] as const).map((lang) => (
    <button
      type="button"
      key={lang}
      data-lang={lang}
      lang={lang}
      aria-pressed={lang === language}
      onClick={(event) => changeLanguage(lang, event.currentTarget)}
    >
      {lang === "en" ? "English" : "Deutsch"}
    </button>
  ));

  return (
    <div
      id="reglens"
      ref={page}
      lang={language}
      onKeyDown={(event) => {
        if (event.key === "Escape") {
          if (menu) closeMenu(event.currentTarget);
          else if (topic && page.current!.querySelector("#landing")!.getBoundingClientRect().bottom > 0)
            select(-1);
        }
      }}
    >
      <div id="engraving" aria-hidden="true">
        <div className="print">
          <canvas />
          <canvas />
        </div>
      </div>
      <header id="masthead">
        <div className="masthead-row">
          <a
            className="brand"
            href="#landing"
            aria-label="Deloitte RegLens"
            onClick={() => {
              select(-1, false);
              setMenu(null);
            }}
          >
            <Image className="wordmark" src="/deloitte.svg" alt="Deloitte" width={143} height={27} />
            <span className="product">RegLens</span>
          </a>
          <nav
            id="nav"
            className={menu === "nav" ? "open" : undefined}
            aria-label={t("Main navigation", "Hauptnavigation")}
            onClick={() => setMenu(null)}
          >
            <a href="#rl-journey">
              <i className="navmark weave" aria-hidden="true" />
              {t("How it works", "So funktioniert’s")}
            </a>
            <a href="#rl-below">
              <i className="navmark leaf" aria-hidden="true" />
              {t("Sources", "Quellen")}
            </a>
            <a href="#rl-faq">
              <i className="navmark flower" aria-hidden="true" />
              FAQ
            </a>
            <div className="phone-languages">{languages}</div>
          </nav>
          <div className="tools">
            <div className="drop languages">
              <button
                type="button"
                aria-expanded={menu === "language"}
                aria-controls="language"
                data-menu="language"
                aria-label={t("EN, change language", "DE, Sprache ändern")}
                onClick={() => setMenu(menu === "language" ? null : "language")}
                onKeyDown={(event) => {
                  if (event.key === "ArrowDown") {
                    event.preventDefault();
                    setMenu("language");
                    requestAnimationFrame(() =>
                      page.current
                        ?.querySelector<HTMLButtonElement>("#language button")
                        ?.focus({ preventScroll: true }),
                    );
                  }
                }}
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
                {languages}
              </div>
            </div>
            <Link href={destination} className="cta open-search" onNavigate={() => setMenu(null)}>
              <span className="search-long">
                {topic ? t("Open in search", "Frage öffnen") : t("Start searching", "Zur Suche")}
              </span>
              <span className="search-short">{t("Search", "Suche")}</span>
              <span className="tile" aria-hidden="true">
                <SearchArrow />
              </span>
            </Link>
            <button
              type="button"
              id="hamburger"
              data-menu="nav"
              aria-controls="nav"
              aria-expanded={menu === "nav"}
              aria-label={t("Menu", "Menü")}
              onClick={() => setMenu(menu === "nav" ? null : "nav")}
              onKeyDown={(event) => {
                if (event.key === "ArrowDown") {
                  event.preventDefault();
                  setMenu("nav");
                }
              }}
            >
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" aria-hidden="true">
                <path d={menu === "nav" ? "M4 4l16 16M20 4 4 20" : "M2 8h20M2 16h20"} />
              </svg>
            </button>
          </div>
        </div>
      </header>
      <main>
        <div id="landing" tabIndex={-1}>
          <div className="frame">
            <div className="hero-row">
              <section id="hero" className="intro" hidden={!!topic}>
                <div className="kicker">
                  {t("AI for regulatory research", "KI für regulatorische Recherche")}
                </div>
                <h1 tabIndex={-1}>
                  <span>{t("Ask a question.", "Fragen stellen.")}</span>
                  <span>{t("Trace the answer.", "Quellen prüfen.")}</span>
                </h1>
                <p>
                  {t(
                    "Search financial regulations in English or German. Read the original text alongside each answer.",
                    "Recherchieren Sie Finanzvorschriften auf Deutsch oder Englisch. Neben der Antwort steht der Originaltext.",
                  )}
                </p>
                <a className="cta explore" href="#rl-journey">
                  {t("Follow a question", "Beispiel ansehen")}
                  <span className="tile" aria-hidden="true">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1">
                      <path d="M12 3v17M5 13l7 7 7-7" />
                    </svg>
                  </span>
                </a>
              </section>
              <section id="example" className="intro" hidden={!topic}>
                {topic && (
                  <>
                    <button type="button" className="back" onClick={() => select(-1)}>
                      <svg
                        width="20"
                        height="20"
                        viewBox="0 0 24 24"
                        fill="none"
                        stroke="currentColor"
                        strokeWidth="1.8"
                        aria-hidden="true"
                      >
                        <path d="M20 12H4m7-7-7 7 7 7" />
                      </svg>
                      {t("Overview", "Übersicht")}
                    </button>
                    <h1 tabIndex={-1}>{topic.question[language]}</h1>
                    <p>{topic.answer[language]}</p>
                    <figure>
                      <blockquote lang={topic.lang}>
                        <Highlight text={topic.quote} phrase={topic.focus} />
                      </blockquote>
                      <figcaption>
                        <FileIcon doc={topic.key} />
                        {sourceName(sourceFor(topic.key), language)} · {topic.cite[language]}
                      </figcaption>
                    </figure>
                  </>
                )}
              </section>
              <section
                id="diagram"
                aria-label={t("Example questions by source", "Beispielfragen nach Quelle")}
              >
                <canvas id="streams" aria-hidden="true" />
                <div id="documents">
                  {topics.map(({ key, x, y, question }, i) => {
                    const source = sourceFor(key);
                    const name = sourceName(source, language);
                    return (
                      <button
                        key={key}
                        type="button"
                        className="doc"
                        data-source={key}
                        aria-controls="example"
                        aria-label={name + " · " + question[language]}
                        aria-pressed={selected === i}
                        onClick={() => select(selected === i ? -1 : i)}
                        style={
                          { "--tone": source.color, left: x / 7 + "%", top: y / 7 + "%" } as CSSProperties
                        }
                      >
                        <FileIcon doc={key} />
                        {name}
                        <span className="plus" aria-hidden="true">
                          +
                        </span>
                      </button>
                    );
                  })}
                </div>
              </section>
            </div>
          </div>
        </div>
        <div id="rl-experience">
          <Story language={language} onReturn={() => select(-1, false)} />
          <Library language={language} search={search} />
        </div>
      </main>
    </div>
  );
}
