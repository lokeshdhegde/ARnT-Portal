"use client";

import React, { useState } from "react";
import Link from "next/link";
import {
  Award,
  Globe,
  Copy,
  Check,
  RefreshCw,
  ExternalLink,
  ArrowUpRight,
  ShieldCheck,
  FileText,
  Calendar,
  Lock,
} from "lucide-react";
import { DBRecord } from "@/lib/api";
import StatusBadge from "./StatusBadge";
import InstitutionAssignment from "./InstitutionAssignment";
import { useToast } from "@/context/ToastContext";

interface CredentialCardProps {
  record: DBRecord;
  onVerifyAgain?: (record: DBRecord) => void;
  isReverifying?: boolean;
}

const CredentialCard = React.memo(function CredentialCard({
  record,
  onVerifyAgain,
  isReverifying = false,
}: CredentialCardProps) {
  const { showToast } = useToast();
  const [copiedId, setCopiedId] = useState(false);
  const [copiedHash, setCopiedHash] = useState(false);

  const copyToClipboard = (text: string, type: "id" | "hash") => {
    if (typeof navigator !== "undefined" && navigator.clipboard) {
      navigator.clipboard.writeText(text);
      if (type === "id") {
        setCopiedId(true);
        setTimeout(() => setCopiedId(false), 2000);
        showToast("Credential ID Copied", text, "success");
      } else {
        setCopiedHash(true);
        setTimeout(() => setCopiedHash(false), 2000);
        showToast("SHA-256 Hash Copied", text, "success");
      }
    }
  };

  const studentName = record.student_name || "Academic Candidate";
  const courseName = record.course_name || "Conferred Academic Degree";
  const certId = record.cert_id || record._id || "ID-UNSPECIFIED";
  const institution = record.institution_name || record.platform || "Accredited University";
  const platform = record.platform || (record.certificate_type === "FirstParty" ? "University" : "Verified Issuer");
  const issueDate = record.issue_date || "Recorded on Ledger";
  const status = record.is_revoked || record.status === "REVOKED" ? "REVOKED" : record.status || "UNVERIFIED";

  // Use only real backend-provided verification URL (Section 16: DO NOT GUESS OR INVENT URLS!)
  const realVerificationUrl = record.verification_link_opened || record.verification_url;

  return (
    <div className="group relative rounded-3xl p-6 sm:p-7 bg-[var(--bg-raised)]/95  border border-white/[0.08] hover:border-yellow-400/40 transition-all duration-300 shadow-[0_20px_50px_rgba(0,0,0,0.8)] hover:shadow-[0_25px_60px_rgba(250,204,21,0.12)] hover:-translate-y-1 flex flex-col justify-between overflow-hidden">
      {/* Subtle ambient gradient highlight */}
      <div className="absolute inset-0 bg-gradient-to-tr from-transparent via-yellow-400/[0.02] to-transparent opacity-0 group-hover:opacity-100 transition-opacity duration-500 pointer-events-none" />

      <div className="relative z-10 mb-3 empty:hidden"><InstitutionAssignment record={record} />{record.institution_assignments?.map(item => <p key={item.institution_id} className="text-xs text-yellow-400/80 mt-2">{item.institution_name}</p>)}</div>
      {/* Top Header */}
      <div className="space-y-4 relative z-10">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-2 flex-wrap">
            <span className="px-2.5 py-0.5 rounded-full bg-white/[0.04] border border-white/[0.08] text-[10px] font-mono text-zinc-400 uppercase tracking-wider">
              {platform}
            </span>
            {record.grade && (
              <span className="px-2 py-0.5 rounded-full bg-yellow-400/10 text-yellow-300 text-[10px] font-mono font-bold">
                {record.grade}
              </span>
            )}
          </div>
          <StatusBadge status={status} size="sm" withPulse={status === "VERIFIED"} />
        </div>

        <div>
          <h3 className="text-base sm:text-lg font-extrabold text-white leading-snug group-hover:text-yellow-400/90 transition-colors">
            {courseName}
          </h3>
          <p className="text-xs text-zinc-400 font-medium mt-1 flex items-center gap-1.5">
            <Globe className="w-3.5 h-3.5 text-yellow-500" />
            <span>{institution}</span>
          </p>
        </div>

        <div className="pt-3 border-t border-white/[0.06] space-y-0.5">
          <span className="text-[10px] font-mono uppercase text-zinc-500 block">Candidate / Conferred To</span>
          <p className="text-sm font-bold text-white tracking-wide">{studentName}</p>
        </div>
      </div>

      {/* Metadata Matrix */}
      <div className="pt-4 border-t border-white/[0.06] mt-4 space-y-2 text-xs font-mono relative z-10">
        <div className="flex items-center justify-between text-[11px]">
          <span className="text-zinc-500">ID REFERENCE</span>
          <div className="flex items-center gap-1.5 font-bold text-zinc-300">
            <span className="truncate max-w-[140px]">{certId}</span>
            <button
              onClick={() => copyToClipboard(certId, "id")}
              className="text-zinc-500 hover:text-yellow-400 transition-colors p-0.5"
              title="Copy ID"
            >
              {copiedId ? <Check className="w-3 h-3 text-emerald-400" /> : <Copy className="w-3 h-3" />}
            </button>
          </div>
        </div>

        <div className="flex items-center justify-between text-[11px]">
          <span className="text-zinc-500">ISSUE DATE</span>
          <span className="text-zinc-300">{issueDate}</span>
        </div>

        {record.cert_hash && (
          <div className="flex items-center justify-between text-[11px]">
            <span className="text-zinc-500">SHA-256</span>
            <div className="flex items-center gap-1.5 text-zinc-400">
              <span className="truncate max-w-[120px]">{record.cert_hash}</span>
              <button
                onClick={() => copyToClipboard(record.cert_hash!, "hash")}
                className="text-zinc-500 hover:text-yellow-400 transition-colors p-0.5"
                title="Copy Hash"
              >
                {copiedHash ? <Check className="w-3 h-3 text-emerald-400" /> : <Copy className="w-3 h-3" />}
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Separate Actions: [ ↗ Open Verification ] and [ ↻ Verify Again ] */}
      <div className="pt-4 border-t border-white/[0.06] mt-4 flex items-center justify-between gap-2 relative z-10 flex-wrap">
        {/* Verify Again - Runs ARTPortal verification pipeline */}
        <button
          onClick={() => onVerifyAgain && onVerifyAgain(record)}
          disabled={isReverifying}
          className="px-3 py-1.5 rounded-xl bg-white/[0.04] hover:bg-yellow-400/10 border border-white/[0.08] hover:border-yellow-400/30 text-zinc-300 hover:text-yellow-400 text-xs font-semibold inline-flex items-center gap-1.5 transition-all disabled:opacity-50"
          title="Re-run verification on authoritative ledger"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${isReverifying ? "animate-spin text-yellow-400" : ""}`} />
          <span>Verify Again</span>
        </button>

        <div className="flex items-center gap-2">
          {/* Open Verification - Opens real issuer URL in new tab */}
          {realVerificationUrl && (
            <a
              href={realVerificationUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="px-2.5 py-1.5 rounded-xl bg-white/[0.04] hover:bg-white/[0.08] border border-white/[0.08] text-zinc-300 hover:text-white text-xs font-semibold inline-flex items-center gap-1 transition-colors"
              title="Open Official Issuer Verification Page (New Tab)"
            >
              <ExternalLink className="w-3.5 h-3.5 text-yellow-400" />
              <span className="hidden sm:inline">Open Verification</span>
            </a>
          )}

          <Link
            href={`/verify/${encodeURIComponent(certId)}`}
            className="px-3.5 py-1.5 rounded-xl bg-yellow-400 hover:bg-yellow-300 text-black text-xs font-bold inline-flex items-center gap-1 transition-colors shadow-sm shadow-yellow-500/20"
          >
            <span>Dossier</span>
            <ArrowUpRight className="w-3.5 h-3.5" />
          </Link>
        </div>
      </div>
    </div>
  );
});

export default CredentialCard;
