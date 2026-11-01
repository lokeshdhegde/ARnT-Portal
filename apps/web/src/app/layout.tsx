import type { Metadata } from "next";
import Navbar from "@/components/Navbar";
import AnnouncementBanner from "@/components/AnnouncementBanner";
import CinematicBackground from "@/components/CinematicBackground";
import { AuthProvider } from "@/context/AuthContext";
import { SettingsProvider } from "@/context/SettingsContext";
import { ToastProvider } from "@/context/ToastContext";
import { RecordsProvider } from "@/context/RecordsContext";
import "./globals.css";

export const metadata: Metadata = {
  title: "ARTPortal // Academic Credential Verification Platform",
  description: "Enterprise Academic Record & Transcript Protocol (ARTPortal) — Cryptographic integrity check, RapidOCR document reading, and decentralized registry audit.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className="dark" suppressHydrationWarning>
      <body className="min-h-screen flex flex-col antialiased text-zinc-100 relative">
        <AuthProvider>
          <SettingsProvider>
            <ToastProvider>
              <RecordsProvider>
                <CinematicBackground />
                <Navbar />
                <AnnouncementBanner />
                <main className="flex-1 max-w-7xl w-full mx-auto p-4 sm:p-6 lg:p-8">
                  {children}
                </main>
                <footer className="border-t border-white/[0.06] py-8 text-center text-xs text-zinc-500 space-y-2 mt-12 bg-black/40 ">
                  <div className="flex items-center justify-center gap-3 text-zinc-400 font-mono text-[11px] flex-wrap">
                    <span className="inline-flex items-center gap-1.5">
                      <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                      <span>Blockchain verification</span>
                    </span>
                    <span>•</span>
                    <span>Credential registry</span>
                    <span>•</span>
                    <span>Document verification</span>
                    <span>•</span>
                    <span>Issuer validation</span>
                  </div>
                  <p className="text-zinc-600 font-medium text-[11px]">
                    ARTPortal • Cryptographic Academic Credential Authentication Protocol • All Rights Reserved
                  </p>
                </footer>
              </RecordsProvider>
            </ToastProvider>
          </SettingsProvider>
        </AuthProvider>
      </body>
    </html>
  );
}
