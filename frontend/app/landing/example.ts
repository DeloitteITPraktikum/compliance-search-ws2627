import type { Language } from "../sources";

// A prepared example. Coordinates are percentages of each original PDF page.
export const example = {
  question: {
    en: "Does intragroup outsourcing need a reference number?",
    de: "Braucht jede gruppeninterne Auslagerung eine Referenznummer?",
  },
  citations: [
    {
      doc: "marisk",
      document_id: "RS-06-2024-BA_DE",
      version: "2024-05-29",
      page_start: 30,
      lang: "de",
      quote:
        "… einschließlich der Auslagerungsvereinbarungen mit Auslagerungsunternehmen innerhalb einer Institutsgruppe oder eines Finanzverbundes.",
      highlight: "innerhalb einer Institutsgruppe",
      term: "Institutsgruppe",
      excerptLines: [
        [70.105, 22.978, 14.114, 1.722],
        [17.275, 24.673, 62.548, 1.722],
        [17.275, 26.454, 36.155, 1.722],
      ],
      emphasisLines: [
        [67.472, 24.673, 12.351, 1.722],
        [17.275, 26.454, 12.457, 1.722],
      ],
      statement: {
        en: "Yes. The register includes outsourcing within the group.",
        de: "Ja. Auch gruppeninterne Auslagerungen gehören ins Register.",
      },
      topic: {
        en: "Intragroup outsourcing",
        de: "Gruppeninterne Auslagerungen",
      },
      label: {
        en: "AT 9 para. 14",
        de: "AT 9 Tz. 14",
      },
    },
    {
      doc: "eba",
      document_id: "EBA-GL-2019-02_EN",
      version: "2019-02-25",
      page_start: 37,
      lang: "en",
      quote: "a reference number for each outsourcing arrangement",
      highlight: "a reference number",
      term: "reference number",
      excerptLines: [[23.38, 18.8, 41.631, 1.311]],
      emphasisLines: [[23.38, 18.8, 14.98, 1.311]],
      statement: {
        en: "Each arrangement should have its own reference number.",
        de: "Jede Vereinbarung sollte eine eigene Referenznummer haben.",
      },
      topic: {
        en: "Reference number",
        de: "Referenznummer",
      },
      label: {
        en: "Para. 54(a)",
        de: "Tz. 54 a",
      },
    },
  ],
} as const;

const germanEba = {
  ...example.citations[1],
  document_id: "EBA-GL-2019-02_DE",
  page_start: 23,
  lang: "de",
  quote: "eine Referenznummer für jede Auslagerungsvereinbarung",
  highlight: "eine Referenznummer",
  term: "Referenznummer",
  excerptLines: [[23.379, 34.219, 43.62, 1.666]],
  emphasisLines: [[23.379, 34.219, 16.803, 1.666]],
} as const;

export function citationsFor(language: Language) {
  return language === "de" ? [example.citations[0], germanEba] as const : example.citations;
}

export const libraryPages = (language: Language) => [
  ...citationsFor(language),
  {
    doc: "dora",
    excerptLines: [
      [11.429, 65.199, 44.976, 1.14],
      [11.429, 67.394, 49.606, 1.14],
    ],
  },
] as const;
