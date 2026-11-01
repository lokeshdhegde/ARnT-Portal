"use client";

import React from "react";
import { CheckCircle2, AlertTriangle, XCircle, HelpCircle, Sparkles } from "lucide-react";

interface StatusBadgeProps {
  status?: string;
  size?: "sm" | "md" | "lg";
  withPulse?: boolean;
  label?: string;
}

const StatusBadge = React.memo(function StatusBadge({
  status = "UNVERIFIED",
  size = "md",
  withPulse = false,
  label,
}: StatusBadgeProps) {
  const norm = status.toUpperCase();

  const isVerified = norm === "VERIFIED" || norm === "ISSUED";
  const isRevoked = norm === "REVOKED";
  const isSuspicious = norm === "SUSPICIOUS" || norm === "FLAGGED";
  const isAiExtracted = norm === "AI_EXTRACTED" || norm === "AI_ASSESSED";

  let bgClass = "bg-yellow-400/10 text-yellow-300 border-yellow-400/30";
  let pulseColor = "bg-yellow-400";
  let Icon = HelpCircle;

  if (isVerified) {
    bgClass = "bg-emerald-500/10 text-emerald-400 border-emerald-500/30 shadow-[0_0_15px_rgba(16,185,129,0.15)]";
    pulseColor = "bg-emerald-400";
    Icon = CheckCircle2;
  } else if (isRevoked) {
    bgClass = "bg-rose-500/10 text-rose-400 border-rose-500/30 shadow-[0_0_15px_rgba(244,63,94,0.15)]";
    pulseColor = "bg-rose-500";
    Icon = XCircle;
  } else if (isSuspicious) {
    bgClass = "bg-amber-500/10 text-amber-400 border-amber-500/30 shadow-[0_0_15px_rgba(245,158,11,0.15)]";
    pulseColor = "bg-amber-400";
    Icon = AlertTriangle;
  } else if (isAiExtracted) {
    bgClass = "bg-violet-500/15 text-violet-300 border-violet-500/30 shadow-[0_0_15px_rgba(139,92,246,0.2)]";
    pulseColor = "bg-violet-400";
    Icon = Sparkles;
  }

  const sizeClasses = {
    sm: "px-2 py-0.5 text-[10px] gap-1",
    md: "px-2.5 py-1 text-xs gap-1.5",
    lg: "px-3.5 py-1.5 text-sm gap-2",
  };

  const iconSizes = {
    sm: "w-3 h-3",
    md: "w-3.5 h-3.5",
    lg: "w-4 h-4",
  };

  return (
    <span
      className={`inline-flex items-center rounded-full font-mono font-bold uppercase tracking-wider border  transition-all ${bgClass} ${sizeClasses[size]}`}
    >
      {withPulse && (
        <span className="relative flex h-2 w-2 mr-0.5">
          <span
            className={`animate-ping absolute inline-flex h-full w-full rounded-full opacity-75 ${pulseColor}`}
          />
          <span className={`relative inline-flex rounded-full h-2 w-2 ${pulseColor}`} />
        </span>
      )}
      <Icon className={iconSizes[size]} />
      <span>{label || norm}</span>
    </span>
  );
});

export default StatusBadge;
