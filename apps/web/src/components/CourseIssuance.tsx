"use client";

import { useEffect, useRef, useState } from "react";
import { api, CourseBatch, CourseInput, CoursePreview } from "@/lib/api";

const input = "w-full rounded-xl border border-white/10 bg-[var(--bg-surface)] px-3 py-2.5 text-sm text-white focus:outline-none focus:border-yellow-400";
const initialRoster = "student_name,student_id,student_email,grade\n";
const today = () => new Date().toLocaleDateString("en-CA");
const fields: Array<{key: keyof Omit<CourseInput, "request_id" | "roster">; label: string; type?: string; max?: number}> = [
  {key:"course_name",label:"Course / qualification title",max:200}, {key:"course_code",label:"Course code",max:60},
  {key:"department",label:"Department / faculty",max:120}, {key:"cohort",label:"Batch / academic year / section",max:100},
  {key:"course_start",label:"Course start date",type:"date"}, {key:"completion_date",label:"Completion date",type:"date"},
  {key:"issue_date",label:"Issue date",type:"date"}, {key:"duration",label:"Duration / credits",max:60},
  {key:"signatory_name",label:"Authorized signatory name",max:100}, {key:"signatory_title",label:"Signatory designation",max:100},
];

export default function CourseIssuance({institution, onIssued, onBusy}: {institution:string; onIssued:()=>void; onBusy:(busy:boolean)=>void}) {
  const [form,setForm] = useState<Omit<CourseInput,"request_id">>({course_name:"",course_code:"",department:"",cohort:"",course_start:"",completion_date:today(),issue_date:today(),duration:"",signatory_name:"",signatory_title:"",roster:initialRoster});
  const [template,setTemplate] = useState<File|null>(null);
  const [preview,setPreview] = useState<CoursePreview|null>(null);
  const [result,setResult] = useState<CourseBatch|null>(null);
  const [recent,setRecent] = useState<CourseBatch[]>([]);
  const [busy,setBusy] = useState(false);
  const [error,setError] = useState("");
  const requestId = useRef("");
  const lock = useRef(false);
  const templateInput = useRef<HTMLInputElement>(null);
  const frozen = busy || !!result;
  const loadRecent = () => api.getCourseBatches().then(data=>setRecent(data.batches)).catch(()=>{});
  useEffect(()=>{void loadRecent();},[]);
  const update = (key:keyof typeof form,value:string) => {setForm(old=>({...old,[key]:value}));setPreview(null);setError("");};
  const submit = async (issuing:boolean) => {
    if(lock.current) return;
    lock.current=true;setBusy(true);onBusy(true);setError("");
    requestId.current ||= crypto.randomUUID();
    try {
      const payload={...form,request_id:requestId.current};
      if (issuing) {
        const batch=await api.issueCourse(payload,template||undefined);
        setResult(batch);void loadRecent();onIssued();
      } else setPreview(await api.previewCourse(payload,template||undefined));
    } catch(err) {setError(err instanceof Error?err.message:"Could not process this course group. Retry to resume safely.");}
    finally {lock.current=false;setBusy(false);onBusy(false);}
  };
  const resume = async (batch:CourseBatch) => {
    if(lock.current) return;
    lock.current=true;setBusy(true);onBusy(true);setError("");
    try {
      const resumed=await api.resumeCourseBatch(batch.batch_id);
      setForm(old=>({...old,...batch.course}));setResult(resumed);void loadRecent();onIssued();
    } catch(err) {setError(err instanceof Error?err.message:"Could not resume the course group.");}
    finally {lock.current=false;setBusy(false);onBusy(false);}
  };
  const download = async (batch:CourseBatch) => {
    setError("");
    try {
      const blob=await api.downloadCourseDocuments(batch.batch_id);
      const url=URL.createObjectURL(blob);const link=document.createElement("a");link.href=url;link.download=`course-${batch.batch_id}.zip`;link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
    } catch(err) {setError(err instanceof Error?err.message:"Could not download the certificates.");}
  };
  return <section className="space-y-6">
    <div className="rounded-3xl border border-white/10 bg-[var(--bg-raised)]/95 p-5 sm:p-7 space-y-5">
      <div><h2 className="text-lg font-bold">Issue certificates for a course group</h2><p className="mt-2 text-sm text-zinc-400">Enter one course’s details and its completing students. {institution} issues an individual certificate to every student in the list.</p></div>
      {error && <p role="alert" className="rounded-xl border border-rose-500/30 bg-rose-500/5 p-3 text-sm text-rose-300">{error}</p>}
      <form onSubmit={event=>{event.preventDefault();void submit(false);}} className="space-y-6">
        <fieldset disabled={frozen} className="space-y-5 disabled:opacity-70">
          <legend className="mb-3 text-xs uppercase tracking-wider text-yellow-400 font-bold">Course and institution details</legend>
          <p className="text-xs text-zinc-400">Issuing institution: <strong className="text-white">{institution}</strong></p>
          <div className="grid sm:grid-cols-2 gap-4">{fields.map(field=><label key={field.key} className="block text-xs text-zinc-400 space-y-1.5">{field.label}<input required type={field.type||"text"} maxLength={field.max} value={form[field.key]} onChange={e=>update(field.key,e.target.value)} className={input} /></label>)}</div>
        </fieldset>
        <fieldset disabled={frozen} className="space-y-3">
          <legend className="mb-3 text-xs uppercase tracking-wider text-yellow-400 font-bold">Completing students</legend>
          <p className="text-xs text-zinc-400">Upload a CSV or paste the student list below. Required: student_name and student_id. Optional: student_email and grade. Up to 200 students per group.</p>
          <label className="block text-xs text-zinc-400">Import student CSV<input type="file" accept=".csv,text/csv" className="block mt-2 text-xs" onChange={async e=>{const file=e.target.files?.[0];e.target.value="";if(!file)return;if(file.size>100000){setError("Student CSV must be under 100 KB.");return;}update("roster",await file.text());}} /></label>
          <label className="block text-xs text-zinc-400">Student CSV<textarea required rows={7} value={form.roster} onChange={e=>update("roster",e.target.value)} className={`${input} block mt-2 font-mono text-xs`} spellCheck={false} /></label>
          <p className="text-xs text-zinc-500">One student per line. Quote values containing commas. Student emails link certificates to student accounts.</p>
        </fieldset>
        <fieldset disabled={frozen} className="space-y-3">
          <legend className="mb-3 text-xs uppercase tracking-wider text-yellow-400 font-bold">University certificate document</legend>
          <a href={api.courseTemplateUrl()} className="inline-block text-sm text-yellow-400 hover:underline">Download editable Word certificate template</a>
          <p className="text-xs text-zinc-400">Use our university DOCX template, or edit it in Word and upload your institution’s design. Keep the placeholders so each student receives their own name, course, certificate ID and verification link. Leave this empty to use the standard template.</p>
          <label className="block text-xs text-zinc-400">Certificate template (DOCX, up to 20 MB)<input ref={templateInput} type="file" accept=".docx" className="block mt-2 text-xs" onChange={e=>{const file=e.target.files?.[0]||null;if(file&&(!/\.docx$/i.test(file.name)||file.size>20*1024*1024)){setError("Choose a Word DOCX template up to 20 MB.");setTemplate(null);setPreview(null);e.target.value="";return;}setTemplate(file);setPreview(null);setError("");}} /></label>
          <p className="text-[11px] text-zinc-500">For legacy DOC files, save as DOCX in Word first. A shared PDF cannot be personalized for every student; individual PDF/DOC originals can still be issued in single-student mode.</p>
          <details className="text-xs text-zinc-400"><summary className="cursor-pointer">Supported document placeholders</summary><p className="mt-2 font-mono break-words">{"{{institution_name}} {{department}} {{student_name}} {{student_id}} {{course_name}} {{course_code}} {{cohort}} {{course_start}} {{completion_date}} {{duration}} {{grade}} {{signatory_name}} {{signatory_title}} {{issue_date}} {{cert_id}} {{verification_url}}"}</p></details>
        </fieldset>
        {!result && <button type="submit" disabled={busy} className="rounded-xl border border-yellow-400/30 text-yellow-400 px-5 py-3 text-sm font-bold disabled:opacity-50">{busy?"Processing course group…":"Review course and student list"}</button>}
      </form>
      {preview && !result && <div className="space-y-4 border-t border-white/10 pt-5">
        <h3 className="font-bold">Review {preview.total} students · {form.course_name}</h3>
        <p className="text-xs text-zinc-400">Each student will receive a separate Word certificate, registry record and blockchain anchor. Issue only for students who completed this course.</p>
        <div className="overflow-x-auto max-h-72"><table className="w-full text-left text-xs"><thead className="text-zinc-400"><tr><th className="py-2">Student</th><th>ID</th><th>Email</th><th>Grade</th></tr></thead><tbody>{preview.students.map(student=><tr key={student.student_id} className="border-t border-white/5"><td className="py-2 pr-3">{student.student_name}</td><td className="pr-3">{student.student_id}</td><td className="pr-3">{student.student_email||"—"}</td><td>{student.grade||"—"}</td></tr>)}</tbody></table></div>
        <button type="button" disabled={busy} onClick={()=>void submit(true)} className="rounded-xl bg-yellow-400 text-black px-5 py-3 text-sm font-bold disabled:opacity-50">{busy?"Issuing certificates one by one…":`Issue ${preview.total} university certificates`}</button>
        {busy&&<p role="status" className="text-xs text-zinc-400">Keep this page open. If the connection fails, retry the same group to resume without issuing duplicates.</p>}
      </div>}
      {result && <div className="space-y-4 border-t border-white/10 pt-5">
        <h3 className="font-bold text-yellow-400">{result.issued_count} of {result.students.length} certificates issued</h3>
        <ul className="text-xs space-y-2 max-h-72 overflow-y-auto">{result.students.map(student=><li key={student.student_id} className="border-b border-white/5 pb-2 flex flex-wrap justify-between gap-2"><span>{student.student_name} · {student.student_id}</span><span>{student.status}{student.error&&` — ${student.error}`} {student.verification_url&&<a href={student.verification_url} target="_blank" rel="noreferrer" className="text-yellow-400 ml-2">Verify certificate</a>}</span></li>)}</ul>
        <div className="flex flex-wrap gap-3"><button type="button" onClick={()=>void download(result)} className="rounded-xl bg-yellow-400 text-black px-4 py-2 text-xs font-bold">Download issued certificates ZIP</button>
          {result.status!=="Issued"&&<button type="button" disabled={busy} onClick={()=>void resume(result)} className="text-yellow-400 text-xs">{busy?"Resuming…":"Retry failed students"}</button>}
          <button type="button" disabled={busy} onClick={()=>{setResult(null);setPreview(null);setTemplate(null);setError("");setForm(old=>({...old,roster:initialRoster}));requestId.current="";if(templateInput.current)templateInput.current.value="";}} className="text-zinc-400 text-xs">Start another course group</button></div>
      </div>}
    </div>
    {recent.length>0&&<div className="rounded-2xl border border-white/10 p-5 space-y-3"><h3 className="text-sm font-bold">Recently issued course groups</h3>{recent.map(batch=><div key={batch.batch_id} className="flex flex-wrap justify-between gap-3 text-xs border-t border-white/5 pt-3"><span>{batch.course.course_name} · {batch.course.cohort} · {batch.issued_count||0}/{batch.students.length} issued</span><span className="flex gap-3"><button type="button" onClick={()=>void download(batch)} className="text-yellow-400">Download certificates</button>{batch.status!=="Issued"&&<button disabled={busy} type="button" onClick={()=>void resume(batch)} className="text-yellow-400">Resume failed students</button>}</span></div>)}</div>}
  </section>;
}
