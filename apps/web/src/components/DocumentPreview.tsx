"use client";

import React, { useState, useEffect } from "react";
import {
  FileText,
  Maximize2,
  ZoomIn,
  ZoomOut,
  FileCheck2,
  Download,
  Eye,
  Sparkles,
} from "lucide-react";
import dynamic from "next/dynamic";

const FullscreenDocumentViewer = dynamic(
  () => import("./FullscreenDocumentViewer"),
  { ssr: false }
);

interface DocumentPreviewProps {
  file?: File | Blob | null;
  fileUrl?: string | null;
  fileName?: string;
  fileSize?: number;
  fileType?: string;
  isProcessing?: boolean;
  extractedBoxes?: Array<{
    field: string;
    label: string;
    box: [number, number, number, number];
  }>;
  onOpenFullscreen?: () => void;
  className?: string;
}

export default function DocumentPreview({
  file,
  fileUrl,
  fileName,
  fileSize,
  fileType,
  isProcessing = false,
  extractedBoxes = [],
  className = "",
}: DocumentPreviewProps) {
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [localUrl, setLocalUrl] = useState<string | null>(null);
  const [previewZoom, setPreviewZoom] = useState(1);

  const resolvedName = fileName || (file instanceof File ? file.name : "Uploaded Certificate");
  const resolvedSize = fileSize || (file instanceof File ? file.size : 0);
  const resolvedType = fileType || (file instanceof File ? file.type : "");

  const isPdf =
    resolvedType.toLowerCase().includes("pdf") ||
    resolvedName.toLowerCase().endsWith(".pdf");
  const isWord = /\.docx?$/i.test(resolvedName);

  // Create clean object URLs with auto revocation
  useEffect(() => {
    if (fileUrl) {
      setLocalUrl(fileUrl);
      return;
    }

    if (file) {
      const url = URL.createObjectURL(file);
      setLocalUrl(url);
      return () => {
        URL.revokeObjectURL(url);
        setLocalUrl(null);
      };
    }
  }, [file, fileUrl]);

  return (
    <>
      <div
        className={`rounded-3xl bg-[var(--bg-raised)]/95  border border-white/[0.08] shadow-2xl p-4 sm:p-5 flex flex-col justify-between overflow-hidden relative group ${className}`}
      >
        {/* Subtle corner light */}
        <div className="absolute top-0 right-0 w-32 h-32 bg-yellow-400/[0.03] rounded-full blur-2xl pointer-events-none" />

        {/* Top Header Information */}
        <div className="flex items-center justify-between gap-3 pb-3 border-b border-white/[0.06] relative z-10">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="w-8 h-8 rounded-xl bg-yellow-400/10 border border-yellow-400/20 text-yellow-400 flex items-center justify-center flex-shrink-0">
              <FileText className="w-4 h-4" />
            </div>
            <div className="min-w-0">
              <h4 className="text-xs font-extrabold text-white truncate max-w-[180px] sm:max-w-[220px]">
                {resolvedName}
              </h4>
              <p className="text-[10px] font-mono text-zinc-400">
                {isPdf ? "PDF Document" : isWord ? "Word Document" : "Image"} • {(resolvedSize / 1024).toFixed(1)} KB
              </p>
            </div>
          </div>

          <button
            onClick={() => setIsFullscreen(true)}
            className="px-2.5 py-1.5 rounded-xl bg-white/[0.04] hover:bg-yellow-400/10 border border-white/[0.08] hover:border-yellow-400/30 text-zinc-300 hover:text-yellow-400 text-[11px] font-semibold inline-flex items-center gap-1.5 transition-colors"
            title="Open Document Fullscreen"
          >
            <Maximize2 className="w-3.5 h-3.5" />
            <span className="hidden sm:inline">Fullscreen</span>
          </button>
        </div>

        {/* Document Thumbnail / Viewport */}
        <div className="relative my-3 rounded-2xl bg-[var(--bg-surface)] border border-white/[0.06] overflow-hidden min-h-[220px] max-h-[300px] flex items-center justify-center group/view">
          {/* Laser Scanner animation during OCR processing */}
          {isProcessing && <div className="laser-scanner" />}

          {localUrl ? (
            isPdf ? (
              <div className="w-full h-[260px] relative overflow-hidden flex items-center justify-center bg-[var(--bg-surface)]">
                <iframe
                  src={`${localUrl}#toolbar=0&navpanes=0`}
                  title="PDF Preview"
                  className="w-full h-full border-0 pointer-events-none select-none opacity-90 group-hover/view:opacity-100 transition-opacity"
                />
                <div
                  onClick={() => setIsFullscreen(true)}
                  className="absolute inset-0 bg-black/20 hover:bg-black/10 cursor-pointer flex items-center justify-center transition-colors"
                >
                  <div className="px-3 py-1.5 rounded-xl bg-black/70  border border-white/20 text-white text-[11px] font-semibold opacity-0 group-hover/view:opacity-100 transition-opacity inline-flex items-center gap-1.5 shadow-lg">
                    <Eye className="w-3.5 h-3.5 text-yellow-400" />
                    <span>Click to Expand PDF</span>
                  </div>
                </div>
              </div>
            ) : isWord ? (
              <div className="p-8 text-center space-y-3 text-zinc-400"><FileText className="w-10 h-10 mx-auto text-yellow-400" /><p className="text-sm">Word certificate</p><p className="text-xs">The original file is checked against its issued fingerprint.</p><a className="text-yellow-400 text-xs" href={localUrl} download={resolvedName}>Download to open in Word</a></div>
            ) : (
              <div
                onClick={() => setIsFullscreen(true)}
                className="w-full h-[260px] relative overflow-hidden flex items-center justify-center p-2 cursor-pointer"
              >
                <img
                  src={localUrl}
                  alt={resolvedName}
                  className="max-h-full max-w-full object-contain rounded-lg transition-transform duration-300 group-hover/view:scale-[1.02]"
                />

                {/* OCR Highlighting Bounding Boxes if available */}
                {extractedBoxes.map((box, idx) => {
                  const [ymin, xmin, ymax, xmax] = box.box;
                  return (
                    <div
                      key={idx}
                      className="absolute border border-yellow-400 bg-yellow-400/10 rounded pointer-events-none"
                      style={{
                        top: `${ymin * 100}%`,
                        left: `${xmin * 100}%`,
                        width: `${(xmax - xmin) * 100}%`,
                        height: `${(ymax - ymin) * 100}%`,
                      }}
                    />
                  );
                })}

                <div className="absolute inset-0 bg-black/10 hover:bg-black/0 transition-colors flex items-center justify-center">
                  <div className="px-3 py-1.5 rounded-xl bg-black/70  border border-white/20 text-white text-[11px] font-semibold opacity-0 group-hover/view:opacity-100 transition-opacity inline-flex items-center gap-1.5 shadow-lg">
                    <Eye className="w-3.5 h-3.5 text-yellow-400" />
                    <span>Inspect Document</span>
                  </div>
                </div>
              </div>
            )
          ) : (
            <div className="p-8 text-center space-y-2 text-zinc-500">
              <FileText className="w-8 h-8 mx-auto text-zinc-600" />
              <p className="text-[11px] font-mono">No document loaded</p>
            </div>
          )}
        </div>

        {/* Bottom Metadata & Controls */}
        <div className="flex items-center justify-between text-[11px] font-mono text-zinc-400 pt-2 border-t border-white/[0.06]">
          <span className="flex items-center gap-1 text-emerald-400">
            <FileCheck2 className="w-3.5 h-3.5" />
            <span>Document Ingested</span>
          </span>

          <button
            onClick={() => setIsFullscreen(true)}
            className="text-zinc-400 hover:text-yellow-400 transition-colors inline-flex items-center gap-1"
          >
            <span>[ Open Fullscreen ]</span>
          </button>
        </div>
      </div>

      {/* Fullscreen Document Viewer Modal */}
      <FullscreenDocumentViewer
        isOpen={isFullscreen}
        onClose={() => setIsFullscreen(false)}
        file={file}
        fileUrl={localUrl}
        fileName={resolvedName}
        fileType={resolvedType}
        extractedBoxes={extractedBoxes}
      />
    </>
  );
}
