import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";

import Header from "@/components/Header";

import "./globals.css";

const geistSans = Geist({ variable: "--font-geist-sans", subsets: ["latin"] });
const geistMono = Geist_Mono({ variable: "--font-geist-mono", subsets: ["latin"] });

export const metadata: Metadata = {
  title: "TenderHunt — tenders in Ethiopia that fit your business",
  description: "Describe your business once; get public tenders that fit it on Telegram, each with the AI's reason.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}>
      <body className="flex min-h-full flex-col font-sans">
        <Header />
        <main className="flex flex-1 flex-col">{children}</main>
        <footer className="border-t border-slate-200 bg-white">
          <div className="mx-auto max-w-5xl px-4 py-4 text-xs text-slate-500 sm:px-6">
            Tenders from the World Bank&apos;s public procurement notices for Ethiopia; more sources to come. Always
            check the official notice before bidding.{" "}
            <a className="underline hover:text-slate-700" href="https://github.com/dani7514/tenderhunt">
              Source code
            </a>
          </div>
        </footer>
      </body>
    </html>
  );
}
