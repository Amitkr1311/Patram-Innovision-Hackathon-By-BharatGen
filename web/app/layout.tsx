import type { Metadata } from "next";
import { Mukta } from "next/font/google";
import type { ReactNode } from "react";
import "./globals.css";

// One typeface drawn for both Hindi and English.
const mukta = Mukta({ subsets: ["latin", "latin-ext", "devanagari"], weight: ["400", "600"], variable: "--font-mukta" });

export const metadata: Metadata = {
  title: "Page Proof: answers with the page they came from",
  description: "Ask Indian financial documents a question and see the page behind every answer.",
};

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className={mukta.variable}>
      <body className="bg-paper font-sans text-ink antialiased">{children}</body>
    </html>
  );
}
