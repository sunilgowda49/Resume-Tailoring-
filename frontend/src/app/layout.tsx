import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "TailorCV — AI Resume Tailoring Studio",
  description:
    "Anti-hallucination AI resume tailoring studio with hybrid semantic ATS scoring, word-level diff verification, and 1-page Typst/WeasyPrint PDF & DOCX export.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="font-sans antialiased">{children}</body>
    </html>
  );
}
