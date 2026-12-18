import Image from "next/image";
import type { CSSProperties } from "react";
import type { Language } from "../sources";
import type { libraryPages } from "./example";

export function Highlight({ text, phrase }: { text: string; phrase: string }) {
  const pos = text.indexOf(phrase);
  if (pos === -1) return text;
  return (
    <>
      {text.slice(0, pos)}
      <mark>{phrase}</mark>
      {text.slice(pos + phrase.length)}
    </>
  );
}

type Page = ReturnType<typeof libraryPages>[number];

export function PagePhoto({
  doc,
  language,
  className,
  style,
}: {
  doc: Page["doc"];
  language?: Language;
  className?: string;
  style?: CSSProperties;
}) {
  return (
    <Image
      src={doc === "eba" && language === "de" ? "/landing/eba-de.png" : "/landing/" + doc + ".png"}
      alt=""
      draggable={false}
      unoptimized
      width={doc === "eba" ? 1216 : 1217}
      height={1720}
      className={className}
      data-doc={doc}
      style={style}
    />
  );
}

export function Marks({ lines, className }: { lines: readonly (readonly number[])[]; className?: string }) {
  return lines.map(([x, y, w, h], i) => (
    <i
      key={i}
      className={className}
      style={{ left: x + "%", top: y + "%", width: w + "%", height: h + "%" }}
    />
  ));
}
