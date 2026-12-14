import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "RegLens | Compliance Search",
  description: "Search financial regulations and check the original sources.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
