"use client";

import React, { useState } from "react";
import { AlertTriangle, Trash2, X, RefreshCw } from "lucide-react";
import { DBRecord } from "@/lib/api";
import { useRecords } from "@/context/RecordsContext";
import { useToast } from "@/context/ToastContext";

interface DeleteConfirmModalProps {
  isOpen: boolean;
  onClose: () => void;
  record: DBRecord | null;
  onDeleted?: (identifier: string) => void;
}

export default function DeleteConfirmModal({
  isOpen,
  onClose,
  record,
  onDeleted,
}: DeleteConfirmModalProps) {
  const { deleteRecord } = useRecords();
  const { showToast } = useToast();
  const [deleting, setDeleting] = useState(false);

  if (!isOpen || !record) return null;

  const identifier = record.cert_id || record.cert_hash || record._id || "";

  const handleDelete = async () => {
    if (!identifier) return;

    setDeleting(true);
    const res = await deleteRecord(identifier);
    setDeleting(false);

    if (res.success) {
      showToast(
        "Credential Deleted",
        `Record for ${record.student_name || identifier} removed from credential registry.`,
        "success"
      );
      if (onDeleted) onDeleted(identifier);
      onClose();
    } else {
      showToast("Deletion Failed", res.message || "Server refused deletion request.", "error");
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80  animate-in fade-in duration-200">
      <div className="relative w-full max-w-md rounded-3xl bg-[var(--bg-raised)] border border-rose-500/30 shadow-[0_25px_60px_rgba(244,63,94,0.15)] overflow-hidden">
        {/* Header */}
        <div className="p-6 border-b border-white/[0.08] flex items-start gap-4">
          <div className="w-10 h-10 rounded-2xl bg-rose-500/10 border border-rose-500/30 text-rose-400 flex items-center justify-center flex-shrink-0">
            <AlertTriangle className="w-5 h-5" />
          </div>
          <div className="flex-1 min-w-0">
            <h2 className="text-lg font-extrabold text-white tracking-tight">
              Delete Credential?
            </h2>
            <p className="text-xs text-zinc-400 mt-0.5 leading-snug">
              This will permanently purge this academic record from the credential registry. This action cannot be undone.
            </p>
          </div>
          <button
            onClick={onClose}
            className="p-1 rounded-lg text-zinc-500 hover:text-white transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Record Overview */}
        <div className="p-6 space-y-3 bg-white/[0.01]">
          <div className="p-3.5 rounded-2xl bg-[var(--bg-surface)] border border-white/[0.06] space-y-1.5 text-xs font-mono">
            <div className="flex justify-between">
              <span className="text-zinc-500">CANDIDATE</span>
              <span className="font-bold text-white">{record.student_name || "N/A"}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-zinc-500">PROGRAM</span>
              <span className="text-zinc-300 truncate max-w-[200px]">{record.course_name || "N/A"}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-zinc-500">CREDENTIAL ID</span>
              <span className="text-yellow-400 truncate max-w-[200px]">{identifier}</span>
            </div>
          </div>
        </div>

        {/* Actions */}
        <div className="p-6 border-t border-white/[0.08] flex items-center justify-end gap-3 bg-white/[0.02]">
          <button
            type="button"
            onClick={onClose}
            disabled={deleting}
            className="px-4 py-2 rounded-xl bg-white/[0.04] hover:bg-white/[0.08] text-zinc-300 text-xs font-semibold transition-colors"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={handleDelete}
            disabled={deleting}
            className="px-5 py-2 rounded-xl bg-rose-600 hover:bg-rose-500 text-white text-xs font-bold transition-all shadow-lg shadow-rose-600/30 inline-flex items-center gap-1.5 disabled:opacity-50"
          >
            {deleting ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Trash2 className="w-3.5 h-3.5" />}
            <span>{deleting ? "Purging..." : "Delete Credential"}</span>
          </button>
        </div>
      </div>
    </div>
  );
}
