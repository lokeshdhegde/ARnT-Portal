"use client";

import React, { useState, useRef, DragEvent, ChangeEvent } from "react";
import {
  UploadCloud,
  FileText,
  CheckCircle2,
  AlertTriangle,
  XCircle,
  FileCheck,
  RefreshCw,
  Sparkles,
  ShieldCheck,
} from "lucide-react";

export type UploadState =
  | "idle"
  | "hover"
  | "uploading"
  | "ocr_processing"
  | "verifying"
  | "completed"
  | "failed";

interface UploadZoneProps {
  onFileSelected: (file: File) => void;
  onFilesSelected?: (files: File[]) => void;
  multiple?: boolean;
  uploadState?: UploadState;
  progressPercent?: number;
  errorMessage?: string | null;
  selectedFile?: File | null;
  onReset?: () => void;
}

export default function UploadZone({
  onFileSelected,
  onFilesSelected,
  multiple = false,
  uploadState = "idle",
  progressPercent = 0,
  errorMessage = null,
  selectedFile = null,
  onReset,
}: UploadZoneProps) {
  const [isDragging, setIsDragging] = useState(false);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  // Section 11: Object URL management with strict revocation to prevent memory leaks
  React.useEffect(() => {
    if (selectedFile && selectedFile.type.startsWith("image/")) {
      const url = URL.createObjectURL(selectedFile);
      setPreviewUrl(url);
      return () => {
        URL.revokeObjectURL(url);
        setPreviewUrl(null);
      };
    } else {
      setPreviewUrl(null);
    }
  }, [selectedFile]);

  const handleDragOver = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    if (isBusy) return;
    setIsDragging(true);
  };

  const handleDragLeave = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragging(false);
  };

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragging(false);
    if (isBusy) return;
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      if (multiple && onFilesSelected) onFilesSelected(Array.from(e.dataTransfer.files));
      else onFileSelected(e.dataTransfer.files[0]);
    }
  };

  const handleFileInputChange = (e: ChangeEvent<HTMLInputElement>) => {
    if (isBusy) return;
    if (e.target.files && e.target.files.length > 0) {
      if (multiple && onFilesSelected) onFilesSelected(Array.from(e.target.files));
      else onFileSelected(e.target.files[0]);
      e.target.value = "";
    }
  };

  const isBusy =
    uploadState === "uploading" ||
    uploadState === "ocr_processing" ||
    uploadState === "verifying";

  return (
    <div className="w-full relative group">
      <div
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
        onClick={() => !isBusy && fileInputRef.current?.click()}
        className={`relative w-full rounded-3xl p-8 sm:p-12 text-center transition-all duration-300 overflow-hidden cursor-pointer border ${
          isDragging
            ? "border-yellow-400 bg-yellow-400/[0.06] shadow-[0_0_50px_rgba(250,204,21,0.25)] scale-[1.008]"
            : isBusy
            ? "border-yellow-400/40 bg-[var(--bg-raised)]/95 cursor-wait shadow-2xl"
            : uploadState === "completed"
            ? "border-emerald-500/40 bg-emerald-500/[0.04] shadow-[0_0_40px_rgba(16,185,129,0.15)]"
            : uploadState === "failed"
            ? "border-rose-500/40 bg-rose-500/[0.04] shadow-[0_0_40px_rgba(244,63,94,0.15)]"
            : "border-white/[0.1] bg-[var(--bg-raised)]/95 hover:border-yellow-400/40 hover:bg-[var(--bg-raised)] shadow-[0_25px_60px_rgba(0,0,0,0.8)]"
        }`}
      >
        <input
          ref={fileInputRef}
          type="file"
          accept={multiple ? ".pdf" : ".pdf,.doc,.docx,.png,.jpg,.jpeg,.webp"}
          multiple={multiple}
          onChange={handleFileInputChange}
          className="hidden"
          disabled={isBusy}
        />

        {/* Ambient Corner Highlights */}
        <div className="absolute top-0 left-0 w-32 h-32 bg-yellow-400/5 rounded-full blur-3xl pointer-events-none" />
        <div className="absolute bottom-0 right-0 w-32 h-32 bg-amber-500/5 rounded-full blur-3xl pointer-events-none" />

        {/* Laser Scanner Beam during OCR & Verification */}
        {isBusy && <div className="laser-scanner" />}

        {/* Upload States Content */}
        <div className="flex flex-col items-center justify-center space-y-4 relative z-10">
          {/* Main Graphic / Icon Container */}
          <div className="relative">
            <div
              className={`w-20 h-20 rounded-3xl flex items-center justify-center transition-transform duration-300 overflow-hidden ${
                isDragging
                  ? "scale-110 bg-yellow-400/20 text-yellow-300 border border-yellow-400/50 shadow-[0_0_30px_rgba(250,204,21,0.3)]"
                  : isBusy
                  ? "bg-yellow-400/10 text-yellow-400 border border-yellow-400/30 animate-pulse"
                  : uploadState === "completed"
                  ? "bg-emerald-500/20 text-emerald-400 border border-emerald-500/40 shadow-[0_0_30px_rgba(16,185,129,0.3)]"
                  : uploadState === "failed"
                  ? "bg-rose-500/20 text-rose-400 border border-rose-500/40"
                  : "bg-white/[0.04] border border-white/[0.1] text-zinc-400 group-hover:text-yellow-400 group-hover:border-yellow-400/40 group-hover:scale-105"
              }`}
            >
              {previewUrl && !isBusy ? (
                <img
                  src={previewUrl}
                  alt="Credential Preview"
                  loading="lazy"
                  className="w-full h-full object-cover rounded-2xl"
                />
              ) : isBusy ? (
                <RefreshCw className="w-9 h-9 animate-spin text-yellow-400" />
              ) : uploadState === "completed" ? (
                <FileCheck className="w-9 h-9 text-emerald-400" />
              ) : uploadState === "failed" ? (
                <XCircle className="w-9 h-9 text-rose-400" />
              ) : (
                <UploadCloud className="w-9 h-9" />
              )}
            </div>

            {/* Glowing Accent Ring */}
            <div className="absolute -inset-2 rounded-3xl border border-yellow-400/10 pointer-events-none opacity-0 group-hover:opacity-100 transition-opacity" />
          </div>

          {/* Heading and Dynamic Status Messaging */}
          <div className="space-y-1.5 max-w-md">
            {isBusy ? (
              <>
                <h3 className="text-lg sm:text-xl font-extrabold text-white tracking-tight">
                  {uploadState === "uploading" && "Ingesting Credential Payload..."}
                  {uploadState === "ocr_processing" && "Performing Multimodal OCR & Layout Analysis..."}
                  {uploadState === "verifying" && "Cross-Verifying Registry & Ledger Integrity..."}
                </h3>
                <p className="text-xs text-yellow-400/90 font-mono font-medium">
                  Read certificate details and check authenticity
                </p>
                {selectedFile && (
                  <p className="text-[11px] text-zinc-400 font-mono truncate max-w-xs mx-auto mt-1">
                    File: {selectedFile.name} ({(selectedFile.size / 1024).toFixed(1)} KB)
                  </p>
                )}
              </>
            ) : uploadState === "completed" ? (
              <>
                <h3 className="text-lg sm:text-xl font-extrabold text-white tracking-tight">
                  Document Evaluated Successfully
                </h3>
                <p className="text-xs text-emerald-400 font-medium">
                  Verification dossier constructed. Click to evaluate another credential.
                </p>
              </>
            ) : uploadState === "failed" ? (
              <>
                <h3 className="text-lg sm:text-xl font-extrabold text-white tracking-tight">
                  Verification Interrupted
                </h3>
                <p className="text-xs text-rose-400 font-medium">
                  {errorMessage || "Document parsing failed. Please verify format."}
                </p>
              </>
            ) : (
              <>
                <h3 className="text-lg sm:text-xl font-extrabold text-white tracking-tight">
                  {multiple ? "Drop PDFs here, or" : "Drop credential here, or"}{" "}
                  <span className="text-yellow-400 underline decoration-yellow-400/50 underline-offset-4">
                    browse files
                  </span>
                </h3>
                <p className="text-xs text-zinc-400">
                  {multiple ? "Choose up to 20 PDFs. Each file is verified one by one (25 MB per file)." : "Supports institutional degrees, transcripts & certificates in PDF, PNG, JPG, WebP format."}
                </p>
              </>
            )}
          </div>

          {/* Format Badges */}
          {!isBusy && uploadState !== "completed" && (
            <div className="flex items-center gap-2 pt-2 text-[10px] font-mono text-zinc-400 flex-wrap justify-center">
              <span className="px-2 py-0.5 rounded-md bg-white/[0.04] border border-white/[0.08]">PDF</span>
              {!multiple && <>
              <span className="px-2 py-0.5 rounded-md bg-white/[0.04] border border-white/[0.08]">DOC / DOCX</span>
              <span className="px-2 py-0.5 rounded-md bg-white/[0.04] border border-white/[0.08]">PNG</span>
              <span className="px-2 py-0.5 rounded-md bg-white/[0.04] border border-white/[0.08]">JPG</span>
              </>}
              <span className="px-2 py-0.5 rounded-md bg-white/[0.04] border border-white/[0.08]">Max 25MB</span>
            </div>
          )}

          {/* Re-upload button if completed */}
          {uploadState === "completed" && onReset && (
            <button
              onClick={(e) => {
                e.stopPropagation();
                onReset();
              }}
              className="mt-2 px-4 py-1.5 rounded-xl bg-white/[0.08] hover:bg-white/[0.14] text-xs font-semibold text-zinc-200 transition-colors inline-flex items-center gap-1.5"
            >
              <RefreshCw className="w-3.5 h-3.5 text-yellow-400" />
              <span>Upload Another Document</span>
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
