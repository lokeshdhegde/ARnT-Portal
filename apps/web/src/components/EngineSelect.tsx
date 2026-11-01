"use client";

import React, { useEffect, useState } from "react";
import { Cpu } from "lucide-react";
import { api } from "@/lib/api";
import { useSettings, ExtractionEngine, EXTRACTION_ENGINES } from "@/context/SettingsContext";

type EngineInfo = { available: boolean; label: string; model?: string; missing?: string };


export default function EngineSelect() {
  const { settings, updateSetting } = useSettings();
  const [engines, setEngines] = useState<Record<string, EngineInfo> | null>(null);

  useEffect(() => {
    api.getEngines().then(setEngines).catch(() => setEngines(null));
  }, []);

  const selected = engines?.[settings.extractionEngine];

  return (
    <div className="flex flex-wrap items-center justify-center gap-2 text-xs">
      <label htmlFor="engine" className="flex items-center gap-1.5 text-zinc-400 font-semibold">
        <Cpu className="w-3.5 h-3.5 text-yellow-400" />
        Extraction engine
      </label>
      <select
        id="engine"
        value={settings.extractionEngine}
        onChange={(e) => updateSetting("extractionEngine", e.target.value as ExtractionEngine)}
        className="px-3 py-1.5 rounded-xl bg-[var(--bg-raised)] border border-white/[0.12] text-white font-semibold focus:outline-none focus:border-yellow-400/50"
      >
        {EXTRACTION_ENGINES.map((key) => {
          const info = engines?.[key];
          const unavailable = info ? !info.available : key !== "rapidocr";
          return (
            <option key={key} value={key} disabled={unavailable}>
              {(info?.label || key) + (key === "rapidocr" ? " (default)" : "") + (info?.model ? ` – ${info.model}` : "") + (unavailable ? ` – needs ${info?.missing || "setup"}` : "")}
            </option>
          );
        })}
      </select>
      {selected && !selected.available && (
        <span className="text-rose-400">Not available: needs {selected.missing}. Restart the API after setting it up.</span>
      )}
    </div>
  );
}
