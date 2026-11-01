"use client";

import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { AlertCircle, School, X } from "lucide-react";
import { api, DBRecord, InstitutionChoice } from "@/lib/api";
import { canManageRecords, useAuth } from "@/context/AuthContext";
import { useRecords } from "@/context/RecordsContext";
import { useToast } from "@/context/ToastContext";

export default function InstitutionAssignment({ record, onAssigned }: { record: DBRecord; onAssigned?: (record: DBRecord) => void }) {
  const { user } = useAuth();
  const { addOrUpdateRecord, refreshRecords } = useRecords();
  const { showToast } = useToast();
  const [open, setOpen] = useState(false);
  const [options, setOptions] = useState<InstitutionChoice[]>([]);
  const [institutionId, setInstitutionId] = useState("");
  const [studentId, setStudentId] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const selectRef = useRef<HTMLSelectElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const dialogRef = useRef<HTMLDivElement>(null);
  const identifier = record.cert_id || record.cert_hash || "";
  const eligible = canManageRecords(user) && identifier && record.student_name?.trim()
    && ["VERIFIED", "ISSUED"].includes(record.status || "") && !record.is_revoked && record.verification_scope !== "qr";

  useEffect(() => {
    if (open && !loading) selectRef.current?.focus();
  }, [open, loading]);

  useEffect(() => {
    if (!open) return;
    let active = true;
    setLoading(true);
    setError("");
    setStudentId("");
    setInstitutionId("");
    api.getInstitutionAssignmentOptions().then(result => {
      if (!active) return;
      setOptions(result.institutions);
      if (result.institutions.length === 1) setInstitutionId(result.institutions[0].id);
    }).catch(err => { if (active) setError(err.message || "Could not load institutions."); })
      .finally(() => { if (active) { setLoading(false); selectRef.current?.focus(); } });
    return () => { active = false; };
  }, [open, identifier]);

  useEffect(() => {
    if (!open) return;
    const keyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !saving) { setOpen(false); triggerRef.current?.focus(); }
      if (event.key === "Tab") {
        const nodes = dialogRef.current?.querySelectorAll<HTMLElement>('button:not(:disabled), input:not(:disabled), select:not(:disabled)');
        if (!nodes?.length) return;
        const first = nodes[0], last = nodes[nodes.length - 1];
        if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
        else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
      }
    };
    document.addEventListener("keydown", keyDown);
    return () => document.removeEventListener("keydown", keyDown);
  }, [open, saving]);

  if (!eligible) return null;
  const selected = options.find(option => option.id === institutionId);
  const existing = record.institution_assignments?.find(item => item.institution_id === institutionId);
  const alreadyAdded = Boolean(existing && !existing.needs_review && (existing.student_id || !studentId.trim()));
  const close = () => { if (!saving) { setOpen(false); triggerRef.current?.focus(); } };

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!institutionId) return;
    setSaving(true);
    setError("");
    try {
      const result = await api.addCertificateToInstitution(identifier, { institution_id: institutionId, student_id: studentId.trim() });
      addOrUpdateRecord(result.certificate);
      onAssigned?.(result.certificate);
      void refreshRecords(true);
      showToast("Added to institution", result.message, "success");
      setOpen(false);
      triggerRef.current?.focus();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add the certificate.");
    } finally { setSaving(false); }
  };

  return <>
    <button ref={triggerRef} onClick={() => setOpen(true)} className="px-2.5 py-1.5 rounded-lg bg-yellow-400/10 hover:bg-yellow-400/20 text-yellow-300 border border-yellow-400/20 text-[11px] font-semibold inline-flex items-center gap-1.5 whitespace-nowrap" title={`Add ${record.student_name}'s certificate to an institution`}>
      <School className="w-3.5 h-3.5" />Add to institution
    </button>
    {open && createPortal(<div className="fixed inset-0 z-[200] flex items-center justify-center bg-black/80  p-4" onMouseDown={event => { if (event.target === event.currentTarget) close(); }}>
      <div ref={dialogRef} role="dialog" aria-modal="true" aria-label="Add certificate to institution" className="w-full max-w-lg max-h-[90vh] overflow-y-auto rounded-3xl border border-white/10 bg-[var(--bg-raised)] p-6 sm:p-7 shadow-2xl">
        <div className="flex items-center justify-between gap-4 mb-5"><h2 className="text-lg font-bold text-white flex items-center gap-2"><School className="w-5 h-5 text-yellow-400" />Add to institution</h2><button aria-label="Close institution selection" onClick={close} disabled={saving} className="text-zinc-400 hover:text-white disabled:opacity-40"><X className="w-5 h-5" /></button></div>
        <p className="text-sm text-zinc-400 mb-5">Add this verified certificate to the candidate’s institution records.</p>
        <div className="rounded-2xl border border-white/[0.08] bg-[var(--bg-surface)] p-4 mb-5 space-y-1"><p className="font-bold text-white">{record.student_name}</p><p className="text-sm text-zinc-300 break-words">{record.course_name}</p><p className="text-xs text-zinc-500">Issued by {record.institution_name || record.platform || "Verified issuer"}</p></div>
        <form onSubmit={submit} className="space-y-4">
          <div><label htmlFor="assignment-institution" className="block text-xs text-zinc-400 mb-1.5">Institution</label><select id="assignment-institution" ref={selectRef} value={institutionId} onChange={event => { setInstitutionId(event.target.value); setError(""); }} disabled={loading || saving} required className="w-full bg-[var(--bg-surface)] border border-white/10 rounded-xl p-3 text-sm text-white outline-none focus:border-yellow-400 disabled:opacity-50">
            <option value="">{loading ? "Loading institutions…" : "Select an institution"}</option>
            {options.map(option => <option key={option.id} value={option.id}>{option.name}{option.official_email ? ` · ${option.official_email}` : ""}</option>)}
          </select>{!loading && !options.length && <p className="text-xs text-zinc-500 mt-2">No registered institutions are available for your account.</p>}</div>
          <div><label htmlFor="assignment-student-id" className="block text-xs text-zinc-400 mb-1.5">Student ID / Registration number (optional)</label><input id="assignment-student-id" value={studentId} onChange={event => setStudentId(event.target.value)} disabled={saving} maxLength={100} placeholder="Enter the institution’s student ID, if known" className="w-full bg-[var(--bg-surface)] border border-white/10 rounded-xl p-3 text-sm text-white outline-none focus:border-yellow-400" /><p className="text-xs text-zinc-500 mt-2">Uses the verified candidate name. A student ID distinguishes students with the same name.</p></div>
          {error && <p role="alert" className="text-sm text-rose-400 flex items-start gap-2"><AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />{error}</p>}
          {existing?.needs_review && <p className="text-sm text-amber-400">The candidate details changed. Confirm the current candidate and student ID before saving this assignment.</p>}
          {alreadyAdded && <p className="text-sm text-emerald-400">This certificate is already in {selected?.name}’s records. You can add a student ID if it has none.</p>}
          <button type="submit" disabled={loading || saving || !institutionId || alreadyAdded} className="w-full rounded-xl bg-yellow-400 hover:bg-yellow-300 text-black font-bold py-3 text-sm disabled:opacity-40">{saving ? "Adding…" : alreadyAdded ? "Already added" : "Add certificate"}</button>
        </form>
      </div>
    </div>, document.body)}
  </>;
}
