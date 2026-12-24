import type { Metadata } from "next";
import { Inter, JetBrains_Mono } from "next/font/google";
import "./globals.css";
import { Providers } from "./providers";

const inter = Inter({ subsets: ["latin"], variable: "--font-inter" });
const mono = JetBrains_Mono({ subsets: ["latin"], variable: "--font-mono" });

export const metadata: Metadata = {
  title: "Krikbuzz Live — AI Cricket Match Centre",
  description:
    "Real-time cricket scores, ball-by-ball AI commentary, over predictions, fan chat, and grounded match Q&A.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${inter.variable} ${mono.variable}`}>
      <body className="font-sans min-h-screen bg-pitch-950">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
