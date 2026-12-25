import { useLayoutEffect } from "react";
import type { Language } from "./sources";

// Next.js keeps the root layout when moving between the landing page and search.
export function useDocumentLanguage(language: Language) {
  useLayoutEffect(() => {
    const html = document.documentElement;
    const previous = html.lang;
    html.lang = language;
    return () => {
      html.lang = previous;
    };
  }, [language]);
}
