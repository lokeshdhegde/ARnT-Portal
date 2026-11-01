"use client";

import React, { createContext, useContext, useState, useEffect } from "react";

export const EXTRACTION_ENGINES = ["rapidocr", "tesseract"] as const;
export type ExtractionEngine = (typeof EXTRACTION_ENGINES)[number];

export const BACKGROUND_SCENES = [
  { id: "particles", label: "Constellation", desc: "Your original drifting particles" },
  { id: "orbit", label: "Orbital", desc: "A slow, three-dimensional wire sphere" },
  { id: "aurora", label: "Silk Aurora", desc: "Soft ribbons of ambient light" },
  { id: "perspective", label: "Infinite Grid", desc: "A quiet, receding 3D horizon" },
  { id: "eclipse", label: "Golden Eclipse", desc: "A fine halo with a warm horizon glow" },
  { id: "contours", label: "Dune Lines", desc: "Slow, sculpted curves in brushed gold" },
  { id: "prism", label: "Obsidian Prism", desc: "Floating, architectural glass facets" },
  { id: "starlight", label: "Gilded Starlight", desc: "A quiet field of softly breathing stars" },
] as const;

export interface UserSettings {
  theme: "obsidian";
  headlineText: string;
  headlineAccent: string;
  headlineSize: number;
  bannerEnabled: boolean;
  bannerText: string;
  background: typeof BACKGROUND_SCENES[number]["id"];
  animations: boolean;
  compactRecords: boolean;
  autoRefreshInterval: number; // 0, 15, 30, 60 seconds
  deleteConfirmation: boolean;
  notifications: boolean;
  soundEffects: boolean;
  showHashPreviews: boolean;
  developerMode: boolean;
  extractionEngine: ExtractionEngine; // Reads certificate fields: RapidOCR (default) or Tesseract
  autoVerify: boolean;
  multiPdfUpload: boolean;
  freshCertificateChecks: boolean;
  showVerificationEvidence: boolean;
  compactMode: boolean;
  reducedMotion: boolean;
}

const DEFAULT_SETTINGS: UserSettings = {
  theme: "obsidian",
  headlineText: "Trust,",
  headlineAccent: "verified.",
  headlineSize: 72,
  bannerEnabled: false,
  bannerText: "",
  background: "particles",
  animations: true,
  compactRecords: false,
  autoRefreshInterval: 30,
  deleteConfirmation: true,
  notifications: true,
  soundEffects: false,
  showHashPreviews: true,
  developerMode: false,
  extractionEngine: "rapidocr",
  autoVerify: true,
  multiPdfUpload: false,
  freshCertificateChecks: false,
  showVerificationEvidence: true,
  compactMode: false,
  reducedMotion: false,
};

interface SettingsContextType {
  settings: UserSettings;
  updateSetting: <K extends keyof UserSettings>(key: K, value: UserSettings[K]) => void;
  resetSettings: () => void;
}

const SettingsContext = createContext<SettingsContextType | undefined>(undefined);

export function SettingsProvider({ children }: { children: React.ReactNode }) {
  const [settings, setSettings] = useState<UserSettings>(DEFAULT_SETTINGS);
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    try {
      const stored = localStorage.getItem("artportal_user_settings");
      if (stored) {
        const parsed = JSON.parse(stored);
        // A value saved by an older version (e.g. "ocr") falls back to the default engine
        if (!EXTRACTION_ENGINES.includes(parsed.extractionEngine)) delete parsed.extractionEngine;
        parsed.theme = "obsidian";
        for (const key of ["headlineText", "headlineAccent", "bannerText"]) {
          if (typeof parsed[key] !== "string") delete parsed[key];
          else parsed[key] = parsed[key].slice(0, key === "bannerText" ? 200 : 80);
        }
        if (typeof parsed.headlineSize !== "number" || !Number.isFinite(parsed.headlineSize)) delete parsed.headlineSize;
        else parsed.headlineSize = Math.min(96, Math.max(32, parsed.headlineSize));
        if (typeof parsed.bannerEnabled !== "boolean") delete parsed.bannerEnabled;
        for (const key of ["multiPdfUpload", "freshCertificateChecks"]) {
          if (typeof parsed[key] !== "boolean") delete parsed[key];
        }
        if (!BACKGROUND_SCENES.some(scene => scene.id === parsed.background)) delete parsed.background;
        setSettings({ ...DEFAULT_SETTINGS, ...parsed });
      }
    } catch (e) {
      console.warn("Failed to load settings from localStorage:", e);
    }
    setMounted(true);
  }, []);

  const updateSetting = <K extends keyof UserSettings>(key: K, value: UserSettings[K]) => {
    setSettings((prev) => {
      const updated = { ...prev, [key]: value };
      try {
        localStorage.setItem("artportal_user_settings", JSON.stringify(updated));
      } catch (e) {
        console.warn("Failed to save settings to localStorage:", e);
      }
      return updated;
    });
  };

  const resetSettings = () => {
    setSettings(DEFAULT_SETTINGS);
    try {
      localStorage.setItem("artportal_user_settings", JSON.stringify(DEFAULT_SETTINGS));
    } catch (e) {
      console.warn("Failed to reset settings in localStorage:", e);
    }
  };

  // Apply theme and animation class to document
  useEffect(() => {
    if (!mounted) return;
    const root = document.documentElement;

    // Apply Theme
    root.classList.remove("theme-obsidian", "theme-midnight", "theme-carbon");
    root.classList.add(`theme-${settings.theme}`);

    // Apply Animations toggle
    if (!settings.animations || settings.reducedMotion) {
      root.classList.add("reduce-motion");
    } else {
      root.classList.remove("reduce-motion");
    }
  }, [settings, mounted]);

  return (
    <SettingsContext.Provider value={{ settings, updateSetting, resetSettings }}>
      {children}
    </SettingsContext.Provider>
  );
}

export function useSettings() {
  const context = useContext(SettingsContext);
  if (!context) {
    throw new Error("useSettings must be used within a SettingsProvider");
  }
  return context;
}
