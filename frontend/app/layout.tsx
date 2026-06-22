import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./globals.css";

export const metadata: Metadata = {
  title: "RepoRace — does this repo ship?",
  description: "Two AI agents debate whether your code is production-ready.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body className="bg-bg text-text-primary font-sans antialiased">{children}</body>
    </html>
  );
}