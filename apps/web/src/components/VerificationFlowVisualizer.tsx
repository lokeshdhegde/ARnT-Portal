"use client";

import React from "react";
import {
  UploadCloud,
  Cpu,
  FileSearch,
  Building2,
  ShieldCheck,
  CheckCircle2,
  AlertTriangle,
  XCircle,
} from "lucide-react";

interface VerificationFlowVisualizerProps {
  currentStep?: number; // 0: Idle, 1: Upload, 2: OCR, 3: Extraction, 4: Issuer, 5: Integrity, 6: Verified/Final
  verdict?: "VERIFIED" | "SUSPICIOUS" | "REVOKED" | "UNVERIFIED" | "NOT_FOUND" | string | null;
  activeData?: {
    filename?: string;
    studentName?: string;
    courseName?: string;
    platform?: string;
    docHash?: string;
  };
}

const VerificationFlowVisualizer = React.memo(function VerificationFlowVisualizer({
  currentStep = 0,
  verdict = null,
  activeData,
}: VerificationFlowVisualizerProps) {
  const steps = [
    {
      id: 1,
      name: "UPLOAD",
      desc: activeData?.filename || "Ingest document bytes",
      icon: UploadCloud,
    },
    {
      id: 2,
      name: "OCR",
      desc: "Text and layout reading",
      icon: Cpu,
    },
    {
      id: 3,
      name: "EXTRACTION",
      desc: activeData?.studentName || "Entity & credential parse",
      icon: FileSearch,
    },
    {
      id: 4,
      name: "ISSUER VERIFICATION",
      desc: activeData?.platform || "Authoritative platform handshake",
      icon: Building2,
    },
    {
      id: 5,
      name: "INTEGRITY CHECK",
      desc: activeData?.docHash ? `${activeData.docHash.slice(0, 10)}...` : "SHA-256 ledger audit",
      icon: ShieldCheck,
    },
    {
      id: 6,
      name: verdict ? verdict : "VERIFIED",
      desc: verdict ? `Verdict: ${verdict}` : "Cryptographic confirmation",
      icon:
        verdict === "REVOKED"
          ? XCircle
          : verdict === "SUSPICIOUS"
          ? AlertTriangle
          : CheckCircle2,
    },
  ];

  return (
    <div className="w-full p-5 sm:p-6 rounded-3xl bg-[var(--bg-surface)]/95  border border-white/[0.08] shadow-[0_20px_50px_rgba(0,0,0,0.8)] relative overflow-hidden">
      {/* Top subtle golden shimmer border */}
      <div className="absolute top-0 left-0 right-0 h-[1px] bg-gradient-to-r from-transparent via-yellow-400/50 to-transparent" />

      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 mb-6">
        <div>
          <div className="flex items-center gap-2">
            <span className="w-1.5 h-1.5 rounded-full bg-yellow-400 animate-pulse" />
            <span className="text-[10px] font-mono uppercase tracking-widest text-yellow-400 font-bold">
              Real-Time Verification Engine
            </span>
          </div>
          <p className="text-xs text-zinc-400 mt-0.5">
            Cryptographic document processing pipeline with multi-node validation.
          </p>
        </div>

        {currentStep > 0 && currentStep < 6 && (
          <span className="px-2.5 py-1 rounded-full bg-yellow-400/10 border border-yellow-400/30 text-yellow-400 font-mono text-[11px] font-bold animate-pulse">
            Processing Stage {currentStep} of 6
          </span>
        )}
      </div>

      {/* Nodes and Flow Connectors */}
      <div className="relative">
        <div className="grid grid-cols-2 md:grid-cols-6 gap-3 relative z-10">
          {steps.map((step, idx) => {
            const Icon = step.icon;
            const isCompleted = currentStep > step.id || (currentStep === 6 && step.id === 6);
            const isCurrent = currentStep === step.id;
            const isPending = currentStep < step.id;

            let borderStyle = "border-white/[0.06] bg-white/[0.02] text-zinc-500";
            let iconColor = "text-zinc-600";
            let glowBadge = "";

            if (isCompleted) {
              borderStyle = "border-emerald-500/40 bg-emerald-500/[0.06] text-white";
              iconColor = "text-emerald-400";
              glowBadge = "shadow-[0_0_20px_rgba(16,185,129,0.2)]";
            } else if (isCurrent) {
              borderStyle =
                "border-yellow-400/70 bg-yellow-400/[0.08] text-white shadow-[0_0_25px_rgba(250,204,21,0.25)] ring-1 ring-yellow-400/50";
              iconColor = "text-yellow-400";
            }

            // Special styling for final node verdict
            if (step.id === 6 && verdict) {
              if (verdict === "REVOKED") {
                borderStyle = "border-rose-500/60 bg-rose-500/[0.08] text-rose-300 shadow-[0_0_25px_rgba(244,63,94,0.3)]";
                iconColor = "text-rose-400";
              } else if (verdict === "SUSPICIOUS") {
                borderStyle = "border-amber-500/60 bg-amber-500/[0.08] text-amber-300 shadow-[0_0_25px_rgba(245,158,11,0.3)]";
                iconColor = "text-amber-400";
              }
            }

            return (
              <div
                key={step.id}
                className={`p-3.5 rounded-2xl border transition-all duration-300 relative flex flex-col justify-between ${borderStyle} ${glowBadge}`}
              >
                {/* Node indicator header */}
                <div className="flex items-center justify-between mb-2">
                  <span className="text-[9px] font-mono font-bold text-zinc-500">
                    0{step.id}
                  </span>
                  <div
                    className={`w-7 h-7 rounded-xl flex items-center justify-center transition-colors ${
                      isCurrent
                        ? "bg-yellow-400/20 text-yellow-300"
                        : isCompleted
                        ? "bg-emerald-500/20 text-emerald-300"
                        : "bg-white/[0.03] text-zinc-600"
                    }`}
                  >
                    <Icon className={`w-3.5 h-3.5 ${iconColor}`} />
                  </div>
                </div>

                {/* Node title & details */}
                <div>
                  <div className="text-[11px] font-mono font-extrabold tracking-tight truncate">
                    {step.name}
                  </div>
                  <p className="text-[10px] text-zinc-400 mt-0.5 line-clamp-1 leading-snug">
                    {step.desc}
                  </p>
                </div>

                {/* Step active pulse bar */}
                {isCurrent && (
                  <div className="absolute bottom-0 left-3 right-3 h-[2px] bg-gradient-to-r from-yellow-400 to-amber-500 animate-pulse rounded-full" />
                )}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
});

export default VerificationFlowVisualizer;
