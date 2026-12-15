"use client";

import React, { useState, useRef, useEffect } from "react";
import { UploadCloud, Search, Fingerprint, Globe, RefreshCw, QrCode } from "lucide-react";
import { api, ApiError, VerificationResult, VerificationJob, DBRecord } from "@/lib/api";
import { useRecords } from "@/context/RecordsContext";
import { useSettings } from "@/context/SettingsContext";
import { useToast } from "@/context/ToastContext";
import VerificationFlowVisualizer from "@/components/VerificationFlowVisualizer";
import UploadZone, { UploadState } from "@/components/UploadZone";
import DocumentPreview from "@/components/DocumentPreview";
import VerificationResultCard from "@/components/VerificationResultCard";
import dynamic from "next/dynamic";
const QrScanner = dynamic(() => import("@/components/QrScanner"));

const BATCH_HISTORY_KEY = "artportal_verification_jobs";

type Tab = "upload" | "id" | "hash" | "url" | "scan";

const TABS: { id: Tab; label: string }[] = [
  { id: "upload", label: "Document Upload" },
  { id: "id", label: "Credential ID" },
  { id: "hash", label: "SHA-256 Hash" },
  { id: "url", label: "Issuer Link" },
  { id: "scan", label: "Scan QR" },
];

// The credential a result describes: registry checks return `certificate`, document reads
// `extracted_fields`, platform checks `scraped_data`
function recordFromResult(data: VerificationResult, query = ""): DBRecord {
  if (data.persisted_record) return data.persisted_record;
  const cert = data.certificate || {};
  const fields = data.extracted_fields || {};
  const scraped = data.scraped_data || {};
  return {
    cert_id: cert.cert_id || fields.cert_id || data.record_id || query,
    cert_hash: cert.cert_hash || data.doc_hash,
    student_name: cert.student_name || fields.name || scraped.student_name,
    course_name: cert.course_name || fields.course || scraped.course_name,
    institution_name: cert.institution_name || fields.issuer || fields.platform || data.source,
    platform: fields.platform || data.source,
    issue_date: cert.issue_date || fields.date || scraped.issue_date,
    grade: cert.grade,
    tx_hash: cert.tx_hash,
    status: data.verdict,
    is_revoked: data.verdict === "REVOKED",
    confidence_score: data.confidence_score,
    comparison: data.comparison,
    verification_link_opened: data.verification_link_opened || fields.verification_url || data.verification_url,
    verified_at: new Date().toISOString(),
  };
}

function errorText(err: unknown, fallback: string): string {
  return err instanceof Error && err.message ? err.message : fallback;
}

// A lookup that finds nothing answers 404 with a NOT_FOUND verdict, shown like any other result
function notFoundVerdict(err: unknown): VerificationResult | null {
  return err instanceof ApiError && err.status === 404 && typeof err.body.verdict === "string"
    ? (err.body as unknown as VerificationResult)
    : null;
}

export default function HomePage() {
  const { addOrUpdateRecord, refreshRecords, reverifyRecord } = useRecords();
  const { settings } = useSettings();
  const { showToast } = useToast();

  const [activeTab, setActiveTab] = useState<Tab>("upload");
  const [uploadState, setUploadState] = useState<UploadState>("idle");
  const [currentStep, setCurrentStep] = useState<number>(0);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  // The latest result or error, and the tab that produced it
  const [result, setResult] = useState<{ tab: Tab; data: VerificationResult; record: DBRecord } | null>(null);
  const [error, setError] = useState<{ tab: Tab; message: string } | null>(null);

  const [certIdInput, setCertIdInput] = useState("");
  const [hashInput, setHashInput] = useState("");
  const [urlInput, setUrlInput] = useState("");
  const [isQuerying, setIsQuerying] = useState(false);
  const [isReverifying, setIsReverifying] = useState(false);

  const [batchJob, setBatchJob] = useState<VerificationJob | null>(null);
  const [jobHistory, setJobHistory] = useState<string[]>([]);
  const [batchActionPending, setBatchActionPending] = useState(false);
  useEffect(() => {
    let active = true;
    try {
      const ids = JSON.parse(localStorage.getItem(BATCH_HISTORY_KEY) || "[]") as string[];
      setJobHistory(ids);
      if (ids[0]) {
        void api.getVerificationJob(ids[0]).then(job => {
          if (active) setBatchJob(current => current ?? job);
        }).catch(() => {});
      }
    } catch { localStorage.removeItem(BATCH_HISTORY_KEY); }
    return () => { active = false; };
  }, []);
  useEffect(() => {
    if (!batchJob || batchJob.status === "done") return;
    const timer = setInterval(() => {
      void api.getVerificationJob(batchJob.id).then(job => {
        setBatchJob(current => current?.id === job.id ? job : current);
        if (job.status === "done") void refreshRecords(true);
      }).catch(() => {});
    }, 2000);
    return () => clearInterval(timer);
  }, [batchJob?.id, batchJob?.status, refreshRecords]);

  const runBatchAction = async (action: () => Promise<void>, errorTitle: string) => {
    setBatchActionPending(true);
    try {
      await action();
    } catch (err) {
      showToast(errorTitle, errorText(err, "Try again."), "error");
    } finally {
      setBatchActionPending(false);
    }
  };

  const clearBatchHistory = async () => {
    const jobs = await Promise.all(jobHistory.map(async id => {
      try {
        return await api.getVerificationJob(id);
      } catch (err) {
        if (err instanceof ApiError && err.status === 404) return null;
        throw err;
      }
    }));
    const removableIds = new Set(jobHistory.filter((_, index) => {
      const job = jobs[index];
      return !job || (job.status === "done" &&
        !job.files.some(file => file.status === "queued" || file.status === "processing"));
    }));
    if (!removableIds.size) {
      showToast("No completed batches to clear", "Active batches stay in the list.", "info");
      return;
    }

    const remainingJob = jobs.find(job => job && !removableIds.has(job.id)) ?? null;
    setJobHistory(previous => {
      const ids = previous.filter(id => !removableIds.has(id));
      if (ids.length) localStorage.setItem(BATCH_HISTORY_KEY, JSON.stringify(ids));
      else localStorage.removeItem(BATCH_HISTORY_KEY);
      return ids;
    });
    setBatchJob(current => current && removableIds.has(current.id) ? remainingJob : current);
    showToast("Batch history cleared", "Completed batches were removed from this browser.", "success");
  };

  const [queue, setQueue] = useState<Array<{file: File; status: string; data?: VerificationResult; error?: string}>>([]);
  const [queueRunning, setQueueRunning] = useState(false);
  const queueLock = useRef(false);
  const stopQueue = useRef(false);
  const mounted = useRef(true);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; stopQueue.current = true; }; }, []);

  const uploadSectionRef = useRef<HTMLDivElement | null>(null);

  const scrollToVerify = (tab: Tab) => {
    setActiveTab(tab);
    uploadSectionRef.current?.scrollIntoView({ behavior: "smooth" });
  };

  const showResult = (tab: Tab, data: VerificationResult, query = "") => {
    const record = recordFromResult(data, query);
    setCurrentStep(6);
    setResult({ tab, data, record });
    return record;
  };

  const startQuery = (step: number) => {
    setIsQuerying(true);
    setError(null);
    setResult(null);
    setCurrentStep(step);
  };

  const failQuery = (tab: Tab, title: string, message: string) => {
    setCurrentStep(0);
    setError({ tab, message });
    showToast(title, message, "error");
  };

  // 1. File Upload Evaluation Pipeline
  const handleFileUpload = async (file: File) => {
    if (!file) return null;

    setSelectedFile(file);
    setUploadState("uploading");
    setCurrentStep(1);
    setError(null);
    setResult(null);

    const tOcr = setTimeout(() => {
      setUploadState("ocr_processing");
      setCurrentStep(2);
    }, 400);

    const tVerify = setTimeout(() => {
      setUploadState("verifying");
      setCurrentStep(4);
    }, 900);

    try {
      const data = await api.evaluateCertificate(file, settings.extractionEngine, settings.freshCertificateChecks);
      clearTimeout(tOcr);
      clearTimeout(tVerify);
      setUploadState("completed");
      const record = showResult("upload", data);

      // Only records the backend actually saved belong in the records list
      if (data.persisted_record) addOrUpdateRecord(record);
      if (!queueLock.current) void refreshRecords(true);

      showToast(
        data.verdict === "VERIFIED" ? "Certificate Verified" : "Verification Completed",
        `${record.student_name || "Name not read"} • ${record.course_name || "Course not read"}`,
        data.verdict === "VERIFIED" ? "success" : "warning"
      );
      return data;
    } catch (err) {
      clearTimeout(tOcr);
      clearTimeout(tVerify);
      setUploadState("failed");
      const message = errorText(err, "Failed to evaluate credential document.");
      failQuery("upload", "Verification Error", message);
      return { error: message };
    }
  };

  const handleSelectedFiles = async (files: File[]) => {
    if (queueLock.current || isReverifying || !files.length) return;
    if (files.length > 1 && settings.multiPdfUpload) {
      if (files.length > 20 || files.some(file => file.size === 0 || file.size > 25 * 1024 * 1024 || !/\.pdf$/i.test(file.name))) {
        showToast("Invalid batch", "Choose up to 20 nonempty PDFs, each up to 25 MB.", "warning");
        return;
      }
      queueLock.current = true;
      try {
        const job = await api.createVerificationJob(files, settings.extractionEngine, settings.freshCertificateChecks);
        setJobHistory(previous => {
          const ids = [job.id, ...previous.filter(id => id !== job.id)].slice(0, 10);
          localStorage.setItem(BATCH_HISTORY_KEY, JSON.stringify(ids));
          return ids;
        });
        setBatchJob(job);
        setQueue([]);
        showToast("Batch started", "Verification continues after you leave this page.", "success");
      } catch (err) {
        showToast("Batch upload failed", errorText(err, "Could not start verification."), "error");
      } finally {
        queueLock.current = false;
      }
      return;
    }
    if (files.length > 20) { showToast("Too many files", "Select up to 20 PDFs at a time.", "warning"); return; }
    queueLock.current = true;
    stopQueue.current = false;
    setQueueRunning(true);
    const batch = files.map(file => ({file, status: "Queued"}));
    setQueue(batch);
    const update = (index: number, changes: Partial<(typeof queue)[number]>) => {
      if (mounted.current) setQueue(previous => previous.map((item, i) => i === index ? {...item, ...changes} : item));
    };
    try {
      for (let index = 0; index < batch.length; index++) {
        if (stopQueue.current || !mounted.current) {
          for (let pending = index; pending < batch.length; pending++) update(pending, {status: "Cancelled"});
          break;
        }
        const file = batch[index].file;
        if (file.size === 0 || file.size > 25 * 1024 * 1024 || (settings.multiPdfUpload && !/\.pdf$/i.test(file.name))) {
          update(index, {status: "Error", error: "Choose a nonempty PDF up to 25 MB."});
          continue;
        }
        update(index, {status: "Verifying"});
        const outcome = await handleFileUpload(file);
        if (outcome && "verdict" in outcome) update(index, {status: outcome.verdict, data: outcome});
        else update(index, {status: "Error", error: outcome?.error || "Verification failed."});
      }
    } finally {
      queueLock.current = false;
      if (mounted.current) { setQueueRunning(false); void refreshRecords(true); }
    }
  };

  // 2. Verify by Credential ID
  const handleVerifyById = async (e?: React.FormEvent) => {
    e?.preventDefault();
    const id = certIdInput.trim();
    if (!id) return;

    startQuery(4);
    try {
      const data = await api.verifyById(id);
      const record = showResult("id", data, id);
      addOrUpdateRecord(record);
      refreshRecords(true);
      showToast("Verification Successful", `Record retrieved for ID: ${id}`, data.verdict === "VERIFIED" ? "success" : "warning");
    } catch (err) {
      const notFound = notFoundVerdict(err);
      if (notFound) showResult("id", notFound, id);
      else failQuery("id", "Lookup Error", errorText(err, `No record found for '${id}' in registry.`));
    } finally {
      setIsQuerying(false);
    }
  };

  // 3. Verify by SHA-256 Hash
  const handleVerifyByHash = async (e?: React.FormEvent) => {
    e?.preventDefault();
    const hash = hashInput.trim();
    if (!hash) return;

    startQuery(5);
    try {
      const data = await api.verifyByHash(hash);
      const record = showResult("hash", data);
      if (data.certificate) {
        addOrUpdateRecord(record);
        refreshRecords(true);
      }
      showToast("Hash Verified", `Ledger match: ${data.verdict}`, data.verdict === "VERIFIED" ? "success" : "warning");
    } catch (err) {
      failQuery("hash", "Query Error", errorText(err, "Hash verification query failed."));
    } finally {
      setIsQuerying(false);
    }
  };

  // 4. Verify by Official URL
  const handleVerifyByUrl = async (e?: React.FormEvent) => {
    e?.preventDefault();
    const url = urlInput.trim();
    if (!url) return;

    startQuery(4);
    try {
      const data = await api.verifyByUrl(url, settings.extractionEngine);
      showResult("url", { ...data.verification, verification_link_opened: data.verification.verification_link_opened || url });
      showToast("URL Checked", `Result: ${data.verdict}`, data.verdict === "VERIFIED" ? "success" : "warning");
    } catch (err) {
      failQuery("url", "URL Verification Failed", errorText(err, "URL verification failed."));
    } finally {
      setIsQuerying(false);
    }
  };

  // 5. Scan a QR code (camera snapshot, photo, screenshot or PDF)
  const handleQrImage = async (image: File): Promise<boolean> => {
    startQuery(4);
    try {
      const data = await api.scanQr(image);
      showResult("scan", data);
      if (data.persisted_record) addOrUpdateRecord(data.persisted_record);
      refreshRecords(true);
      showToast("QR Code Checked", `Result: ${data.verdict}`, data.verdict === "VERIFIED" ? "success" : "warning");
      return true;
    } catch (err) {
      const notFound = notFoundVerdict(err);
      if (notFound) {
        showResult("scan", notFound);
        return true;
      }
      failQuery("scan", "QR Scan Failed", errorText(err, "Could not verify the QR code."));
      return false;
    } finally {
      setIsQuerying(false);
    }
  };

  // Verify Again: re-runs the check for the credential on screen (never creates duplicates)
  const handleVerifyAgain = async () => {
    if (!result) return;

    setIsReverifying(true);
    setCurrentStep(4);
    showToast("Re-verifying Credential", "Querying authoritative ledger...", "info");

    try {
      const fresh = await reverifyRecord(result.record);
      setCurrentStep(6);
      setResult((prev) => prev && { ...prev, data: fresh, record: recordFromResult(fresh) });
      showToast("Verification Refreshed", `Status confirmed: ${fresh.verdict}`, fresh.verdict === "VERIFIED" ? "success" : "warning");
    } catch (err) {
      showToast("Re-verification Notice", errorText(err, "Unable to refresh verification."), "error");
    } finally {
      setIsReverifying(false);
    }
  };

  const resetAll = () => {
    if (queueLock.current) return;
    setQueue([]);
    setSelectedFile(null);
    setUploadState("idle");
    setCurrentStep(0);
    setResult(null);
    setError(null);
    setCertIdInput("");
    setHashInput("");
    setUrlInput("");
  };

  const isBusy = uploadState === "uploading" || uploadState === "ocr_processing" || uploadState === "verifying";

  const resultCard = (tab: Tab) =>
    result?.tab === tab && (
      <VerificationResultCard
        result={result.data}
        record={result.record}
        onVerifyAgain={handleVerifyAgain}
        isReverifying={isReverifying}
      />
    );

  return (
    <div className="space-y-10 py-4">
      {/* Hero Headline & Subtitle */}
      <section className="text-center space-y-4 pt-4 pb-2 max-w-4xl mx-auto">
        <div className="inline-flex items-center gap-2 px-3.5 py-1 rounded-full bg-white/[0.04] border border-white/[0.08]  text-xs font-mono text-zinc-300">
          <span className="w-1.5 h-1.5 rounded-full bg-yellow-400 animate-pulse shadow-[0_0_8px_#facc15]" />
          <span>CRYPTOGRAPHIC CREDENTIAL PROTOCOL</span>
        </div>

        <h1 className="font-extrabold tracking-tight text-white leading-tight break-words" style={{fontSize: `clamp(32px, 8vw, ${settings.headlineSize}px)`}}>
          {settings.headlineText || (!settings.headlineAccent ? "Trust," : "")} <span className="shimmer-gold-text">{settings.headlineAccent || (!settings.headlineText ? "verified." : "")}</span>
        </h1>

        <p className="text-sm sm:text-base text-zinc-400 max-w-2xl mx-auto leading-relaxed font-normal">
          Verify academic credentials against issuer records and the blockchain.
        </p>

        {/* Hero Quick CTA Buttons */}
        <div className="flex items-center justify-center gap-3 pt-2 flex-wrap">
          <button
            onClick={() => scrollToVerify("upload")}
            className="px-6 py-3 rounded-2xl bg-yellow-400 hover:bg-yellow-300 text-black text-xs font-extrabold transition-all duration-200 shadow-[0_10px_30px_rgba(250,204,21,0.25)] hover:shadow-[0_12px_35px_rgba(250,204,21,0.4)] hover:-translate-y-0.5 inline-flex items-center gap-2"
          >
            <UploadCloud className="w-4 h-4 stroke-[2.5]" />
            <span>Upload Credential</span>
          </button>

          <button
            onClick={() => scrollToVerify("id")}
            className="px-6 py-3 rounded-2xl bg-white/[0.05] hover:bg-white/[0.1] text-white border border-white/[0.1] text-xs font-bold transition-all duration-200 hover:-translate-y-0.5 inline-flex items-center gap-2 "
          >
            <Search className="w-4 h-4 text-zinc-400" />
            <span>Verify by ID</span>
          </button>

          <button
            onClick={() => scrollToVerify("scan")}
            className="px-6 py-3 rounded-2xl bg-white/[0.05] hover:bg-white/[0.1] text-white border border-white/[0.1] text-xs font-bold transition-all duration-200 hover:-translate-y-0.5 inline-flex items-center gap-2 "
          >
            <QrCode className="w-4 h-4 text-zinc-400" />
            <span>Scan QR</span>
          </button>
        </div>
      </section>

      {/* Verification-Engine Pipeline Visualizer */}
      <section className="max-w-5xl mx-auto">
        <VerificationFlowVisualizer
          currentStep={currentStep}
          verdict={result?.data.verdict || null}
          activeData={{
            filename: selectedFile?.name,
            studentName: result?.record.student_name,
            courseName: result?.record.course_name,
            platform: result?.record.platform,
            docHash: result?.record.cert_hash || result?.data.doc_hash,
          }}
        />
      </section>

      {/* Verification Workspace Tabs */}
      <section ref={uploadSectionRef} className="max-w-5xl mx-auto space-y-6">
        <div className="grid grid-cols-3 sm:grid-cols-5 gap-1 p-1 rounded-2xl bg-white/[0.03] border border-white/[0.08]  max-w-2xl mx-auto">
          {TABS.map((tab) => (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id)}
              className={`py-2 px-3 rounded-xl text-xs font-bold transition-all ${
                activeTab === tab.id
                  ? "bg-yellow-400 text-black shadow-md shadow-yellow-500/20"
                  : "text-zinc-400 hover:text-white"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        {/* Tab 1: Split Document Upload Workspace */}
        {activeTab === "upload" && (
          <div>
            {batchJob && <div className="mb-5 rounded-2xl border border-yellow-400/20 bg-[var(--bg-raised)] p-4 space-y-3">
              <div className="flex justify-between gap-3 items-center"><h3 className="text-sm font-bold">Background batch · {batchJob.files.filter(item => !["queued", "processing"].includes(item.status)).length}/{batchJob.files.length}</h3><span className="text-xs text-yellow-400">{batchJob.status}</span></div>
              <p className="text-xs text-zinc-400">Files verify one by one. You can leave and return to this page.</p>
              {jobHistory.length > 1 && (
                <div className="flex gap-2 overflow-x-auto text-xs">
                  {jobHistory.map((id, index) => (
                    <button
                      key={id}
                      type="button"
                      disabled={batchActionPending}
                      className={id === batchJob.id ? "text-yellow-400" : "text-zinc-400"}
                      onClick={() => void runBatchAction(async () => {
                        setBatchJob(await api.getVerificationJob(id));
                      }, "Job unavailable")}
                    >
                      Batch {jobHistory.length - index}
                    </button>
                  ))}
                </div>
              )}
              <div className="flex flex-wrap gap-3 text-xs">
                {batchJob.status !== "done" && (
                  <button
                    type="button"
                    disabled={batchActionPending}
                    className="text-yellow-400 disabled:opacity-50"
                    onClick={() => void runBatchAction(async () => {
                      const job = await api.cancelVerificationJob(batchJob.id);
                      setBatchJob(current => current?.id === job.id ? job : current);
                    }, "Cancel failed")}
                  >
                    Cancel remaining
                  </button>
                )}
                {batchJob.status === "done" && batchJob.files.some(item => item.status === "error") && (
                  <button
                    type="button"
                    disabled={batchActionPending}
                    className="text-yellow-400 disabled:opacity-50"
                    onClick={() => void runBatchAction(async () => {
                      const job = await api.retryVerificationJob(batchJob.id);
                      setBatchJob(current => current?.id === job.id ? job : current);
                    }, "Retry failed")}
                  >
                    Retry failed files
                  </button>
                )}
                <button
                  type="button"
                  disabled={batchActionPending}
                  className="text-zinc-400 hover:text-white disabled:opacity-50"
                  title="Remove completed batches from this browser"
                  onClick={() => void runBatchAction(clearBatchHistory, "Could not clear batch history")}
                >
                  Clear batch history
                </button>
              </div>
              <ul className="space-y-2 max-h-64 overflow-y-auto">{batchJob.files.map((item,index) => <li key={index} className="flex justify-between gap-3 text-xs border-t border-white/5 pt-2"><div className="min-w-0"><p className="truncate">{index+1}. {item.name}</p>{item.error && <p className="text-rose-400">{item.error}</p>}</div><div className="flex gap-3 shrink-0"><span className={item.verdict === "VERIFIED" ? "text-emerald-400" : "text-zinc-400"}>{item.verdict || item.status}</span>{item.record_id && <a className="text-yellow-400" href={`/verify/${encodeURIComponent(item.record_id)}`}>View</a>}</div></li>)}</ul>
            </div>}
            {queue.length > 0 && <div className="mb-5 rounded-2xl border border-white/10 bg-[var(--bg-raised)] p-4 space-y-3">
              <div className="flex justify-between gap-3 items-center"><h3 className="text-sm font-bold">Upload queue · {queue.filter(item => !["Queued", "Verifying"].includes(item.status)).length}/{queue.length}</h3>
                {queueRunning && <button type="button" onClick={() => { stopQueue.current = true; }} className="text-xs text-yellow-400">Cancel remaining</button>}</div>
              {queueRunning && <p className="text-xs text-zinc-400">Verifying one file at a time. Keep this page open. Cancellation finishes the current file first.</p>}
              <ul className="space-y-2 max-h-64 overflow-y-auto">{queue.map((item,index) => <li key={index} className="flex gap-3 justify-between text-xs border-t border-white/5 pt-2">
                <div className="min-w-0"><p className="truncate">{index + 1}. {item.file.name}</p>{item.error && <p className="text-rose-400">{item.error}</p>}</div>
                <div className="flex shrink-0 gap-3 items-start"><span className={item.status === "VERIFIED" ? "text-emerald-400" : "text-zinc-400"}>{item.status}</span>{item.data && <button type="button" disabled={queueRunning || isReverifying} onClick={() => { setSelectedFile(item.file); setUploadState("completed"); setError(null); showResult("upload", item.data!); }} className="text-yellow-400 disabled:opacity-40">View result</button>}</div>
              </li>)}</ul>
            </div>}
            {!selectedFile ? (
              <UploadZone
                onFileSelected={file => { void handleSelectedFiles([file]); }}
                onFilesSelected={files => { void handleSelectedFiles(files); }}
                multiple={settings.multiPdfUpload}
                uploadState={uploadState}
                selectedFile={selectedFile}
                errorMessage={error?.message}
                onReset={resetAll}
              />
            ) : (
              /* Left = compact document preview, right = processing state or result */
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
                <div className="lg:col-span-5 space-y-3">
                  <DocumentPreview
                    file={selectedFile}
                    fileName={selectedFile.name}
                    fileSize={selectedFile.size}
                    fileType={selectedFile.type}
                    isProcessing={isBusy}
                  />

                  <div className="flex justify-center">
                    <button
                      onClick={resetAll}
                      disabled={queueRunning || isReverifying}
                      className="text-xs text-zinc-400 hover:text-yellow-400 transition-colors inline-flex items-center gap-1.5 py-1"
                    >
                      <RefreshCw className="w-3 h-3" />
                      <span>Upload different document</span>
                    </button>
                  </div>
                </div>

                <div className="lg:col-span-7 space-y-4">
                  {isBusy ? (
                    <div className="p-8 rounded-3xl bg-[var(--bg-raised)]/95  border border-yellow-400/30 shadow-2xl space-y-4 text-center">
                      <div className="w-12 h-12 rounded-2xl bg-yellow-400/10 text-yellow-400 border border-yellow-400/30 flex items-center justify-center mx-auto animate-pulse">
                        <RefreshCw className="w-6 h-6 animate-spin" />
                      </div>
                      <div>
                        <h3 className="text-base font-extrabold text-white">
                          {uploadState === "uploading" && "Uploading the certificate..."}
                          {uploadState === "ocr_processing" && "Reading the certificate..."}
                          {uploadState === "verifying" && "Checking it with its issuer..."}
                        </h3>
                        <p className="text-xs text-zinc-400 mt-1 font-mono">
                          Hash on the blockchain • OCR reading, with a vision model's second look when unsure • Issuer's record
                        </p>
                      </div>
                    </div>
                  ) : error?.tab === "upload" ? (
                    <div className="p-6 rounded-3xl bg-rose-500/[0.04] border border-rose-500/40 text-xs text-rose-300">
                      {error.message}
                    </div>
                  ) : (
                    resultCard("upload")
                  )}
                </div>
              </div>
            )}
          </div>
        )}

        {/* Tab 2: Verify by ID Form */}
        {activeTab === "id" && (
          <form
            onSubmit={handleVerifyById}
            className="p-8 rounded-3xl bg-[var(--bg-raised)]/95  border border-white/[0.08] space-y-4 shadow-2xl"
          >
            <div>
              <label className="block text-xs font-mono uppercase text-zinc-400 mb-2 font-bold">
                Enter Authoritative Credential ID
              </label>
              <div className="relative">
                <Search className="absolute left-4 top-1/2 -translate-y-1/2 w-4 h-4 text-zinc-500" />
                <input
                  type="text"
                  value={certIdInput}
                  onChange={(e) => setCertIdInput(e.target.value)}
                  placeholder="e.g. ARTP-DEG-2024-CS001, ARTP-REVOKED-TEST"
                  className="w-full pl-11 pr-4 py-3 rounded-2xl bg-[var(--bg-surface)] border border-white/[0.1] text-white text-xs font-mono placeholder:text-zinc-600 focus:outline-none focus:border-yellow-400 transition-colors"
                />
              </div>
            </div>

            <div className="flex items-center justify-between pt-2">
              <span className="text-[11px] text-zinc-500 font-mono">
                Checks the credential registry and blockchain
              </span>
              <button
                type="submit"
                disabled={isQuerying || !certIdInput.trim()}
                className="px-6 py-2.5 rounded-xl bg-yellow-400 hover:bg-yellow-300 text-black text-xs font-bold transition-colors disabled:opacity-50 inline-flex items-center gap-1.5"
              >
                {isQuerying ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Search className="w-3.5 h-3.5" />}
                <span>{isQuerying ? "Querying..." : "Verify Record"}</span>
              </button>
            </div>
          </form>
        )}

        {/* Tab 3: Verify by SHA-256 Hash */}
        {activeTab === "hash" && (
          <form
            onSubmit={handleVerifyByHash}
            className="p-8 rounded-3xl bg-[var(--bg-raised)]/95  border border-white/[0.08] space-y-4 shadow-2xl"
          >
            <div>
              <label className="block text-xs font-mono uppercase text-zinc-400 mb-2 font-bold">
                Enter Cryptographic SHA-256 Digest
              </label>
              <div className="relative">
                <Fingerprint className="absolute left-4 top-1/2 -translate-y-1/2 w-4 h-4 text-zinc-500" />
                <input
                  type="text"
                  value={hashInput}
                  onChange={(e) => setHashInput(e.target.value)}
                  placeholder="0x..."
                  className="w-full pl-11 pr-4 py-3 rounded-2xl bg-[var(--bg-surface)] border border-white/[0.1] text-white text-xs font-mono placeholder:text-zinc-600 focus:outline-none focus:border-yellow-400 transition-colors"
                />
              </div>
            </div>

            <div className="flex items-center justify-between pt-2">
              <span className="text-[11px] text-zinc-500 font-mono">
                Verifies exact 256-bit hash against anchored ledger
              </span>
              <button
                type="submit"
                disabled={isQuerying || !hashInput.trim()}
                className="px-6 py-2.5 rounded-xl bg-yellow-400 hover:bg-yellow-300 text-black text-xs font-bold transition-colors disabled:opacity-50 inline-flex items-center gap-1.5"
              >
                {isQuerying ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Fingerprint className="w-3.5 h-3.5" />}
                <span>{isQuerying ? "Checking..." : "Verify Hash"}</span>
              </button>
            </div>
          </form>
        )}

        {/* Tab 4: Verify by Official Issuer Link */}
        {activeTab === "url" && (
          <form
            onSubmit={handleVerifyByUrl}
            className="p-8 rounded-3xl bg-[var(--bg-raised)]/95  border border-white/[0.08] space-y-4 shadow-2xl"
          >
            <div>
              <label className="block text-xs font-mono uppercase text-zinc-400 mb-2 font-bold">
                Platform Verification URL
              </label>
              <div className="relative">
                <Globe className="absolute left-4 top-1/2 -translate-y-1/2 w-4 h-4 text-zinc-500" />
                <input
                  type="url"
                  value={urlInput}
                  onChange={(e) => setUrlInput(e.target.value)}
                  placeholder="https://coursera.org/verify/... or https://udemy.com/certificate/..."
                  className="w-full pl-11 pr-4 py-3 rounded-2xl bg-[var(--bg-surface)] border border-white/[0.1] text-white text-xs font-mono placeholder:text-zinc-600 focus:outline-none focus:border-yellow-400 transition-colors"
                />
              </div>
            </div>

            <div className="flex items-center justify-between pt-2">
              <span className="text-[11px] text-zinc-500 font-mono">
                Runs live server-side DOM verification scraper
              </span>
              <button
                type="submit"
                disabled={isQuerying || !urlInput.trim()}
                className="px-6 py-2.5 rounded-xl bg-yellow-400 hover:bg-yellow-300 text-black text-xs font-bold transition-colors disabled:opacity-50 inline-flex items-center gap-1.5"
              >
                {isQuerying ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Globe className="w-3.5 h-3.5" />}
                <span>{isQuerying ? "Inspecting..." : "Verify Link"}</span>
              </button>
            </div>
          </form>
        )}

        {/* Tab 5: Scan a QR code */}
        {activeTab === "scan" && <QrScanner onImage={handleQrImage} busy={isQuerying} />}

        {activeTab !== "upload" && error?.tab === activeTab && (
          <p className="p-4 rounded-2xl bg-rose-500/[0.06] border border-rose-500/30 text-xs text-rose-300">{error.message}</p>
        )}
        {activeTab !== "upload" && resultCard(activeTab)}
      </section>
    </div>
  );
}
