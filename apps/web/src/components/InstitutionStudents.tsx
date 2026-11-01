"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft, ArrowRight, Award, Download, Plus, RefreshCw, Search, Users } from "lucide-react";
import { api, DBRecord, InstitutionStudent, InstitutionStudentsResponse } from "@/lib/api";
import StatusBadge from "@/components/StatusBadge";

const panel = "rounded-3xl border border-white/[0.08] bg-[var(--bg-raised)]/95 p-5 sm:p-6";

export function CertificateList({ records, onRevoke }: { records: DBRecord[]; onRevoke: (id: string) => void }) {
  return <div className="space-y-3">
    {records.map(record => <article key={record.cert_id} className="rounded-2xl border border-white/[0.08] bg-[var(--bg-surface)] p-4 space-y-3">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h4 className="font-bold text-sm text-white break-words">{record.course_name}</h4>
          <p className="mt-1 text-xs text-zinc-400">{record.student_name} · {record.portfolio_student_id || record.student_id || "No student ID"}</p>
        </div>
        <StatusBadge status={record.is_revoked ? "REVOKED" : record.status || "ISSUED"} size="sm" />
      </div>
      <p className="text-xs text-zinc-500">{record.institution_name} · Issued {record.issue_date || "—"}{record.grade ? ` · ${record.grade}` : ""}</p>
      <p className="font-mono text-[10px] text-zinc-500 break-all">{record.cert_id}</p>
      {record.is_institution_assignment && <p className="text-xs text-yellow-400/80">Added to {record.portfolio_institution_name}</p>}
      {record.assignment_needs_review && <p className="text-xs text-amber-400">Candidate details changed. Review the student assignment in Records.</p>}
      {(record.has_issued_document || record.has_upload) && <p className="text-xs text-zinc-400 break-all">Original: {record.filename}</p>}
      {record.revocation_reason && <p className="text-xs text-rose-400">{record.revocation_reason}</p>}
      <div className="flex flex-wrap gap-x-4 gap-y-2 text-xs font-semibold pt-2 border-t border-white/[0.06]">
        <Link className="text-yellow-400 hover:text-yellow-200" href={`/verify/${encodeURIComponent(record.cert_id || "")}`}>View certificate</Link>
        {(record.has_issued_document || record.has_upload || record.certificate_type === "FirstParty") && <a className="text-zinc-300 hover:text-white inline-flex items-center gap-1" href={record.has_issued_document || record.has_upload ? api.uploadedDocumentUrl(record.cert_id || "") : api.certificateImageUrl(record.cert_id || "")}>
          <Download className="w-3.5 h-3.5" />{record.has_issued_document || record.has_upload ? "Download original" : "Download certificate"}
        </a>}
        {record.can_revoke && !record.is_revoked && record.status !== "REVOKED" && <button onClick={() => onRevoke(record.cert_id || "")} className="text-rose-400 hover:text-rose-200">Revoke</button>}
      </div>
    </article>)}
  </div>;
}

function SearchInput({ value, onChange, placeholder }: { value: string; onChange: (value: string) => void; placeholder: string }) {
  return <div className="relative">
    <Search className="absolute left-3.5 top-3.5 w-4 h-4 text-zinc-500" />
    <input aria-label={placeholder} value={value} onChange={event => onChange(event.target.value)} placeholder={placeholder}
      className="w-full pl-10 pr-4 py-3 rounded-xl border border-white/10 bg-[var(--bg-surface)] text-sm text-white outline-none focus:border-yellow-400" />
  </div>;
}

function Pagination({ offset, count, total, onChange }: { offset: number; count: number; total: number; onChange: (offset: number) => void }) {
  if (total <= count && offset === 0) return null;
  return <div className="flex items-center justify-between gap-3 pt-3 text-xs text-zinc-400">
    <span>{total ? offset + 1 : 0}–{Math.min(offset + count, total)} of {total}</span>
    <div className="flex gap-3">
      <button aria-label="Previous page" disabled={!offset} onClick={() => onChange(Math.max(0, offset - count))} className="disabled:opacity-30 text-white"><ArrowLeft className="w-4 h-4" /></button>
      <button aria-label="Next page" disabled={offset + count >= total} onClick={() => onChange(offset + count)} className="disabled:opacity-30 text-white"><ArrowRight className="w-4 h-4" /></button>
    </div>
  </div>;
}

export default function InstitutionStudents({ version, onIssue, onRevoke }: {
  version: number; onIssue: (student: InstitutionStudent) => void; onRevoke: (id: string) => void;
}) {
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const [refresh, setRefresh] = useState(0);
  const [data, setData] = useState<InstitutionStudentsResponse | null>(null);
  const [selectedKey, setSelectedKey] = useState<string | null>(null);
  const [student, setStudent] = useState<InstitutionStudent | null>(null);
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [error, setError] = useState("");
  const [detailError, setDetailError] = useState("");

  useEffect(() => {
    let active = true;
    setLoading(true);
    const timer = setTimeout(() => {
      api.getInstitutionStudents(query, offset).then(result => {
        if (!active) return;
        setData(result);
        setError("");
        setSelectedKey(current => result.students.some(item => item.key === current) ? current : result.students[0]?.key || null);
      }).catch(err => { if (active) setError(err.message || "Could not load students."); })
        .finally(() => { if (active) setLoading(false); });
    }, 250);
    return () => { active = false; clearTimeout(timer); };
  }, [query, offset, version, refresh]);

  useEffect(() => {
    let active = true;
    setStudent(null);
    setDetailError("");
    if (!selectedKey) { setDetailLoading(false); return; }
    setDetailLoading(true);
    api.getInstitutionStudent(selectedKey).then(result => { if (active) setStudent(result.student); })
      .catch(err => { if (active) setDetailError(err.message || "Could not load certificates."); })
      .finally(() => { if (active) setDetailLoading(false); });
    return () => { active = false; };
  }, [selectedKey, version, refresh]);

  return <div className="space-y-5">
    <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
      {[["Students", data?.total_students], ["Certificates", data?.total_certificates], ["Revoked", data?.revoked_count]].map(([label, value]) =>
        <div key={label} className="rounded-2xl border border-white/[0.08] bg-[var(--bg-raised)] px-5 py-4"><p className="text-xs text-zinc-400">{label}</p><p className="text-2xl font-bold text-white mt-1">{value ?? "—"}</p></div>)}
    </div>
    <div className="grid lg:grid-cols-[minmax(280px,0.8fr)_minmax(0,1.5fr)] gap-5 items-start">
      <section className={`${panel} space-y-4`}>
        <div className="flex justify-between items-center"><h2 className="font-bold text-white flex items-center gap-2"><Users className="w-4 h-4 text-yellow-400" />Students</h2><button aria-label="Refresh students" onClick={() => setRefresh(value => value + 1)} className="text-yellow-400"><RefreshCw className={`w-4 h-4 ${loading ? "animate-spin" : ""}`} /></button></div>
        <SearchInput value={query} onChange={value => { setQuery(value); setOffset(0); }} placeholder="Search name, student ID or email" />
        {error ? <p role="alert" className="text-xs text-rose-400">{error}</p> : loading ? <p className="text-xs text-zinc-500 py-6">Loading students…</p> : <>
          <div className="space-y-2">
            {data?.students.map(item => <button key={item.key} onClick={() => setSelectedKey(item.key)} aria-pressed={selectedKey === item.key}
              className={`w-full rounded-xl border p-3.5 text-left transition-colors ${selectedKey === item.key ? "border-yellow-400/40 bg-yellow-400/[0.06]" : "border-white/[0.06] hover:bg-white/[0.03]"}`}>
              <p className="font-bold text-sm text-white">{item.student_name}</p>
              <p className="font-mono text-[11px] text-zinc-400 mt-1">{item.student_id || item.email || "No student ID"}</p>
              <p className="text-xs text-zinc-500 mt-2">{item.credentials_count} certificate{item.credentials_count === 1 ? "" : "s"}{item.revoked_count ? ` · ${item.revoked_count} revoked` : ""}</p>
            </button>)}
            {!data?.students.length && <p className="text-xs text-zinc-400 py-6">{query ? "No students match your search." : "Students appear here when a certificate is issued or added to your institution."}</p>}
          </div>
          <Pagination offset={offset} count={12} total={data?.total || 0} onChange={setOffset} />
        </>}
      </section>
      <section className={`${panel} min-h-64`} aria-live="polite">
        {detailLoading ? <p className="text-sm text-zinc-400">Loading certificates…</p> : detailError ? <p role="alert" className="text-sm text-rose-400">{detailError}</p> : student ? <div className="space-y-5">
          <div className="flex flex-wrap justify-between gap-4 border-b border-white/[0.08] pb-5">
            <div><h2 className="text-xl font-bold text-white">{student.student_name}</h2><p className="text-xs text-zinc-400 mt-1">{student.student_id}{student.email ? ` · ${student.email}` : ""}</p><p className="text-xs text-zinc-500 mt-1">{student.institution_name}</p></div>
            <button onClick={() => onIssue(student)} className="self-start rounded-xl bg-yellow-400 px-3 py-2 text-xs font-bold text-black inline-flex gap-1 items-center"><Plus className="w-3.5 h-3.5" />Issue certificate</button>
          </div>
          <p className="text-xs text-zinc-400">{student.active_count} active · {student.revoked_count} revoked{student.review_count ? ` · ${student.review_count} require review` : ""}</p>
          <CertificateList records={student.certificates || []} onRevoke={onRevoke} />
        </div> : <div className="text-center text-zinc-500 py-12 space-y-3"><Award className="w-8 h-8 mx-auto" /><p className="text-sm">Select a student to see their certificates.</p></div>}
      </section>
    </div>
  </div>;
}

export function InstitutionRecords({ version, onRevoke }: { version: number; onRevoke: (id: string) => void }) {
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const [refresh, setRefresh] = useState(0);
  const [data, setData] = useState<{ records: DBRecord[]; total: number } | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    let active = true;
    setLoading(true);
    const timer = setTimeout(() => {
      api.getInstitutionRecords(query, offset).then(result => { if (active) { setData(result); setError(""); } })
        .catch(err => { if (active) setError(err.message || "Could not load records."); })
        .finally(() => { if (active) setLoading(false); });
    }, 250);
    return () => { active = false; clearTimeout(timer); };
  }, [query, offset, version, refresh]);
  return <section className={`${panel} space-y-4`}>
    <div className="flex justify-between items-center"><h2 className="font-bold text-white">Institution certificates</h2><button aria-label="Refresh records" onClick={() => setRefresh(value => value + 1)} className="text-yellow-400"><RefreshCw className={`w-4 h-4 ${loading ? "animate-spin" : ""}`} /></button></div>
    <SearchInput value={query} onChange={value => { setQuery(value); setOffset(0); }} placeholder="Search student, course or certificate ID" />
    {error ? <p role="alert" className="text-rose-400 text-xs">{error}</p> : loading ? <p className="text-zinc-500 text-xs py-6">Loading records…</p> : <>
      <CertificateList records={data?.records || []} onRevoke={onRevoke} />
      {!data?.records.length && <p className="text-zinc-400 text-sm py-6">{query ? "No certificates match your search." : "No certificates have been issued or added yet."}</p>}
      <Pagination offset={offset} count={20} total={data?.total || 0} onChange={setOffset} />
    </>}
  </section>;
}
