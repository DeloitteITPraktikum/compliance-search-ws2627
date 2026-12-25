import Link from "next/link";
import { Fragment, useEffect, useRef, useState, type CSSProperties } from "react";
import { sourceFor, type Language, type SourceKey } from "../sources";
import { citationsFor, example, libraryPages } from "./example";
import { Marks, PagePhoto } from "./documents";
import { RegLensIcon, SearchArrow } from "../icons";
import "./library.css";

const groups = [
  { en: "EU regulations", de: "EU-Verordnungen", docs: ["dora", "crr", "mica", "ai"] },
  { en: "EU directives", de: "EU-Richtlinien", docs: ["crd"] },
  { en: "Technical standards", de: "Technische Standards", docs: ["rts", "its"] },
  { en: "BaFin circulars", de: "BaFin-Rundschreiben", docs: ["marisk", "bait", "vait"] },
  { en: "EBA guidelines", de: "EBA-Leitlinien", docs: ["eba"] },
] as const;

function Layers({ count, className }: { count: number; className: string }) {
  return Array.from({ length: count }, (_, i) => (
    <span key={i} className={className} style={{ "--n": count - i } as CSSProperties} />
  ));
}

function Archive({ language }: { language: Language }) {
  const [hovered, setHovered] = useState<SourceKey | null>(null);
  const front = hovered ?? example.citations[0].doc;
  const de = language === "de";
  function title(key: SourceKey) {
    if (key === "eba") return de ? "Auslagerungen" : "Outsourcing arrangements";
    if (key === "ai" && de) return "KI-Verordnung";
    return sourceFor(key).name;
  }
  return (
    <section className="lb-library" aria-labelledby="lb-library-heading">
      <div className="lb-content lb-archive">
        <div className="lb-library-text">
          <h2 id="lb-library-heading">{de ? "Die Quellen von RegLens." : "The sources behind RegLens."}</h2>
          <dl className="lb-sources">
            {groups.map((group) => (
              <div key={group.en} className="lb-row">
                <dt>{group[language]}</dt>
                <dd>
                  {group.docs.map((doc, i) => (
                    <Fragment key={doc}>
                      {i > 0 && ", "}
                      <span
                        data-front={hovered === doc ? "" : undefined}
                        style={{ "--light": sourceFor(doc).paper } as CSSProperties}
                      >
                        {title(doc)}
                      </span>
                    </Fragment>
                  ))}
                </dd>
              </div>
            ))}
          </dl>
        </div>
        <div className="lb-scene" aria-hidden="true">
          <div className="lb-ground" />
          <div className="lb-books" onPointerLeave={() => setHovered(null)}>
            {libraryPages(language).map(({ doc, excerptLines }, i) => {
              const source = sourceFor(doc);
              return (
                <div
                  key={doc}
                  className="lb-book"
                  data-slot={i}
                  data-front={front === doc ? "" : undefined}
                  style={{ "--source": source.color, "--light": source.paper } as CSSProperties}
                  onPointerEnter={(event) => {
                    if (event.pointerType !== "touch") setHovered(doc);
                  }}
                >
                  <span className="lb-spine" />
                  <Layers count={10} className="lb-folio" />
                  <Layers count={3} className="lb-leaf" />
                  <span className="lb-sheet">
                    <PagePhoto language={language} doc={doc} className="rl-library-page" />
                    <i data-corner="tl" />
                    <i data-corner="tr" />
                    <i data-corner="bl" />
                    <Marks lines={excerptLines} className="lb-pin" />
                    <span className="lb-tab">{source.name}</span>
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </section>
  );
}

function BilingualAnswer({ language }: { language: Language }) {
  const comparison = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const panel = comparison.current!;
    const reduced = matchMedia("(prefers-reduced-motion: reduce)");
    const events = new AbortController();
    const { signal } = events;
    let visible = false,
      hovering = false,
      timer: number | undefined;
    // Finish the current wipe on hover so a complete sentence stays readable.
    function cycle(delay = 3100) {
      clearTimeout(timer);
      if (signal.aborted || !visible || hovering || reduced.matches || document.hidden) return;
      timer = window.setTimeout(() => {
        panel.dataset.language = panel.dataset.language === "en" ? "de" : "en";
        cycle();
      }, delay);
    }
    const observer = new IntersectionObserver(
      ([entry]) => {
        visible = entry.intersectionRatio >= 0.4;
        cycle(1450);
      },
      { threshold: 0.4 },
    );
    observer.observe(panel);
    panel.addEventListener(
      "pointerenter",
      (event) => {
        hovering = event.pointerType !== "touch";
        cycle();
      },
      { signal },
    );
    panel.addEventListener(
      "pointerleave",
      () => {
        hovering = false;
        cycle();
      },
      { signal },
    );
    reduced.addEventListener("change", () => cycle(), { signal });
    document.addEventListener("visibilitychange", () => cycle(), { signal });
    return () => {
      events.abort();
      observer.disconnect();
      clearTimeout(timer);
    };
  }, [language]);
  const de = language === "de";
  const answer = example.citations[1].statement;
  return (
    <section className="lb-language" aria-labelledby="lb-language-heading">
      <div className="lb-content lb-bilingual">
        <h2 id="lb-language-heading">
          <span>{de ? "Eine Antwort." : "One answer."}</span>{" "}
          <span>{de ? "Zwei Sprachen." : "Two languages."}</span>
        </h2>
        <div ref={comparison} className="lb-example" data-language={language}>
          <div className="lb-answer" lang="en">
            <span>English</span>
            <p>{answer.en}</p>
          </div>
          <div className="lb-answer" lang="de">
            <span>Deutsch</span>
            <p>{answer.de}</p>
          </div>
        </div>
      </div>
    </section>
  );
}

function Questions({ language }: { language: Language }) {
  const t = (en: string, de: string) => (language === "de" ? de : en);
  return (
    <section id="rl-faq" tabIndex={-1} aria-labelledby="lb-faq-heading">
      <div className="lb-content lb-faq-area">
        <h2 id="lb-faq-heading">{t("Frequently asked questions", "Häufige Fragen")}</h2>
        <div className="lb-questions">
          <details>
            <summary>{t("How do I start a search?", "Wie starte ich eine Suche?")}</summary>
            <p>
              {t(
                "Open the search and type your question. If you select a source in the illustration above first, you can edit its example question before sending it.",
                "Öffnen Sie die Suche und geben Sie Ihre Frage ein. Wenn Sie vorher in der Grafik oben eine Quelle auswählen, können Sie die Beispielfrage vor dem Absenden bearbeiten.",
              )}
            </p>
          </details>
          <details>
            <summary>{t("Which documents can I search?", "Welche Dokumente kann ich durchsuchen?")}</summary>
            <p>
              {t(
                "The collection includes EU regulations and directives, technical standards, BaFin circulars and EBA guidelines. Topics range from capital requirements and outsourcing to crypto-assets and artificial intelligence.",
                "Der Bestand umfasst EU-Verordnungen und -Richtlinien, technische Standards, BaFin-Rundschreiben und EBA-Leitlinien. Die Themen reichen von Eigenmitteln und Auslagerungen bis zu Kryptowerten und künstlicher Intelligenz.",
              )}
              <small>
                {t(
                  "Excerpts from EUR-Lex (eur-lex.europa.eu), © European Union, 1998–2026. Consolidated CRR and MiCA texts under CC BY 4.0. Only the Official Journal versions are authentic.",
                  "Auszüge aus EUR-Lex (eur-lex.europa.eu), © Europäische Union, 1998–2026. Konsolidierte Fassungen von CRR und MiCA unter CC BY 4.0. Maßgeblich ist das Amtsblatt der EU.",
                )}
              </small>
              <small>
                MaRisk © Bundesanstalt für Finanzdienstleistungsaufsicht (www.bafin.de). EBA/GL/2019/02 ·
                European Banking Authority (www.eba.europa.eu).
              </small>
            </p>
          </details>
          <details>
            <summary>{t("Can I ask in a different language?", "Kann ich die Sprache wechseln?")}</summary>
            <p>
              {t(
                "Yes. Ask in English or German. RegLens answers in the language of your question and keeps quotations in their original language.",
                "Ja. RegLens antwortet auf Deutsch oder Englisch, je nach Sprache Ihrer Frage. Zitate bleiben im Original.",
              )}
            </p>
          </details>
          <details>
            <summary>
              {t("What if the sources don’t answer my question?", "Was passiert, wenn ein Beleg fehlt?")}
            </summary>
            <p>
              {t(
                "RegLens tells you when it can’t find an answer in the documents.",
                "RegLens weist Sie darauf hin, wenn sich die Frage mit den vorhandenen Dokumenten nicht beantworten lässt.",
              )}
            </p>
          </details>
        </div>
      </div>
    </section>
  );
}

export function Library({ language, search }: { language: Language; search: string }) {
  const de = language === "de";
  return (
    <div id="rl-below" tabIndex={-1}>
      <Archive language={language} />
      <BilingualAnswer language={language} />
      <section className="lb-unknown" aria-labelledby="lb-unknown-heading">
        <div className="lb-content lb-missing">
          <h2 id="lb-unknown-heading">
            {de ? "Und wenn der Beleg fehlt?" : "What if the sources don’t say?"}
          </h2>
          <div className="lb-reading">
            <p className="lb-request">
              {de
                ? "Wer unterschreibt in unserer Bank das Auslagerungsregister?"
                : "Who at our bank signs the outsourcing register?"}
            </p>
            <div className="lb-search" aria-hidden="true">
              {citationsFor(language).map(({ doc, excerptLines }) => (
                <div
                  key={doc}
                  className="lb-sample"
                  data-caption={sourceFor(doc).name}
                  style={{ "--color": sourceFor(doc).color } as CSSProperties}
                >
                  <PagePhoto
                    language={language}
                    doc={doc}
                    style={{ transform: "translateY(" + (12 - excerptLines[0][1]) + "%)" }}
                  />
                </div>
              ))}
            </div>
            <div className="lb-response">
              <RegLensIcon />
              <p>
                {de
                  ? "Die Dokumente enthalten keine Informationen zu dieser Frage."
                  : "The documents do not contain information on this question."}
              </p>
            </div>
          </div>
        </div>
      </section>
      <Questions language={language} />
      <footer className="lb-finish">
        <div className="lb-content lb-finish-area">
          <div className="lb-invite">
            <h2>{de ? "Was möchten Sie prüfen?" : "What would you like to check?"}</h2>
            <p className="lb-body">
              {de
                ? "Stellen Sie Ihre eigene Frage und lesen Sie die Quellen direkt neben der Antwort."
                : "Ask your own question and read the sources alongside the answer."}
            </p>
            <Link className="lb-search-link" href={search}>
              <span>{de ? "Zur Suche" : "Start searching"}</span>
              <SearchArrow />
            </Link>
          </div>
          <div className="lb-emboss" aria-hidden="true">
            <span>§</span>
            <span>§</span>
            <span>§</span>
            <span>§</span>
          </div>
        </div>
      </footer>
    </div>
  );
}
