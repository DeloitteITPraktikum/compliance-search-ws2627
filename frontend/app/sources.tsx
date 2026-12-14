export const topics = [
  {
    key: "dora",
    name: "DORA",
    x: 88,
    y: 112,
    color: "#008463",
    paper: "#9de9ba",
    label: { en: "Digital operational resilience", de: "Digitale operationale Resilienz" },
    question: {
      en: "Who is responsible for ICT risk under DORA?",
      de: "Wer trägt die Verantwortung für IKT-Risiken nach DORA?",
    },
  },
  {
    key: "marisk",
    name: "MaRisk",
    x: 606,
    y: 248,
    color: "#167ab4",
    paper: "#a1d9ff",
    label: { en: "Risk management", de: "Risikomanagement" },
    question: {
      en: "What belongs in the MaRisk outsourcing register?",
      de: "Was gehört laut MaRisk ins Auslagerungsregister?",
    },
  },
  {
    key: "eba",
    name: "EBA",
    x: 95,
    y: 515,
    color: "#7754b2",
    paper: "#d1bcff",
    label: { en: "Outsourcing guidelines", de: "Leitlinien zu Auslagerungen" },
    question: {
      en: "When does the EBA expect an exit strategy?",
      de: "Wann sieht die EBA eine Ausstiegsstrategie vor?",
    },
  },
];

export function FileIcon({ color = "#008463", paper = "#9de9ba" }: { color?: string; paper?: string }) {
  return (
    <svg
      className="file"
      aria-hidden="true"
      fill="none"
      viewBox="0 0 24 28"
      stroke={color}
      strokeLinejoin="round"
      strokeWidth="1.45"
    >
      <path fill={paper} d="M3 1.8h11.5l6.5 6.5V26H3z" />
      <path d="M14.4 1.8v6.6H21M6.5 12h11M6.5 16h11M6.5 20h7.5" />
    </svg>
  );
}
