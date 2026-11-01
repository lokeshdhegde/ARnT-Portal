"use client";

import React, { useState, useEffect } from "react";
import { X, Save, ShieldAlert, Check, RefreshCw, Lock } from "lucide-react";
import { DBRecord } from "@/lib/api";
import { useRecords } from "@/context/RecordsContext";
import { useToast } from "@/context/ToastContext";

interface EditRecordModalProps {
  isOpen: boolean;
  onClose: () => void;
  record: DBRecord | null;
  onUpdated?: (updated: DBRecord) => void;
}

export default function EditRecordModal({
  isOpen,
  onClose,
  record,
  onUpdated,
}: EditRecordModalProps) {
  const { updateRecord } = useRecords();
  const { showToast } = useToast();

  const [studentName, setStudentName] = useState("");
  const [courseName, setCourseName] = useState("");
  const [institutionName, setInstitutionName] = useState("");
  const [issueDate, setIssueDate] = useState("");
  const [platform, setPlatform] = useState("");
  const [grade, setGrade] = useState("");
  const [verificationUrl, setVerificationUrl] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (record) {
      setStudentName(record.student_name || "");
      setCourseName(record.course_name || "");
      setInstitutionName(record.institution_name || "");
      setIssueDate(record.issue_date || "");
      setPlatform(record.platform || "");
      setGrade(record.grade || "");
      setVerificationUrl(record.verification_link_opened || "");
    }
  }, [record]);

  if (!isOpen || !record) return null;

  const identifier = record.cert_id || record.cert_hash || record._id || "";

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!identifier) return;

    setSaving(true);
    const updates: Partial<DBRecord> = {
      student_name: studentName.trim(),
      course_name: courseName.trim(),
      institution_name: institutionName.trim(),
      issue_date: issueDate.trim(),
      platform: platform.trim(),
      grade: grade.trim(),
      verification_url: verificationUrl.trim(),
    };

    const res = await updateRecord(identifier, updates);
    setSaving(false);

    if (res.success) {
      showToast("Record Updated", `Successfully saved changes for ${studentName}`, "success");
      if (onUpdated && res.certificate) {
        onUpdated(res.certificate);
      }
      onClose();
    } else {
      showToast("Update Failed", res.message || "Could not save edits.", "error");
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80  animate-in fade-in duration-200">
      <div className="relative w-full max-w-xl rounded-3xl bg-[var(--bg-raised)] border border-white/[0.1] shadow-[0_25px_60px_rgba(0,0,0,0.95)] overflow-hidden">
        {/* Modal Top Bar */}
        <div className="flex items-center justify-between p-6 border-b border-white/[0.08] bg-white/[0.02]">
          <div>
            <h2 className="text-lg font-extrabold text-white tracking-tight">
              Edit Credential Metadata
            </h2>
            <p className="text-xs text-zinc-400 mt-0.5 font-mono">
              Identifier: {identifier}
            </p>
          </div>
          <button
            onClick={onClose}
            className="p-2 rounded-xl bg-white/[0.04] hover:bg-white/[0.08] text-zinc-400 hover:text-white transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Modal Form */}
        <form onSubmit={handleSave} className="p-6 space-y-4 max-h-[75vh] overflow-y-auto">
          {/* Protected Fields Notice */}
          <div className="p-3.5 rounded-2xl bg-amber-400/5 border border-amber-400/20 text-amber-300 text-xs flex items-center gap-2.5">
            <Lock className="w-4 h-4 text-amber-400 flex-shrink-0" />
            <span className="leading-snug">
              SHA-256 fingerprint, cryptographic proofs, and verification verdict are immutable and protected by the ledger.
            </span>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-[11px] font-mono uppercase text-zinc-400 mb-1">
                Candidate / Student Name
              </label>
              <input
                type="text"
                value={studentName}
                onChange={(e) => setStudentName(e.target.value)}
                required
                className="w-full px-3.5 py-2.5 rounded-xl bg-[var(--bg-surface)] border border-white/[0.1] text-white text-xs font-semibold focus:outline-none focus:border-yellow-400 transition-colors"
              />
            </div>

            <div>
              <label className="block text-[11px] font-mono uppercase text-zinc-400 mb-1">
                Degree / Course Title
              </label>
              <input
                type="text"
                value={courseName}
                onChange={(e) => setCourseName(e.target.value)}
                required
                className="w-full px-3.5 py-2.5 rounded-xl bg-[var(--bg-surface)] border border-white/[0.1] text-white text-xs font-semibold focus:outline-none focus:border-yellow-400 transition-colors"
              />
            </div>

            <div>
              <label className="block text-[11px] font-mono uppercase text-zinc-400 mb-1">
                Institution / University
              </label>
              <input
                type="text"
                value={institutionName}
                onChange={(e) => setInstitutionName(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-xl bg-[var(--bg-surface)] border border-white/[0.1] text-white text-xs font-semibold focus:outline-none focus:border-yellow-400 transition-colors"
              />
            </div>

            <div>
              <label className="block text-[11px] font-mono uppercase text-zinc-400 mb-1">
                Issuing Platform
              </label>
              <input
                type="text"
                value={platform}
                onChange={(e) => setPlatform(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-xl bg-[var(--bg-surface)] border border-white/[0.1] text-white text-xs font-semibold focus:outline-none focus:border-yellow-400 transition-colors"
              />
            </div>

            <div>
              <label className="block text-[11px] font-mono uppercase text-zinc-400 mb-1">
                Date of Issue
              </label>
              <input
                type="text"
                value={issueDate}
                onChange={(e) => setIssueDate(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-xl bg-[var(--bg-surface)] border border-white/[0.1] text-white text-xs font-semibold focus:outline-none focus:border-yellow-400 transition-colors"
              />
            </div>

            <div>
              <label className="block text-[11px] font-mono uppercase text-zinc-400 mb-1">
                Grade / Distinction
              </label>
              <input
                type="text"
                value={grade}
                onChange={(e) => setGrade(e.target.value)}
                placeholder="e.g. First Class with Distinction"
                className="w-full px-3.5 py-2.5 rounded-xl bg-[var(--bg-surface)] border border-white/[0.1] text-white text-xs font-semibold focus:outline-none focus:border-yellow-400 transition-colors"
              />
            </div>
          </div>

          <div>
            <label className="block text-[11px] font-mono uppercase text-zinc-400 mb-1">
              Certificate / Registry Verification Link
            </label>
            <input
              type="url"
              value={verificationUrl}
              onChange={(e) => setVerificationUrl(e.target.value)}
              placeholder="https://..."
              className="w-full px-3.5 py-2.5 rounded-xl bg-[var(--bg-surface)] border border-white/[0.1] text-white text-xs font-semibold focus:outline-none focus:border-yellow-400 transition-colors"
            />
          </div>

          {/* Immutable Fingerprints Preview */}
          {record.cert_hash && (
            <div className="p-3 rounded-xl bg-white/[0.02] border border-white/[0.06] font-mono text-[11px] text-zinc-500">
              <span className="block text-[9px] uppercase tracking-wider text-zinc-600">IMMUTABLE SHA-256 HASH</span>
              <span className="text-zinc-400 break-all">{record.cert_hash}</span>
            </div>
          )}

          {/* Buttons Footer */}
          <div className="pt-4 border-t border-white/[0.08] flex items-center justify-end gap-3">
            <button
              type="button"
              onClick={onClose}
              disabled={saving}
              className="px-4 py-2 rounded-xl bg-white/[0.04] hover:bg-white/[0.08] text-zinc-300 text-xs font-semibold transition-colors"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={saving}
              className="px-5 py-2 rounded-xl bg-yellow-400 hover:bg-yellow-300 text-black text-xs font-bold transition-all shadow-md shadow-yellow-500/20 inline-flex items-center gap-1.5 disabled:opacity-50"
            >
              {saving ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Save className="w-3.5 h-3.5" />}
              <span>{saving ? "Saving..." : "Save Changes"}</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
