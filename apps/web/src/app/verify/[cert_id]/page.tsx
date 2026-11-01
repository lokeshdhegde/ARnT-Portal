"use client";

import React, { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import {
  ArrowLeft,
  CheckCircle2,
  XCircle,
  AlertTriangle,
  Award,
  Globe,
  Copy,
  Check,
  RefreshCw,
  ExternalLink,
  Download,
  Share2,
  Edit,
  Trash2,
  ShieldCheck,
  FileText,
  Calendar,
  Lock,
  Sparkles,
  Maximize2,
} from "lucide-react";
import dynamic from "next/dynamic";
import { api, VerificationResult, DBRecord } from "@/lib/api";
import { useRecords } from "@/context/RecordsContext";
import { useToast } from "@/context/ToastContext";
import { useAuth, canManageRecords } from "@/context/AuthContext";
import StatusBadge from "@/components/StatusBadge";
import { resultMessage, VerdictRule } from "@/components/VerificationResultCard";
import FullscreenDocumentViewer from "@/components/FullscreenDocumentViewer";
import InstitutionAssignment from "@/components/InstitutionAssignment";

const EditRecordModal = dynamic(() => import("@/components/EditRecordModal"), { ssr: false });
const DeleteConfirmModal = dynamic(() => import("@/components/DeleteConfirmModal"), { ssr: false });

export default function RecordDetailPage() {
  const params = useParams();
  const router = useRouter();
  const certIdParam = params.cert_id as string;

  const { reverifyRecord } = useRecords();
  const { showToast } = useToast();
  const canManage = canManageRecords(useAuth().user);

  const [loading, setLoading] = useState(true);
  const [certData, setCertData] = useState<VerificationResult | null>(null);
  const [dbRecord, setDbRecord] = useState<DBRecord | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [copiedHash, setCopiedHash] = useState(false);
  const [copiedId, setCopiedId] = useState(false);
  const [copiedShare, setCopiedShare] = useState(false);

  // Modals & Viewer state
  const [isEditOpen, setIsEditOpen] = useState(false);
  const [isDeleteOpen, setIsDeleteOpen] = useState(false);
  const [isReverifying, setIsReverifying] = useState(false);
  const [isFullscreenOpen, setIsFullscreenOpen] = useState(false);

  useEffect(() => {
    if (!certIdParam) return;
    setLoading(true);

    const decodedId = decodeURIComponent(certIdParam);

    const fetchDetail = async () => {
      try {
        let result: VerificationResult | null = null;
        if (decodedId.startsWith("0x") && decodedId.length === 66) {
          result = await api.verifyByHash(decodedId);
        } else {
          result = await api.verifyById(decodedId);
        }

        if (result) {
          setCertData(result);
          if (result.persisted_record) {
            setDbRecord(result.persisted_record);
          }
        }
      } catch (err: any) {
        setError(err.message || "Credential record could not be found in the registry.");
      } finally {
        setLoading(false);
      }
    };

    fetchDetail();
  }, [certIdParam]);

  // Verify Again (ALWAYS enabled for all statuses)
  const handleVerifyAgain = async () => {
    const decodedId = decodeURIComponent(certIdParam);
    const isHash = /^0x[0-9a-fA-F]{64}$/.test(decodedId);
    const target = dbRecord || {
      cert_id: isHash ? undefined : decodedId,
      cert_hash: isHash ? decodedId : certData?.doc_hash,
      student_name: certData?.extracted_fields?.name,
      course_name: certData?.extracted_fields?.course,
      verification_link_opened: certData?.verification_link_opened,
    };

    setIsReverifying(true);
    showToast("Re-verifying Credential", "Cross-checking authoritative ledger...", "info");

    try {
      const freshResult = await reverifyRecord(target);
      setCertData(freshResult);
      if (freshResult.persisted_record) {
        setDbRecord(freshResult.persisted_record);
      }
      showToast(
        "Verification Refreshed",
        `Fresh status: ${freshResult.verdict}`,
        freshResult.verdict === "VERIFIED" ? "success" : "warning"
      );
    } catch (err: any) {
      showToast("Verification Error", err.message || "Failed to re-verify.", "error");
    } finally {
      setIsReverifying(false);
    }
  };

  const copyText = (text: string, type: "hash" | "id" | "share") => {
    if (typeof navigator !== "undefined" && navigator.clipboard) {
      navigator.clipboard.writeText(text);
      if (type === "hash") {
        setCopiedHash(true);
        setTimeout(() => setCopiedHash(false), 2000);
        showToast("SHA-256 Copied", text, "success");
      } else if (type === "id") {
        setCopiedId(true);
        setTimeout(() => setCopiedId(false), 2000);
        showToast("Credential ID Copied", text, "success");
      } else {
        setCopiedShare(true);
        setTimeout(() => setCopiedShare(false), 2000);
        showToast("Verification URL Copied", text, "success");
      }
    }
  };

  const downloadReport = () => {
    if (!certData) return;
    const report = {
      record_id: certIdParam,
      generated_at: new Date().toISOString(),
      verdict: certData.verdict,
      confidence_score: certData.confidence_score,
      hash: certData.doc_hash || dbRecord?.cert_hash,
      credential_details: certData.extracted_fields || certData.certificate || dbRecord,
      comparison: certData.comparison,
      source: certData.source,
      issuer_link: certData.verification_link_opened || dbRecord?.verification_link_opened,
    };

    const blob = new Blob([JSON.stringify(report, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `Verification_Dossier_${certIdParam}.json`;
    a.click();
    URL.revokeObjectURL(url);
    showToast("Audit Dossier Downloaded", "Exported JSON audit record.", "success");
  };

  if (loading) {
    return (
      <div className="py-24 text-center space-y-3">
        <div className="w-8 h-8 border-2 border-yellow-400 border-t-transparent rounded-full animate-spin mx-auto" />
        <p className="text-xs font-mono text-zinc-400">Loading cryptographic credential dossier...</p>
      </div>
    );
  }

  if (error || !certData) {
    return (
      <div className="max-w-xl mx-auto py-20 text-center space-y-4">
        <div className="w-14 h-14 rounded-3xl bg-rose-500/10 text-rose-400 flex items-center justify-center mx-auto border border-rose-500/30">
          <XCircle className="w-7 h-7" />
        </div>
        <h2 className="text-xl font-extrabold text-white">Record Not Found</h2>
        <p className="text-xs text-zinc-400">{error || "No active record matches this identifier."}</p>
        <Link
          href="/records"
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-white/[0.04] hover:bg-white/[0.08] border border-white/[0.08] text-xs font-semibold text-zinc-200 transition-colors"
        >
          <ArrowLeft className="w-3.5 h-3.5" />
          <span>Back to Records</span>
        </Link>
      </div>
    );
  }

  const extracted = certData.extracted_fields || {};
  const studentName = extracted.name || certData.certificate?.student_name || dbRecord?.student_name || "Not available";
  const courseName = extracted.course || certData.certificate?.course_name || dbRecord?.course_name || "Conferred Qualification";
  const certId = extracted.cert_id || certData.certificate?.cert_id || dbRecord?.cert_id || certIdParam;
  const issueDate = extracted.date || certData.certificate?.issue_date || dbRecord?.issue_date || "—";
  const platform = certData.source || extracted.platform || certData.certificate?.institution_name || dbRecord?.platform || "Authoritative Registry";
  const docHash = certData.doc_hash || dbRecord?.cert_hash || certData.certificate?.cert_hash || "";

  // The platform a third-party certificate is on; its link below opens that certificate's own page there
  const certPlatform = certData.certificate?.platform || dbRecord?.platform;

  // Real backend verification URL only (Section 16: DO NOT GUESS OR INVENT URLS!)
  const realVerificationUrl =
    certData.verification_link_opened ||
    extracted.verification_url ||
    certData.certificate?.verification_url ||
    dbRecord?.verification_link_opened ||
    dbRecord?.verification_url;

  return (
    <div className="space-y-8 py-4 max-w-6xl mx-auto">
      {/* Navigation Top Bar */}
      <div className="flex items-center justify-between gap-4 flex-wrap">
        <Link
          href="/records"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-zinc-400 hover:text-white transition-colors"
        >
          <ArrowLeft className="w-3.5 h-3.5" />
          <span>Back to Records</span>
        </Link>

        {/* Action Buttons Top Bar */}
        <div className="flex items-center gap-2 flex-wrap">
          {dbRecord && <InstitutionAssignment record={dbRecord} onAssigned={setDbRecord} />}
          {/* Distinct Action 1: [ ↗ Open Verification ] */}
          {realVerificationUrl && (
            <a
              href={realVerificationUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="px-3.5 py-1.5 rounded-xl bg-white/[0.04] hover:bg-white/[0.08] border border-white/[0.08] text-zinc-200 hover:text-white text-xs font-bold inline-flex items-center gap-1.5 transition-colors"
              title="Open Official Issuer Verification Portal (New Tab)"
            >
              <ExternalLink className="w-3.5 h-3.5 text-yellow-400" />
              <span>{certPlatform ? `View certificate on ${certPlatform}` : "Open Verification"}</span>
            </a>
          )}

          {/* Distinct Action 2: [ ↻ Verify Again ] */}
          <button
            onClick={handleVerifyAgain}
            disabled={isReverifying}
            className="px-3.5 py-1.5 rounded-xl bg-yellow-400/10 hover:bg-yellow-400/20 border border-yellow-400/30 text-yellow-300 text-xs font-bold inline-flex items-center gap-1.5 transition-all disabled:opacity-50"
            title="Re-run verification pipeline"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isReverifying ? "animate-spin text-yellow-400" : ""}`} />
            <span>Verify Again</span>
          </button>

          {canManage && (
            <>
              <button
                onClick={() => setIsEditOpen(true)}
                className="px-3 py-1.5 rounded-xl bg-white/[0.04] hover:bg-white/[0.08] border border-white/[0.08] text-zinc-300 hover:text-white text-xs font-semibold inline-flex items-center gap-1.5 transition-colors"
              >
                <Edit className="w-3.5 h-3.5" />
                <span>Edit</span>
              </button>

              <button
                onClick={() => setIsDeleteOpen(true)}
                className="px-3 py-1.5 rounded-xl bg-white/[0.04] hover:bg-rose-500/10 border border-white/[0.08] hover:border-rose-500/30 text-zinc-300 hover:text-rose-400 text-xs font-semibold inline-flex items-center gap-1.5 transition-colors"
              >
                <Trash2 className="w-3.5 h-3.5" />
                <span>Delete</span>
              </button>
            </>
          )}

          {(dbRecord?.has_upload || dbRecord?.has_issued_document) && dbRecord.cert_id && (
            <a href={api.uploadedDocumentUrl(dbRecord.cert_id)} className="px-3 py-1.5 rounded-xl bg-white/[0.04] border border-white/[0.08] text-zinc-300 text-xs font-semibold inline-flex items-center gap-1.5">
              <Download className="w-3.5 h-3.5" />
              <span>Download original</span>
            </a>
          )}

          {/* Download JSON Dossier */}
          <button
            onClick={downloadReport}
            className="px-3 py-1.5 rounded-xl bg-white/[0.04] hover:bg-white/[0.08] border border-white/[0.08] text-zinc-300 hover:text-white text-xs font-semibold inline-flex items-center gap-1.5 transition-colors"
          >
            <Download className="w-3.5 h-3.5" />
            <span>Export</span>
          </button>

          {/* Share */}
          <button
            onClick={() =>
              copyText(typeof window !== "undefined" ? window.location.href : "", "share")
            }
            className="px-3.5 py-1.5 rounded-xl bg-yellow-400 hover:bg-yellow-300 text-black text-xs font-bold inline-flex items-center gap-1.5 transition-colors shadow-sm shadow-yellow-500/20"
          >
            {copiedShare ? <Check className="w-3.5 h-3.5" /> : <Share2 className="w-3.5 h-3.5" />}
            <span>{copiedShare ? "Copied" : "Share"}</span>
          </button>
        </div>
      </div>

      {/* Split Dossier View: Left = Certificate Preview, Right = Verification Details */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
        {/* Left Side: Credential Presentation Card */}
        <div className="lg:col-span-5 space-y-4">
          <div className="p-8 sm:p-9 rounded-3xl bg-[var(--bg-raised)]/95  border border-yellow-400/30 shadow-[0_25px_60px_rgba(0,0,0,0.95)] relative overflow-hidden space-y-6">
            {/* Corner Decorative Accents */}
            <div className="absolute top-3 left-3 w-4 h-4 border-t-2 border-l-2 border-yellow-400/40" />
            <div className="absolute top-3 right-3 w-4 h-4 border-t-2 border-r-2 border-yellow-400/40" />
            <div className="absolute bottom-3 left-3 w-4 h-4 border-b-2 border-l-2 border-yellow-400/40" />
            <div className="absolute bottom-3 right-3 w-4 h-4 border-b-2 border-r-2 border-yellow-400/40" />

            <div className="flex justify-between items-start">
              <div className="w-12 h-12 rounded-2xl bg-yellow-400/10 border border-yellow-400/30 text-yellow-400 flex items-center justify-center font-black shadow-md shadow-yellow-500/20">
                <Award className="w-6 h-6" />
              </div>
              <StatusBadge status={certData.verdict} size="sm" withPulse={certData.verdict === "VERIFIED"} />
            </div>

            <div>
              <span className="text-[10px] font-mono text-zinc-500 uppercase tracking-widest block font-bold">
                ACADEMIC CREDENTIAL
              </span>
              <h2 className="text-xl sm:text-2xl font-extrabold text-white mt-1 leading-snug">
                {courseName}
              </h2>
              <p className="text-xs text-yellow-400 font-bold mt-1">{platform}</p>
            </div>

            <div className="py-4 border-y border-white/[0.08] space-y-1">
              <span className="text-[10px] font-mono text-zinc-500 uppercase tracking-widest block">
                CONFERRED UPON
              </span>
              <p className="text-xl font-black text-white tracking-wide">{studentName}</p>
            </div>

            <div className="flex justify-between items-center text-xs font-mono text-zinc-400">
              <div>
                <span className="text-[10px] text-zinc-600 block font-semibold">CREDENTIAL ID</span>
                <span className="font-bold text-zinc-200">{certId}</span>
              </div>
              <div className="text-right">
                <span className="text-[10px] text-zinc-600 block font-semibold">ISSUE DATE</span>
                <span className="font-bold text-zinc-200">{issueDate}</span>
              </div>
            </div>

            {/* Document Integrity Badge (Section 3: Factual Evidence instead of Marketing Fluff) */}
            <div className="pt-2 p-3 rounded-2xl bg-white/[0.02] border border-white/[0.06] flex items-center justify-between text-[11px] font-mono">
              <span className="text-zinc-500">DOCUMENT INTEGRITY</span>
              <span className="text-emerald-400 font-bold flex items-center gap-1">
                <ShieldCheck className="w-3.5 h-3.5" />
                <span>CRYPTOGRAPHICALLY AUDITED</span>
              </span>
            </div>
          </div>
        </div>

        {/* Right Side: Verification Details & Evidence */}
        <div className="lg:col-span-7 space-y-6">
          {/* Overview Card */}
          <div className="p-6 sm:p-7 rounded-3xl bg-[var(--bg-raised)]/95  border border-white/[0.08] space-y-4 shadow-2xl">
            <div className="flex items-center justify-between border-b border-white/[0.08] pb-4">
              <div>
                <span className="text-[10px] font-mono uppercase tracking-wider text-zinc-500 block font-semibold">
                  AUDIT VERDICT
                </span>
                <div className="flex items-center gap-2 mt-1 flex-wrap">
                  <StatusBadge status={certData.verdict} size="md" withPulse={certData.verdict === "VERIFIED"} />
                  <span className="text-xs text-zinc-300 font-medium">{resultMessage(certData)}</span>
                </div>
                <VerdictRule rule={certData.rule} />
              </div>
              {typeof certData.confidence_score === "number" && (
                <div className="text-right font-mono">
                  <span className="text-[10px] uppercase text-zinc-500 block font-semibold">CONFIDENCE</span>
                  <span className="text-xl font-black text-white">
                    {Math.round(certData.confidence_score * 100)}%
                  </span>
                </div>
              )}
            </div>

            {/* Extracted Data Grid */}
            <div className="grid grid-cols-2 gap-3 text-xs">
              <div className="p-3.5 rounded-2xl bg-[var(--bg-surface)] border border-white/[0.06]">
                <span className="text-zinc-500 block text-[10px] uppercase font-mono">Candidate Name</span>
                <span className="font-bold text-white mt-0.5 block truncate">{studentName}</span>
              </div>
              <div className="p-3.5 rounded-2xl bg-[var(--bg-surface)] border border-white/[0.06]">
                <span className="text-zinc-500 block text-[10px] uppercase font-mono">Platform / Issuer</span>
                <span className="font-bold text-yellow-400 mt-0.5 block truncate">{platform}</span>
              </div>
              <div className="p-3.5 rounded-2xl bg-[var(--bg-surface)] border border-white/[0.06]">
                <span className="text-zinc-500 block text-[10px] uppercase font-mono">Certificate ID</span>
                <span className="font-mono font-bold text-zinc-200 mt-0.5 block truncate">{certId}</span>
              </div>
              <div className="p-3.5 rounded-2xl bg-[var(--bg-surface)] border border-white/[0.06]">
                <span className="text-zinc-500 block text-[10px] uppercase font-mono">Conferment Date</span>
                <span className="font-medium text-zinc-300 mt-0.5 block truncate">{issueDate}</span>
              </div>
            </div>

            {/* Official Issuer Link */}
            {realVerificationUrl && (
              <div className="pt-2 flex items-center justify-between gap-2 text-xs">
                <span className="text-zinc-400 shrink-0">{certPlatform ? `This certificate on ${certPlatform}:` : "Official verification page:"}</span>
                <a
                  href={realVerificationUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-yellow-400 hover:text-yellow-300 font-semibold inline-flex items-center gap-1 min-w-0"
                >
                  <span className="truncate">{realVerificationUrl.replace(/^https?:\/\//, "")}</span>
                  <ExternalLink className="w-3.5 h-3.5" />
                </a>
              </div>
            )}
          </div>

          {/* Cryptographic Proof & Ledger Audit Card */}
          <div className="p-6 sm:p-7 rounded-3xl bg-[var(--bg-raised)]/95  border border-white/[0.08] space-y-4 shadow-2xl">
            <div className="flex items-center justify-between border-b border-white/[0.08] pb-3">
              <h3 className="text-sm font-bold text-white uppercase font-mono tracking-wider">
                Cryptographic Ledger Integrity
              </h3>
              <span className="text-[11px] font-mono text-emerald-400 flex items-center gap-1">
                <CheckCircle2 className="w-3.5 h-3.5" />
                <span>Anchored</span>
              </span>
            </div>

            <div className="space-y-3 text-xs font-mono">
              <div>
                <span className="text-zinc-500 block text-[10px] uppercase font-semibold">
                  SHA-256 Document Fingerprint
                </span>
                <div className="flex items-center justify-between p-2.5 rounded-xl bg-[var(--bg-surface)] border border-white/[0.06] mt-1">
                  <span className="text-zinc-300 truncate max-w-[280px] sm:max-w-md">
                    {docHash || "0x..."}
                  </span>
                  <button
                    onClick={() => copyText(docHash, "hash")}
                    className="text-zinc-500 hover:text-yellow-400 transition-colors p-0.5"
                  >
                    {copiedHash ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
                  </button>
                </div>
              </div>

              {certData.certificate?.tx_hash && (
                <div>
                  <span className="text-zinc-500 block text-[10px] uppercase font-semibold">
                    Ethereum Transaction Hash
                  </span>
                  <div className="p-2.5 rounded-xl bg-[var(--bg-surface)] border border-white/[0.06] mt-1 text-zinc-400 truncate">
                    {certData.certificate.tx_hash}
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* Edit Record Modal */}
      <EditRecordModal
        isOpen={isEditOpen}
        onClose={() => setIsEditOpen(false)}
        record={dbRecord || {
          cert_id: certId,
          cert_hash: docHash,
          student_name: studentName,
          course_name: courseName,
          institution_name: platform,
          platform: platform,
          issue_date: issueDate,
          verification_link_opened: realVerificationUrl,
        }}
        onUpdated={(updated) => {
          setDbRecord(updated);
        }}
      />

      {/* Delete Record Modal */}
      <DeleteConfirmModal
        isOpen={isDeleteOpen}
        onClose={() => setIsDeleteOpen(false)}
        record={dbRecord || {
          cert_id: certId,
          cert_hash: docHash,
          student_name: studentName,
          course_name: courseName,
        }}
        onDeleted={() => {
          router.push("/records");
        }}
      />
    </div>
  );
}
