import type { Metadata } from "next";
import { Mukta, Rozha_One } from "next/font/google";
import type { ReactNode } from "react";
import "./globals.css";

// Both typefaces are drawn for Hindi and English.
const mukta = Mukta({ subsets: ["latin", "latin-ext", "devanagari"], weight: ["400", "600"], variable: "--font-mukta" });
const rozha = Rozha_One({ subsets: ["latin", "latin-ext", "devanagari"], weight: "400", variable: "--font-rozha" });

export const metadata: Metadata = {
  title: "PramaanPage: answers with the page they came from",
  description: "Ask Indian financial documents a question and see the page behind every answer.",
};

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className={`${mukta.variable} ${rozha.variable}`}>
      <body className="bg-white font-sans text-ink antialiased">{children}</body>
    </html>
  );
}
