export type Language = "en" | "de";

export const catalog = [
  {
    key: "dora",
    name: "DORA",
    color: "#008463",
    paper: "#9de9ba",
  },
  {
    key: "marisk",
    name: "MaRisk",
    color: "#167ab4",
    paper: "#a1d9ff",
  },
  {
    key: "eba",
    name: "EBA",
    color: "#7754b2",
    paper: "#d1bcff",
  },
  {
    key: "crr",
    name: "CRR",
    color: "#23718d",
    paper: "#a8e7ed",
  },
  {
    key: "crd",
    name: "CRD",
    color: "#167ab4",
    paper: "#a1d9ff",
  },
  {
    key: "mica",
    name: "MiCA",
    color: "#28714f",
    paper: "#b4ed9a",
  },
  {
    key: "ai",
    name: "AI Act",
    color: "#6058a8",
    paper: "#c3c6ff",
  },
  {
    key: "bait",
    name: "BAIT",
    color: "#167ab4",
    paper: "#a1d9ff",
  },
  {
    key: "vait",
    name: "VAIT",
    color: "#167ab4",
    paper: "#a1d9ff",
  },
  {
    key: "rts",
    name: "RTS",
    color: "#008463",
    paper: "#9de9ba",
  },
  {
    key: "its",
    name: "ITS",
    color: "#008463",
    paper: "#9de9ba",
  },
] as const;
export type SourceKey = (typeof catalog)[number]["key"];

export function sourceFor(key: SourceKey) {
  return catalog.find((source) => source.key === key)!;
}

export function sourceName(source: (typeof catalog)[number], language: Language) {
  return source.key === "ai" && language === "de" ? "KI-VO" : source.name;
}

// The same question appears in the landing example and the editable search draft.
export const topics = [
  {
    key: "dora",
    x: 88,
    y: 128,
    curve: [101, 236, 133, 202, 234, 234],
    question: {
      en: "Who is responsible for ICT risk under DORA?",
      de: "Wer trägt nach DORA die Verantwortung für IKT-Risiken?",
    },
    answer: {
      en: "The financial entity’s management body has ultimate responsibility for managing ICT risk.",
      de: "Das Leitungsorgan des Finanzunternehmens trägt die Letztverantwortung für das Management von IKT-Risiken.",
    },
    quote: "“… bear the ultimate responsibility for managing the financial entity’s ICT risk …”",
    focus: "ultimate responsibility",
    lang: "en",
    cite: {
      en: "Article 5(2)(a)",
      de: "Art. 5 Abs. 2 Buchst. a",
    },
  },
  {
    key: "ai",
    x: 591,
    y: 99,
    curve: [529, 60, 510, 37, 412, 105],
    question: {
      en: "What does the AI Act mean by AI literacy?",
      de: "Was versteht die KI-Verordnung unter KI-Kompetenz?",
    },
    answer: {
      en: "AI literacy means being able to make informed decisions about using AI and recognise its benefits, risks and potential harms.",
      de: "KI-Kompetenz heißt, fundiert über den Einsatz von KI zu entscheiden und Chancen, Risiken und mögliche Schäden zu erkennen.",
    },
    quote: "“… to make an informed deployment of AI systems …”",
    focus: "informed deployment",
    lang: "en",
    cite: {
      en: "Article 3(56)",
      de: "Art. 3 Nr. 56",
    },
  },
  {
    key: "crr",
    x: 83,
    y: 326,
    curve: [134, 326, 163, 330, 208, 327],
    question: {
      en: "What counts as a bank’s own funds?",
      de: "Was zählt zu den Eigenmitteln einer Bank?",
    },
    answer: {
      en: "Under the CRR, a bank’s own funds are its Tier 1 capital plus its Tier 2 capital.",
      de: "Nach der CRR setzen sich die Eigenmittel einer Bank aus Kernkapital und Ergänzungskapital zusammen.",
    },
    quote: "“‘own funds’ means the sum of Tier 1 capital and Tier 2 capital”",
    focus: "Tier 1 capital and Tier 2 capital",
    lang: "en",
    cite: {
      en: "Article 4(1)(118)",
      de: "Art. 4 Abs. 1 Nr. 118",
    },
  },
  {
    key: "marisk",
    x: 602,
    y: 292,
    curve: [603, 367, 539, 325, 478, 361],
    question: {
      en: "Which arrangements go in the outsourcing register?",
      de: "Was gehört ins Auslagerungsregister?",
    },
    answer: {
      en: "The register covers all outsourcing arrangements. The bank must keep it up to date.",
      de: "Die Bank muss das Register aktuell halten und alle Auslagerungsvereinbarungen darin erfassen.",
    },
    quote: "„… ein aktuelles Auslagerungsregister mit Informationen über alle Auslagerungsvereinbarungen …“",
    focus: "alle Auslagerungsvereinbarungen",
    lang: "de",
    cite: {
      en: "AT 9, paragraph 14",
      de: "AT 9 Tz. 14",
    },
  },
  {
    key: "eba",
    x: 95,
    y: 515,
    curve: [103, 409, 176, 452, 242, 392],
    question: {
      en: "When does the EBA expect an exit strategy?",
      de: "Wann sieht die EBA eine Ausstiegsstrategie vor?",
    },
    answer: {
      en: "When a bank outsources a critical or important function, the EBA expects it to document an exit strategy.",
      de: "Wenn eine Bank kritische oder wichtige Funktionen auslagert, sollte sie laut EBA eine Ausstiegsstrategie dokumentieren.",
    },
    quote:
      "“Institutions and payment institutions should have a documented exit strategy when outsourcing critical or important functions …”",
    focus: "documented exit strategy",
    lang: "en",
    cite: {
      en: "Guidelines on outsourcing, paragraph 106",
      de: "Leitlinien zu Auslagerungen, Tz. 106",
    },
  },
  {
    key: "mica",
    x: 610,
    y: 535,
    curve: [580, 585, 555, 546, 485, 532],
    question: {
      en: "How often must token issuers update reserve information?",
      de: "Wie oft müssen Emittenten Angaben zur Reserve aktualisieren?",
    },
    answer: {
      en: "Issuers of asset-referenced tokens must update the value and composition of their reserves on their website at least once a month.",
      de: "Emittenten vermögenswertereferenzierter Token müssen Wert und Zusammensetzung ihrer Reserve auf der Website mindestens monatlich aktualisieren.",
    },
    quote: "“Such information shall be updated at least monthly.”",
    focus: "at least monthly",
    lang: "en",
    cite: {
      en: "Article 30(1)",
      de: "Art. 30 Abs. 1",
    },
  },
] as const;
