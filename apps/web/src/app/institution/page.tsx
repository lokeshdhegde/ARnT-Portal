"use client";

import { useEffect, useRef, useState } from "react";
import { AlertCircle, Award, Ban, CheckCircle2, Download, FileText, School, UploadCloud, X } from "lucide-react";
import { api, InstitutionStudent, IssueInput, IssueResult } from "@/lib/api";
import { useRequireRole } from "@/context/AuthContext";
import { useRecords } from "@/context/RecordsContext";
import { useToast } from "@/context/ToastContext";
import CourseIssuance from "@/components/CourseIssuance";
import InstitutionStudents, { InstitutionRecords } from "@/components/InstitutionStudents";

type Tab = "students" | "issue" | "registry" | "revoke";
const inputClass = "w-full bg-[var(--bg-surface)] border border-white/10 text-white rounded-xl px-4 py-3 focus:outline-none focus:border-yellow-400 text-sm";
const labelClass = "block text-xs font-medium text-zinc-400 mb-1.5";
const panelClass = "p-5 sm:p-7 rounded-3xl bg-[var(--bg-raised)]/95 border border-white/[0.08]";

export default function InstitutionPortalPage() {
  const user = useRequireRole("institution", "admin");
  const { refreshRecords } = useRecords();
  const { showToast } = useToast();
  const [tab, setTab] = useState<Tab>("students");
  const [version, setVersion] = useState(0);
  const [loading, setLoading] = useState(false);
  const [feedback, setFeedback] = useState<{ type: "success" | "error"; text: string } | null>(null);
  const [issued, setIssued] = useState<IssueResult | null>(null);
  const [form, setForm] = useState<IssueInput>({ student_name: "", student_id: "", student_email: "", course_name: "", grade: "", issue_date: new Date().toISOString().slice(0, 10) });
  const [issueScope, setIssueScope] = useState<"course" | "single">("course");
  const [mode, setMode] = useState<"generated" | "custom">("generated");
  const [file, setFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const [revokeId, setRevokeId] = useState("");
  const [revokeReason, setRevokeReason] = useState("");

  useEffect(() => {
    if (!file || !file.name.toLowerCase().endsWith(".pdf")) { setPreviewUrl(null); return; }
    const url = URL.createObjectURL(file);
    setPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  const update = (key: keyof IssueInput, value: string) => setForm(current => ({ ...current, [key]: value }));
  const changeTab = (next: Tab) => { setTab(next); setFeedback(null); };
  const reload = () => { setVersion(value => value + 1); void refreshRecords(true); };

  const selectFile = (selected?: File) => {
    setFile(null);
    setFeedback(null);
    if (!selected) return;
    if (!/\.(pdf|doc|docx)$/i.test(selected.name) || selected.size === 0 || selected.size > 20 * 1024 * 1024) {
      setFeedback({ type: "error", text: "Choose a non-empty PDF, DOC or DOCX file up to 20 MB." });
      if (fileRef.current) fileRef.current.value = "";
      return;
    }
    setFile(selected);
    setIssued(null);
  };

  const handleIssue = async (event: React.FormEvent) => {
    event.preventDefault();
    if (mode === "custom" && !file) { setFeedback({ type: "error", text: "Choose the certificate file to issue." }); return; }
    setLoading(true);
    setFeedback(null);
    setIssued(null);
    try {
      const result = await api.issueCertificate(form, mode === "custom" ? file || undefined : undefined);
      setIssued(result);
      setFeedback({ type: "success", text: `Certificate ${result.cert_id} issued and anchored successfully.` });
      reload();
      showToast("Certificate issued", `${form.student_name} · ${form.course_name}`, "success");
    } catch (error) {
      setFeedback({ type: "error", text: error instanceof Error ? error.message : "Could not issue the certificate." });
    } finally { setLoading(false); }
  };

  const handleRevoke = async (event: React.FormEvent) => {
    event.preventDefault();
    setLoading(true);
    setFeedback(null);
    try {
      const result = await api.revokeCertificate({ cert_id: revokeId, reason: revokeReason });
      setFeedback({ type: "success", text: result.message });
      reload();
      setRevokeId("");
      setRevokeReason("");
      showToast("Certificate revoked", result.cert_id, "warning");
    } catch (error) {
      setFeedback({ type: "error", text: error instanceof Error ? error.message : "Could not revoke the certificate." });
    } finally { setLoading(false); }
  };

  const issueForStudent = (student: InstitutionStudent) => {
    setIssueScope("single");
    setForm(current => ({ ...current, student_name: student.student_name, student_id: student.student_id || "", student_email: student.email || "", course_name: "", grade: "" }));
    setFile(null);
    if (fileRef.current) fileRef.current.value = "";
    setIssued(null);
    changeTab("issue");
  };
  const revoke = (id: string) => { setRevokeId(id); changeTab("revoke"); };

  if (!user) return <p className="py-24 text-center text-sm text-zinc-400">Checking your session…</p>;

  return <div className="max-w-6xl mx-auto py-4 space-y-6">
    <header className="border-b border-white/[0.08] pb-6 space-y-5">
      <div className="flex items-center gap-3"><div className="p-3 rounded-2xl bg-yellow-400/10 text-yellow-400"><School className="w-6 h-6" /></div><div>
        <p className="text-xs text-yellow-400 mb-1">{user.role === "admin" ? "Institution administration" : user.institution_name || user.name}</p>
        <h1 className="text-2xl sm:text-3xl font-extrabold text-white">Students & certificates</h1>
      </div></div>
      <p className="text-sm text-zinc-400">Manage student records, issue your institution’s certificates and track their status.</p>
      <nav className="flex flex-wrap gap-2" aria-label="Institution sections">
        {([['students', 'Students'], ['issue', 'Issue certificates'], ['registry', 'Institution records'], ['revoke', 'Revoke certificate']] as [Tab, string][]).map(([id, label]) =>
          <button key={id} onClick={() => changeTab(id)} disabled={loading} aria-current={tab === id ? "page" : undefined} className={`px-4 py-2.5 rounded-xl text-xs font-bold transition-colors ${tab === id ? "bg-yellow-400 text-black" : "bg-white/[0.03] border border-white/[0.08] text-zinc-400 hover:text-white"}`}>{label}</button>)}
      </nav>
    </header>

    {feedback && <div role={feedback.type === "error" ? "alert" : "status"} className={`p-4 rounded-2xl text-sm flex items-start gap-3 border ${feedback.type === "success" ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-400" : "bg-rose-500/10 border-rose-500/30 text-rose-400"}`}>
      {feedback.type === "success" ? <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" /> : <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />}<span>{feedback.text}</span>
    </div>}

    {tab === "students" && <InstitutionStudents key={user.id} version={version} onIssue={issueForStudent} onRevoke={revoke} />}
    {tab === "registry" && <InstitutionRecords key={user.id} version={version} onRevoke={revoke} />}

    {tab === "issue" && <div className="flex gap-3" role="group" aria-label="Issuing scope">{([['course','Course group'],['single','Single student']] as const).map(([id,label])=><button key={id} type="button" aria-pressed={issueScope===id} onClick={()=>setIssueScope(id)} disabled={loading} className={`rounded-xl px-4 py-2 text-xs font-bold border ${issueScope===id?"border-yellow-400 text-yellow-400 bg-yellow-400/5":"border-white/10 text-zinc-400"}`}>{label}</button>)}</div>}
    {tab === "issue" && issueScope === "course" && <CourseIssuance institution={user.institution_name || user.name} onIssued={reload} onBusy={setLoading} />}
    {tab === "issue" && issueScope === "single" && <div className="grid lg:grid-cols-[1.2fr_1fr] gap-6 items-start">
      <section className={panelClass}>
        <h2 className="text-lg font-bold text-white flex items-center gap-2 mb-5"><Award className="w-5 h-5 text-yellow-400" />Issue certificate</h2>
        <div className="grid grid-cols-2 gap-2 mb-5" role="group" aria-label="Certificate format">
          {([['generated', 'Create certificate'], ['custom', 'Upload your certificate']] as const).map(([id, label]) => <button key={id} onClick={() => { setMode(id); setIssued(null); setFeedback(null); }} aria-pressed={mode === id} className={`p-3 rounded-xl border text-xs font-semibold ${mode === id ? "text-yellow-400 border-yellow-400/40 bg-yellow-400/[0.06]" : "text-zinc-400 border-white/10"}`}>{label}</button>)}
        </div>
        <form onSubmit={handleIssue} className="space-y-4">
          {mode === "custom" && <div className="border border-dashed border-white/20 rounded-2xl p-4 space-y-3">
            <label htmlFor="certificate-file" className="text-sm text-white font-semibold flex items-center gap-2"><UploadCloud className="w-4 h-4 text-yellow-400" />Original certificate file</label>
            <input id="certificate-file" ref={fileRef} type="file" accept=".pdf,.doc,.docx" onChange={event => selectFile(event.target.files?.[0])} disabled={loading} className="w-full text-xs text-zinc-400 file:mr-3 file:rounded-lg file:border-0 file:bg-white/10 file:px-3 file:py-2 file:text-white" />
            <p className="text-xs text-zinc-500">PDF or Word · Up to 20 MB. The original file is saved with its anchored fingerprint.</p>
            {file && <div className="flex items-center gap-2 text-xs text-zinc-300"><FileText className="w-4 h-4 shrink-0" /><span className="break-all">{file.name} · {(file.size / 1024).toFixed(0)} KB</span><button type="button" aria-label="Remove certificate file" onClick={() => { setFile(null); if (fileRef.current) fileRef.current.value = ""; }} className="ml-auto text-zinc-500"><X className="w-4 h-4" /></button></div>}
          </div>}
          <div><label htmlFor="candidate-name" className={labelClass}>Student full name</label><input id="candidate-name" value={form.student_name} onChange={event => update("student_name", event.target.value)} required maxLength={200} placeholder="Enter the student’s full name" className={inputClass} /></div>
          <div className="grid sm:grid-cols-2 gap-3">
            <div><label htmlFor="student-id" className={labelClass}>Student ID / Registration number</label><input id="student-id" value={form.student_id} onChange={event => update("student_id", event.target.value)} required maxLength={100} className={inputClass} /></div>
            <div><label htmlFor="issue-date" className={labelClass}>Issue date</label><input id="issue-date" type="date" value={form.issue_date} onChange={event => update("issue_date", event.target.value)} required className={inputClass} /></div>
          </div>
          <div><label htmlFor="student-email" className={labelClass}>Student email (optional)</label><input id="student-email" type="email" value={form.student_email} onChange={event => update("student_email", event.target.value)} placeholder="student@institution.edu" className={inputClass} /><p className="text-xs text-zinc-500 mt-1.5">Links the certificate to the student’s account.</p></div>
          <div><label htmlFor="course-name" className={labelClass}>Course / Certificate title</label><input id="course-name" value={form.course_name} onChange={event => update("course_name", event.target.value)} required maxLength={500} className={inputClass} /></div>
          <div><label htmlFor="grade" className={labelClass}>Grade / Honors (optional)</label><input id="grade" value={form.grade} onChange={event => update("grade", event.target.value)} className={inputClass} /></div>
          {mode === "custom" && <p className="text-xs text-zinc-400">Enter the student and course exactly as shown in your document.</p>}
          <button type="submit" disabled={loading || (mode === "custom" && !file)} className="w-full py-3.5 rounded-xl bg-yellow-400 hover:bg-yellow-300 text-black font-bold text-sm disabled:opacity-50">{loading ? "Issuing & anchoring…" : "Issue & anchor certificate"}</button>
        </form>
      </section>

      <aside className={`${panelClass} space-y-5`}>
        <h2 className="font-bold text-white">{mode === "custom" ? "Your certificate" : "Certificate preview"}</h2>
        {mode === "custom" ? previewUrl ? <iframe src={previewUrl} title="Custom certificate PDF preview" className="w-full h-80 rounded-xl border border-white/10 bg-white" /> : <div className="p-8 rounded-2xl border border-white/10 bg-[var(--bg-surface)] text-center space-y-3"><FileText className="w-10 h-10 text-yellow-400 mx-auto" /><p className="text-sm text-zinc-300 break-all">{file?.name || "Choose a PDF or Word certificate."}</p>{file && <p className="text-xs text-zinc-500">Word document selected. Download the issued original to open it in Word.</p>}</div> : <div className="p-6 rounded-2xl bg-[var(--bg-surface)] border border-white/10 text-center space-y-4">
          <Award className="w-10 h-10 text-yellow-400 mx-auto" /><p className="text-xs font-semibold text-zinc-300 uppercase">{user.institution_name || user.name}</p><div className="border-y border-white/10 py-5 space-y-2"><p className="text-xs text-zinc-500">Awarded to</p><p className="text-xl font-bold text-white">{form.student_name || "Student full name"}</p><p className="text-sm text-yellow-400">{form.course_name || "Course / Certificate title"}</p>{form.grade && <p className="text-xs text-zinc-400">{form.grade}</p>}</div><p className="text-xs text-zinc-500">{form.student_id || "Student ID"} · {form.issue_date}</p>
        </div>}
        {issued && <div className="rounded-2xl border border-emerald-500/30 bg-emerald-500/[0.06] p-4 space-y-3">
          <h3 className="text-emerald-400 font-semibold text-sm flex items-center gap-2"><CheckCircle2 className="w-4 h-4" />Issued & anchored</h3>
          <p className="text-xs font-mono text-zinc-300 break-all">{issued.cert_id}</p>
          <a href={issued.verification_url} target="_blank" rel="noreferrer" className="block text-xs text-yellow-400 break-all">Open verification page</a>
          <a href={issued.has_issued_document ? api.uploadedDocumentUrl(issued.cert_id) : api.certificateImageUrl(issued.cert_id)} className="flex items-center gap-2 text-sm font-semibold text-emerald-300"><Download className="w-4 h-4" />{issued.has_issued_document ? "Download issued original" : "Download certificate with QR"}</a>
          {issued.has_issued_document && <><a href={api.certificateQrUrl(issued.cert_id)} download={`${issued.cert_id}-QR.png`} className="block text-xs text-zinc-400 hover:text-white">Download verification QR</a><p className="text-[10px] text-zinc-500 break-all">File SHA-256: {issued.document_hash}</p></>}
          <p className="text-[10px] text-zinc-500 break-all">Transaction: {issued.tx_hash}</p>
          <button onClick={() => changeTab("students")} className="text-xs text-yellow-400 font-semibold">View student records →</button>
        </div>}
      </aside>
    </div>}

    {tab === "revoke" && <section className={`${panelClass} max-w-xl mx-auto border-rose-500/20 space-y-5`}>
      <h2 className="font-bold text-xl text-white flex items-center gap-2"><Ban className="w-5 h-5 text-rose-400" />Revoke certificate</h2>
      <p className="text-sm text-zinc-400">Revoked certificates remain in the student’s history and will show as revoked during verification.</p>
      <form onSubmit={handleRevoke} className="space-y-4">
        <div><label htmlFor="revoke-id" className={labelClass}>Certificate ID or hash</label><input id="revoke-id" value={revokeId} onChange={event => setRevokeId(event.target.value)} required className={inputClass} /></div>
        <div><label htmlFor="revoke-reason" className={labelClass}>Reason</label><textarea id="revoke-reason" value={revokeReason} onChange={event => setRevokeReason(event.target.value)} required rows={3} className={inputClass} /></div>
        <button type="submit" disabled={loading || !revokeId.trim() || !revokeReason.trim()} className="w-full py-3.5 rounded-xl bg-rose-600 hover:bg-rose-500 text-white font-bold text-sm disabled:opacity-50">{loading ? "Revoking…" : "Revoke certificate"}</button>
      </form>
    </section>}
  </div>;
}
