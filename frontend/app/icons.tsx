import { sourceFor, type SourceKey } from "./sources";

export function SearchArrow() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" aria-hidden="true">
      <path d="M5 19 18.5 5.5M5 5.5h13.5V19" />
    </svg>
  );
}

export function RegLensIcon({ size }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 34 34" fill="none" aria-hidden="true">
      <rect width="34" height="34" rx="9" fill="#103f33" />
      <circle cx="15" cy="14.8" r="8" stroke="#adf157" strokeWidth="2.45" />
      <path d="m21 20.8 6.1 6" stroke="#adf157" strokeWidth="2.7" strokeLinecap="round" />
      <path d="M12 12.5h6M12 16.7h4" stroke="#f3fff0" strokeWidth="1.75" strokeLinecap="round" />
    </svg>
  );
}

export function FileIcon({ doc }: { doc?: SourceKey }) {
  const { color, paper } = doc ? sourceFor(doc) : { color: "#008463", paper: "#9de9ba" };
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
