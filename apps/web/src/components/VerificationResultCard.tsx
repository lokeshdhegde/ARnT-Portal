"use client";

import React, { useState } from "react";
import Link from "next/link";
import {
  CheckCircle2,
  AlertTriangle,
  XCircle,
  Copy,
  Check,
  RefreshCw,
  ExternalLink,
  ArrowRight,
  QrCode,
} from "lucide-react";
import { DBRecord, VerificationResult } from "@/lib/api";
import { useToast } from "@/context/ToastContext";
import StatusBadge from "./StatusBadge";

// Card styling follows the verdict colour the API sends (green / yellow / red)
const TONES = {
  green: {
    card: "border-emerald-500/40 bg-emerald-500/[0.04] shadow-[0_20px_50px_rgba(16,185,129,0.15)]",
    badge: "bg-emerald-500/20 text-emerald-400 border border-emerald-500/40",
    Icon: CheckCircle2,
  },
  yellow: {
    card: "border-amber-500/40 bg-amber-500/[0.04] shadow-[0_20px_50px_rgba(245,158,11,0.15)]",
    badge: "bg-amber-500/20 text-amber-400 border border-amber-500/40",
    Icon: AlertTriangle,
  },
  red: {
    card: "border-rose-500/40 bg-rose-500/[0.04] shadow-[0_20px_50px_rgba(244,63,94,0.15)]",
    badge: "bg-rose-500/20 text-rose-400 border border-rose-500/40",
    Icon: XCircle,
  },
};

const FIELD_LABELS: Record<string, string> = {
  candidate_name: "Name",
  course_title: "Course",
  credential_id: "Credential ID",
  grade: "Grade",
  score: "Score",
};

// The verdict message: registry checks send `details` or `message`, platform checks send `reason`
export function resultMessage(result: VerificationResult): string {
  return result.details || result.message || result.reason || "Verification could not be confirmed.";
}

export function VerdictRule({ rule }: { rule?: string }) {
  if (!rule) return null;
  return (
    <span className="inline-block mt-1 px-2 py-0.5 rounded-md bg-white/[0.04] border border-white/[0.08] text-[10px] font-mono text-zinc-400">
      Rule: {rule}
    </span>
  );
}

const ENGINE_LABELS: Record<string, string> = { rapidocr: "RapidOCR", tesseract: "Tesseract" };

// Shown when the first reading was unsure and another engine read the document again
export function SecondLook({ engine }: { engine?: string }) {
  if (!engine) return null;
  return (
    <span className="inline-block mt-1 ml-1.5 px-2 py-0.5 rounded-md bg-violet-500/10 border border-violet-400/30 text-[10px] font-mono text-violet-300">
      Second look by {ENGINE_LABELS[engine] ?? engine}
    </span>
  );
}

interface VerificationResultCardProps {
  result: VerificationResult;
  record: DBRecord;
  onVerifyAgain: () => void;
  isReverifying: boolean;
}

export default function VerificationResultCard({
  result,
  record,
  onVerifyAgain,
  isReverifying,
}: VerificationResultCardProps) {
  const { showToast } = useToast();
  const [copied, setCopied] = useState<"id" | "hash" | null>(null);

  const tone = TONES[result.verdict_color as keyof typeof TONES] ?? TONES.red;
  const docHash = result.doc_hash || record.cert_hash;
  const externalUrl = record.verification_link_opened || record.verification_url;
  // Only a registry record has a page of its own: a lookup's certificate, or the record an upload matched or was stored as
  const dossierId = result.verdict !== "NOT_FOUND" && (result.record_id || result.certificate?.cert_id);
  const comparison = Object.entries(result.comparison || {});
  // Registry lookups and link checks carry no confidence; document checks do
  const confidence = result.extraction_confidence ?? result.confidence_score;

  // The clipboard API exists only on https:// and localhost pages
  const copyText = (text: string, kind: "id" | "hash") => {
    if (!navigator.clipboard) return;
    navigator.clipboard.writeText(text);
    setCopied(kind);
    setTimeout(() => setCopied(null), 2000);
    showToast(kind === "hash" ? "SHA-256 Copied" : "Credential ID Copied", text, "success");
  };

  const fields = [
    { label: "Candidate Name", value: record.student_name, className: "text-white" },
    { label: "Course / Qualification", value: record.course_name, className: "text-white" },
    { label: "Issuing Authority", value: record.institution_name || record.platform, className: "text-yellow-400" },
    { label: "Date of Issue", value: record.issue_date, className: "text-zinc-300" },
  ];

  return (
    <div className={`p-6 sm:p-7 rounded-3xl border  space-y-6 shadow-2xl ${tone.card}`}>
      {/* Verdict header */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 border-b border-white/[0.08] pb-5">
        <div className="flex items-center gap-3.5">
          <div className={`w-12 h-12 flex-shrink-0 rounded-2xl flex items-center justify-center ${tone.badge}`}>
            <tone.Icon className="w-6 h-6" />
          </div>
          <div>
            <StatusBadge status={result.verdict} label={result.verification_scope === "qr" && result.verdict === "VERIFIED" ? "QR VERIFIED" : undefined} size="md" withPulse={result.verdict === "VERIFIED"} />
            <p className="text-xs text-zinc-300 mt-1 font-medium">{resultMessage(result)}</p>
            <VerdictRule rule={result.rule} />
            <SecondLook engine={result.second_reading} />
          </div>
        </div>

        <div className="flex items-center gap-2 self-start sm:self-center flex-wrap">
          {externalUrl && (
            <a
              href={externalUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="px-3.5 py-2 rounded-xl bg-white/[0.06] hover:bg-white/[0.12] border border-white/[0.1] text-zinc-200 hover:text-white text-xs font-bold transition-all inline-flex items-center gap-1.5"
              title="Open the issuer's verification page in a new tab"
            >
              <ExternalLink className="w-3.5 h-3.5 text-yellow-400" />
              <span>Open Verification</span>
            </a>
          )}
          <button
            onClick={onVerifyAgain}
            disabled={isReverifying}
            className="px-3.5 py-2 rounded-xl bg-yellow-400/10 hover:bg-yellow-400/20 border border-yellow-400/30 text-yellow-300 text-xs font-bold transition-all inline-flex items-center gap-1.5 disabled:opacity-50"
            title="Run the verification again"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isReverifying ? "animate-spin text-yellow-400" : ""}`} />
            <span>Verify Again</span>
          </button>
        </div>
      </div>

      {/* QR payload the verification started from */}
      {result.qr_payload && (
        <div className="p-3 rounded-2xl bg-[var(--bg-surface)] border border-white/[0.06] text-xs font-mono flex items-start gap-2.5">
          <QrCode className="w-4 h-4 text-yellow-400 flex-shrink-0 mt-0.5" />
          <div className="min-w-0">
            <span className="text-[10px] uppercase text-zinc-500 block">QR code payload</span>
            <span className="text-zinc-200 break-all">{result.qr_payload}</span>
          </div>
        </div>
      )}

      {/* Credential details */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
        {fields.map((f) => (
          <div key={f.label} className="p-3 rounded-2xl bg-[var(--bg-surface)] border border-white/[0.06]">
            <span className="text-[10px] font-mono uppercase text-zinc-500 block">{f.label}</span>
            <span className={`font-bold mt-0.5 block truncate ${f.className}`}>{f.value || "—"}</span>
          </div>
        ))}

        <div className="p-3 rounded-2xl bg-[var(--bg-surface)] border border-white/[0.06]">
          <span className="text-[10px] font-mono uppercase text-zinc-500 block">Credential ID</span>
          <div className="flex items-center justify-between mt-0.5 font-mono">
            <span className="font-bold text-zinc-200 truncate max-w-[180px]">{record.cert_id || "—"}</span>
            {record.cert_id && (
              <button onClick={() => copyText(record.cert_id!, "id")} className="text-zinc-500 hover:text-yellow-400 p-0.5">
                {copied === "id" ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
              </button>
            )}
          </div>
        </div>

        {typeof confidence === "number" && (
          <div className="p-3 rounded-2xl bg-[var(--bg-surface)] border border-white/[0.06]">
            <span className="text-[10px] font-mono uppercase text-zinc-500 block">Confidence</span>
            <span className="font-mono text-zinc-300 mt-0.5 block">{Math.round(confidence * 100)}%</span>
          </div>
        )}
      </div>

      {/* Document vs official record */}
      {comparison.length > 0 && (
        <div className="overflow-x-auto rounded-2xl border border-white/[0.06] bg-[var(--bg-surface)]">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-white/[0.06] text-[10px] font-mono uppercase text-zinc-500">
                <th className="p-3">Field</th>
                <th className="p-3">On document</th>
                <th className="p-3">Official record</th>
                <th className="p-3 text-center">Match</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.04]">
              {comparison.map(([field, row]) => (
                <tr key={field}>
                  <td className="p-3 font-mono text-zinc-400">{FIELD_LABELS[field] || field.replace(/_/g, " ")}</td>
                  {/* long IDs wrap, so the table never grows past its frame and hides the Match column */}
                  <td className="p-3 text-zinc-200 [overflow-wrap:anywhere]">{row.document_value || "—"}</td>
                  <td className="p-3 text-zinc-200 [overflow-wrap:anywhere]">{row.official_registry || "—"}</td>
                  <td className="p-3 text-center">
                    {row.match === true && <CheckCircle2 className="w-4 h-4 text-emerald-400 inline" />}
                    {row.match === false && <XCircle className="w-4 h-4 text-rose-400 inline" />}
                    {row.match === null && <span className="text-zinc-500">—</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {docHash && (
        <div className="p-3 rounded-2xl bg-[var(--bg-surface)] border border-white/[0.06] flex items-center justify-between gap-3 text-xs font-mono">
          <div className="overflow-hidden">
            <span className="text-[9px] text-zinc-500 uppercase block font-semibold">Document SHA-256 Digest</span>
            <span className="text-zinc-300 truncate block text-[11px]">{docHash}</span>
          </div>
          <button
            onClick={() => copyText(docHash, "hash")}
            className="p-1.5 rounded-xl bg-white/[0.04] hover:bg-white/[0.08] text-zinc-400 hover:text-white transition-colors"
            title="Copy Hash"
          >
            {copied === "hash" ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
          </button>
        </div>
      )}

      {dossierId && (
        <div className="flex items-center justify-end pt-3 border-t border-white/[0.08]">
          <Link
            href={`/verify/${encodeURIComponent(dossierId)}`}
            className="px-5 py-2.5 rounded-xl bg-yellow-400 hover:bg-yellow-300 text-black text-xs font-bold transition-all shadow-md shadow-yellow-500/20 inline-flex items-center gap-1.5"
          >
            <span>Open Full Dossier</span>
            <ArrowRight className="w-4 h-4" />
          </Link>
        </div>
      )}
    </div>
  );
}
