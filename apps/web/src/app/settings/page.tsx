"use client";

import React, { useState } from "react";
import {
  Settings as SettingsIcon,
  Palette,
  Bell,
  Shield,
  Eye,
  Info,
  RotateCcw,
  Check,
  Sliders,
  Moon,
  Laptop,
  CheckCircle2,
  Lock,
  AlertTriangle,
  XCircle,
  ExternalLink,
} from "lucide-react";
import { useSettings, UserSettings, BACKGROUND_SCENES } from "@/context/SettingsContext";
import { useToast } from "@/context/ToastContext";
import EngineSelect from "@/components/EngineSelect";

export default function SettingsPage() {
  const { settings, updateSetting, resetSettings } = useSettings();
  const { showToast } = useToast();
  const [activeSection, setActiveSection] = useState<
    "general" | "appearance" | "notifications" | "verification" | "privacy" | "about"
  >("general");

  const handleReset = () => {
    resetSettings();
    showToast("Settings Reset", "All preferences have been restored to defaults.", "info");
  };

  const sections = [
    { id: "general", label: "General", icon: Sliders },
    { id: "appearance", label: "Appearance", icon: Palette },
    { id: "notifications", label: "Notifications", icon: Bell },
    { id: "verification", label: "Verification Engine", icon: Shield },
    { id: "privacy", label: "Privacy & Ledger", icon: Eye },
    { id: "about", label: "About ARTPortal", icon: Info },
  ];

  return (
    <div className="space-y-8 py-4 max-w-5xl mx-auto">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-white/[0.08] pb-6">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <span className="w-2 h-2 rounded-full bg-yellow-400" />
            <span className="text-[10px] font-mono uppercase tracking-wider text-yellow-400 font-bold">
              Preferences & Configuration
            </span>
          </div>
          <h1 className="text-3xl sm:text-4xl font-extrabold text-white tracking-tight">
            Portal Settings
          </h1>
          <p className="text-xs sm:text-sm text-zinc-400 mt-1">
            Customize visual themes, motion effects, notification thresholds, and engine parameters.
          </p>
        </div>

        <button
          onClick={handleReset}
          className="flex items-center gap-2 px-4 py-2.5 rounded-xl bg-white/[0.04] hover:bg-rose-500/10 border border-white/[0.08] hover:border-rose-500/30 text-zinc-300 hover:text-rose-400 text-xs font-semibold self-start sm:self-center transition-all"
        >
          <RotateCcw className="w-3.5 h-3.5" />
          <span>Reset Settings</span>
        </button>
      </div>

      {/* Settings Layout */}
      <div className="grid grid-cols-1 md:grid-cols-12 gap-8">
        {/* Navigation Sidebar */}
        <div className="md:col-span-4 space-y-1.5">
          <div className="p-2 rounded-2xl bg-[var(--bg-raised)]/95  border border-white/[0.08] space-y-1">
            {sections.map((sec) => {
              const Icon = sec.icon;
              const isActive = activeSection === sec.id;
              return (
                <button
                  key={sec.id}
                  onClick={() => setActiveSection(sec.id as any)}
                  className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-xs font-semibold transition-all text-left ${
                    isActive
                      ? "bg-yellow-400 text-black shadow-md shadow-yellow-500/20 font-bold"
                      : "text-zinc-400 hover:text-white hover:bg-white/[0.04]"
                  }`}
                >
                  <Icon className={`w-4 h-4 ${isActive ? "text-black" : "text-zinc-500"}`} />
                  <span>{sec.label}</span>
                </button>
              );
            })}
          </div>
        </div>

        {/* Content Pane */}
        <div className="md:col-span-8 p-6 sm:p-8 rounded-3xl bg-[var(--bg-raised)]/95  border border-white/[0.08] space-y-8 shadow-2xl">
          {/* General Section */}
          {activeSection === "general" && (
            <div className="space-y-6">
              <div>
                <h3 className="text-lg font-bold text-white">General Preferences</h3>
                <p className="text-xs text-zinc-400 mt-1">Configure layout density and automatic sync.</p>
              </div>

              <div className="space-y-4 divide-y divide-white/[0.06]">
                {/* Compact Records Toggle */}
                <div className="pt-4 flex items-center justify-between gap-4">
                  <div>
                    <span className="text-sm font-semibold text-white block">Compact Records Density</span>
                    <span className="text-xs text-zinc-400">
                      Reduces vertical padding in the database table to display more rows.
                    </span>
                  </div>
                  <button
                    onClick={() => updateSetting("compactRecords", !settings.compactRecords)}
                    className={`w-12 h-6 rounded-full transition-colors p-1 relative ${
                      settings.compactRecords ? "bg-yellow-400" : "bg-white/[0.1]"
                    }`}
                  >
                    <div
                      className={`w-4 h-4 rounded-full bg-black transition-transform ${
                        settings.compactRecords ? "translate-x-6" : "translate-x-0"
                      }`}
                    />
                  </button>
                </div>

                {/* Auto Refresh Interval */}
                <div className="pt-4 flex items-center justify-between gap-4">
                  <div>
                    <span className="text-sm font-semibold text-white block">Auto-Sync Interval</span>
                    <span className="text-xs text-zinc-400">
                      Refreshes credential records automatically.
                    </span>
                  </div>
                  <select
                    value={settings.autoRefreshInterval}
                    onChange={(e) => updateSetting("autoRefreshInterval", Number(e.target.value))}
                    className="bg-[var(--bg-surface)] border border-white/[0.1] text-white rounded-xl px-3 py-1.5 text-xs font-mono focus:outline-none focus:border-yellow-400 cursor-pointer"
                  >
                    <option value={0}>Manual (Off)</option>
                    <option value={15}>Every 15s</option>
                    <option value={30}>Every 30s (Default)</option>
                    <option value={60}>Every 60s</option>
                  </select>
                </div>

                {/* Delete Confirmation */}
                <div className="pt-4 flex items-center justify-between gap-4">
                  <div>
                    <span className="text-sm font-semibold text-white block">Delete Confirmation Prompt</span>
                    <span className="text-xs text-zinc-400">
                      Always require confirmation modal before permanently deleting credentials.
                    </span>
                  </div>
                  <button
                    onClick={() => updateSetting("deleteConfirmation", !settings.deleteConfirmation)}
                    className={`w-12 h-6 rounded-full transition-colors p-1 relative ${
                      settings.deleteConfirmation ? "bg-yellow-400" : "bg-white/[0.1]"
                    }`}
                  >
                    <div
                      className={`w-4 h-4 rounded-full bg-black transition-transform ${
                        settings.deleteConfirmation ? "translate-x-6" : "translate-x-0"
                      }`}
                    />
                  </button>
                </div>
              </div>
            </div>
          )}

          {/* Appearance Section */}
          {activeSection === "appearance" && (
            <div className="space-y-6">
              <div>
                <h3 className="text-lg font-bold text-white">Appearance & Visual Effects</h3>
                <p className="text-xs text-zinc-400 mt-1">
                  Adjust visual styling, color scheme, and micro-interactions.
                </p>
              </div>

              <div className="space-y-6">
                <div className="rounded-2xl border border-yellow-400/25 bg-yellow-400/5 p-4 flex items-center gap-3">
                  <span className="w-8 h-8 rounded-full bg-gradient-to-br from-yellow-200 to-yellow-600" />
                  <div><p className="text-sm font-bold text-white">Obsidian Gold</p><p className="text-xs text-zinc-400">Default portal appearance</p></div>
                </div>

                <fieldset className="space-y-4">
                  <legend className="text-xs font-mono uppercase text-zinc-400 font-bold mb-3">Home page headline</legend>
                  <div className="grid sm:grid-cols-2 gap-3">
                    <label className="text-xs text-zinc-400 space-y-2 block">Main text
                      <input value={settings.headlineText} maxLength={80} onChange={e => updateSetting("headlineText", e.target.value)} placeholder="Trust," className="block w-full rounded-xl bg-[var(--bg-surface)] border border-white/10 px-3 py-2.5 text-white focus:outline-none focus:border-yellow-400" />
                    </label>
                    <label className="text-xs text-zinc-400 space-y-2 block">Gold text
                      <input value={settings.headlineAccent} maxLength={80} onChange={e => updateSetting("headlineAccent", e.target.value)} placeholder="verified." className="block w-full rounded-xl bg-[var(--bg-surface)] border border-white/10 px-3 py-2.5 text-white focus:outline-none focus:border-yellow-400" />
                    </label>
                  </div>
                  <label className="block text-xs text-zinc-400">Headline font size <span className="text-yellow-400 font-mono">{settings.headlineSize}px</span>
                    <input type="range" min={32} max={96} step={2} value={settings.headlineSize} onChange={e => updateSetting("headlineSize", Number(e.target.value))} className="block w-full mt-3 accent-yellow-400" />
                  </label>
                  <div className="rounded-xl border border-white/10 bg-[var(--bg-surface)] p-5 text-center overflow-hidden" aria-label="Headline preview">
                    <p className="font-extrabold tracking-tight break-words" style={{fontSize: `clamp(24px, 4vw, ${Math.round(settings.headlineSize * .6)}px)`}}>{settings.headlineText || (!settings.headlineAccent ? "Trust," : "")} <span className="shimmer-gold-text">{settings.headlineAccent || (!settings.headlineText ? "verified." : "")}</span></p>
                  </div>
                  <button type="button" onClick={() => { updateSetting("headlineText", "Trust,"); updateSetting("headlineAccent", "verified."); updateSetting("headlineSize", 72); }} className="text-xs text-yellow-400 hover:underline">Restore “Trust, verified.” and default size</button>
                </fieldset>

                <fieldset className="space-y-3 border-t border-white/10 pt-5">
                  <legend className="text-xs font-mono uppercase text-zinc-400 font-bold">Optional flowing banner</legend>
                  <label className="flex items-center gap-3 text-sm text-white cursor-pointer"><input type="checkbox" checked={settings.bannerEnabled} onChange={e => updateSetting("bannerEnabled", e.target.checked)} className="accent-yellow-400 w-4 h-4" />Show announcement banner</label>
                  <label className="block text-xs text-zinc-400">Banner text
                    <input value={settings.bannerText} maxLength={200} onChange={e => updateSetting("bannerText", e.target.value)} placeholder="Your announcement…" className="block w-full mt-2 rounded-xl bg-[var(--bg-surface)] border border-white/10 px-3 py-2.5 text-white focus:outline-none focus:border-yellow-400" />
                  </label>
                  <p className="text-[11px] text-zinc-500">Appears below navigation when enabled and text is entered. Hover to pause. Preferences are saved in this browser.</p>
                </fieldset>

                <fieldset>
                  <legend className="block text-xs font-mono uppercase text-zinc-400 mb-1 font-bold">Background scene</legend>
                  <p className="text-xs text-zinc-400 mb-4">A little atmosphere. Changes apply instantly across the portal.</p>
                  <div className="grid grid-cols-2 gap-3">
                    {BACKGROUND_SCENES.map(scene => <button key={scene.id} type="button" aria-pressed={settings.background === scene.id}
                      onClick={() => updateSetting("background", scene.id as UserSettings["background"])}
                      className={`p-3 rounded-2xl border text-left transition-colors ${settings.background === scene.id ? "border-yellow-400 bg-yellow-400/10" : "border-white/10 hover:bg-white/5"}`}>
                      <div className={`scene-preview scene-preview-${scene.id}`} aria-hidden="true"><span /><span /><span /></div>
                      <div className="flex justify-between items-center gap-2 mt-3"><span className="text-xs font-bold text-white">{scene.label}</span>{settings.background === scene.id && <CheckCircle2 className="w-4 h-4 text-yellow-400" />}</div>
                      <p className="text-[11px] text-zinc-400 mt-1">{scene.desc}</p>
                    </button>)}
                  </div>
                </fieldset>

                {/* Micro-Animations Toggle */}
                <div className="pt-4 border-t border-white/[0.06] flex items-center justify-between gap-4">
                  <div>
                    <span className="text-sm font-semibold text-white block">Micro-Animations & Shimmers</span>
                    <span className="text-xs text-zinc-400">
                      Enable smooth physics, holographic card sheens, and canvas particles.
                    </span>
                  </div>
                  <button
                    role="switch"
                    aria-label="Micro-Animations & Shimmers"
                    aria-checked={settings.animations}
                    onClick={() => updateSetting("animations", !settings.animations)}
                    className={`w-12 h-6 rounded-full transition-colors p-1 relative ${
                      settings.animations ? "bg-yellow-400" : "bg-white/[0.1]"
                    }`}
                  >
                    <div
                      className={`w-4 h-4 rounded-full bg-black transition-transform ${
                        settings.animations ? "translate-x-6" : "translate-x-0"
                      }`}
                    />
                  </button>
                </div>

              </div>
            </div>
          )}

          {/* Notifications Section */}
          {activeSection === "notifications" && (
            <div className="space-y-6">
              <div>
                <h3 className="text-lg font-bold text-white">Notification Banners</h3>
                <p className="text-xs text-zinc-400 mt-1">Control toast alerts and status notifications.</p>
              </div>

              <div className="space-y-4 divide-y divide-white/[0.06]">
                <div className="pt-4 flex items-center justify-between gap-4">
                  <div>
                    <span className="text-sm font-semibold text-white block">In-App Floating Toasts</span>
                    <span className="text-xs text-zinc-400">
                      Show instant confirmation banners when copying, verifying, or modifying records.
                    </span>
                  </div>
                  <button
                    onClick={() => updateSetting("notifications", !settings.notifications)}
                    className={`w-12 h-6 rounded-full transition-colors p-1 relative ${
                      settings.notifications ? "bg-yellow-400" : "bg-white/[0.1]"
                    }`}
                  >
                    <div
                      className={`w-4 h-4 rounded-full bg-black transition-transform ${
                        settings.notifications ? "translate-x-6" : "translate-x-0"
                      }`}
                    />
                  </button>
                </div>
              </div>
            </div>
          )}

          {/* Verification Section */}
          {activeSection === "verification" && (
            <div className="space-y-6">
              <div>
                <h3 className="text-lg font-bold text-white">Verification Engine Parameters</h3>
                <p className="text-xs text-zinc-400 mt-1">
                  Manage PDF uploads, repeat verification and document readers.
                </p>
              </div>

              <div className="rounded-2xl border border-white/10 p-4">
                <EngineSelect />
              </div>

              <div className="space-y-3">
                {[
                  { key: "multiPdfUpload" as const, title: "Upload multiple PDFs", detail: "Select up to 20 PDFs together. They are verified sequentially, with a separate result for every file." },
                  { key: "freshCertificateChecks" as const, title: "Fresh check for previously verified uploads", detail: "Repeat OCR and issuer verification instead of reusing an earlier verified upload result. Existing records are updated without duplicate certificates. Institution-issued originals still use their authoritative hash and revocation checks." },
                ].map(option => <label key={option.key} className="flex items-start gap-3 p-4 rounded-2xl border border-white/10 cursor-pointer">
                  <input type="checkbox" checked={settings[option.key]} onChange={e => updateSetting(option.key, e.target.checked)} className="accent-yellow-400 mt-1 w-4 h-4 shrink-0" />
                  <span><span className="block text-sm font-semibold text-white">{option.title}</span><span className="block text-xs text-zinc-400 mt-1">{option.detail}</span></span>
                </label>)}
              </div>

              <div className="space-y-4 text-xs font-mono">
                <div className="p-4 rounded-2xl bg-[var(--bg-surface)] border border-white/[0.08] space-y-2.5">
                  <div className="flex justify-between">
                    <span className="text-zinc-500">DEFAULT OCR ENGINE</span>
                    <span className="text-white font-bold">RapidOCR (PP-OCR on ONNX Runtime)</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-zinc-500">HASHING ALGORITHM</span>
                    <span className="text-yellow-400 font-bold">SHA-256 Deterministic Digest</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-zinc-500">CONSENSUS NETWORK</span>
                    <span className="text-emerald-400 font-bold">Ethereum Smart Contract (in the API)</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-zinc-500">DOM SCRAPING TIMEOUT</span>
                    <span className="text-zinc-300">5000 ms</span>
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* Privacy & Ledger Section */}
          {activeSection === "privacy" && (
            <div className="space-y-6">
              <div>
                <h3 className="text-lg font-bold text-white">Privacy & Cryptographic Security</h3>
                <p className="text-xs text-zinc-400 mt-1">
                  How ARTPortal securely protects credential fingerprints and zero-knowledge proofs.
                </p>
              </div>

              <div className="space-y-4 text-xs">
                <div className="p-4 rounded-2xl bg-[var(--bg-surface)] border border-white/[0.08] space-y-2">
                  <span className="font-bold text-white block">Deterministic One-Way Hashing</span>
                  <p className="text-zinc-400 text-xs">
                    Certificates are fingerprinted with SHA-256 digests. Raw personal data is never written onto public immutable blockchain state.
                  </p>
                </div>

                <div className="p-4 rounded-2xl bg-[var(--bg-surface)] border border-white/[0.08] space-y-2">
                  <span className="font-bold text-white block">Role-Based Authorization</span>
                  <p className="text-zinc-400 text-xs">
                    Certificates are validated before they are added to the registry.
                  </p>
                </div>
              </div>
            </div>
          )}

          {/* About Section */}
          {activeSection === "about" && (
            <div className="space-y-6">
              <div>
                <h3 className="text-lg font-bold text-white">About ARTPortal</h3>
                <p className="text-xs text-zinc-400 mt-1">
                  Academic Record & Transcript Protocol (ARTPortal) Architecture v3.5
                </p>
              </div>

              <div className="p-5 rounded-2xl bg-[var(--bg-surface)] border border-white/[0.08] space-y-3 text-xs font-mono">
                <div className="flex justify-between">
                  <span className="text-zinc-500">PLATFORM VERSION</span>
                  <span className="text-yellow-400 font-bold">ARTPortal v3.5 Commercial</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-zinc-500">CORE FRAMEWORK</span>
                  <span className="text-white">Next.js 16 + React 19 + FastAPI</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-zinc-500">SMART CONTRACT LEDGER</span>
                  <span className="text-white">Ethereum</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-zinc-500">DATABASE</span>
                  <span className="text-white">Credential registry</span>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
