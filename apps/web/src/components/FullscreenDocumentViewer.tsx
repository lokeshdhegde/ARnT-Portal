"use client";

import React, { useState, useEffect, useCallback } from "react";
import {
  X,
  ZoomIn,
  ZoomOut,
  Maximize2,
  RotateCw,
  Download,
  FileText,
  ChevronLeft,
  ChevronRight,
  ExternalLink,
} from "lucide-react";

interface FullscreenDocumentViewerProps {
  isOpen: boolean;
  onClose: () => void;
  file?: File | Blob | null;
  fileUrl?: string | null;
  fileName?: string;
  fileType?: string;
  extractedBoxes?: Array<{
    field: string;
    label: string;
    box: [number, number, number, number]; // [ymin, xmin, ymax, xmax] normalized 0-1
  }>;
}

export default function FullscreenDocumentViewer({
  isOpen,
  onClose,
  file,
  fileUrl,
  fileName = "Document",
  fileType = "",
  extractedBoxes = [],
}: FullscreenDocumentViewerProps) {
  const [zoom, setZoom] = useState(1);
  const [rotation, setRotation] = useState(0);
  const [currentPage, setCurrentPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [localUrl, setLocalUrl] = useState<string | null>(null);

  const isPdf =
    fileType.toLowerCase().includes("pdf") ||
    fileName.toLowerCase().endsWith(".pdf") ||
    (file && file.type === "application/pdf");
  const isWord = /\.docx?$/i.test(fileName);

  // Create and clean up object URLs reliably
  useEffect(() => {
    if (!isOpen) return;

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
  }, [file, fileUrl, isOpen]);

  // Keyboard shortcut listener for ESC, +, -, 0, and Arrow keys
  useEffect(() => {
    if (!isOpen) return;

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
      } else if (e.key === "+" || e.key === "=") {
        setZoom((z) => Math.min(z + 0.25, 3));
      } else if (e.key === "-" || e.key === "_") {
        setZoom((z) => Math.max(z - 0.25, 0.5));
      } else if (e.key === "0") {
        setZoom(1);
        setRotation(0);
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, onClose]);

  // Reset transform on open
  useEffect(() => {
    if (isOpen) {
      setZoom(1);
      setRotation(0);
    }
  }, [isOpen]);

  if (!isOpen) return null;

  const handleDownload = () => {
    if (!localUrl) return;
    const a = document.createElement("a");
    a.href = localUrl;
    a.download = fileName || "document";
    a.click();
  };

  return (
    <div
      className="fixed inset-0 z-50 flex flex-col bg-black/95  animate-in fade-in duration-200"
      role="dialog"
      aria-modal="true"
      aria-label="Document Fullscreen Viewer"
    >
      {/* Top Floating Glass Control Bar */}
      <div className="flex items-center justify-between px-4 sm:px-6 py-3.5 border-b border-white/[0.1] bg-[var(--bg-surface)]/95 ">
        {/* Document Info */}
        <div className="flex items-center gap-3 min-w-0">
          <div className="w-8 h-8 rounded-xl bg-yellow-400/10 border border-yellow-400/20 text-yellow-400 flex items-center justify-center flex-shrink-0">
            <FileText className="w-4 h-4" />
          </div>
          <div className="min-w-0">
            <h2 className="text-xs sm:text-sm font-extrabold text-white truncate max-w-xs sm:max-w-md">
              {fileName}
            </h2>
            <p className="text-[10px] font-mono text-zinc-400">
              {isPdf ? "PDF Document" : isWord ? "Word Document" : "Image File"} • {Math.round(zoom * 100)}% scale
            </p>
          </div>
        </div>

        {/* Action Controls */}
        <div className="flex items-center gap-1.5 sm:gap-2">
          {/* Zoom controls */}
          <div className="flex items-center bg-white/[0.04] p-0.5 rounded-xl border border-white/[0.08]">
            <button
              onClick={() => setZoom((z) => Math.max(z - 0.25, 0.5))}
              className="p-1.5 rounded-lg text-zinc-400 hover:text-white hover:bg-white/[0.06] transition-colors"
              title="Zoom Out (-)"
            >
              <ZoomOut className="w-4 h-4" />
            </button>
            <button
              onClick={() => {
                setZoom(1);
                setRotation(0);
              }}
              className="px-2 py-1 text-[11px] font-mono text-zinc-300 hover:text-yellow-400 transition-colors"
              title="Reset Zoom (0)"
            >
              {Math.round(zoom * 100)}%
            </button>
            <button
              onClick={() => setZoom((z) => Math.min(z + 0.25, 3))}
              className="p-1.5 rounded-lg text-zinc-400 hover:text-white hover:bg-white/[0.06] transition-colors"
              title="Zoom In (+)"
            >
              <ZoomIn className="w-4 h-4" />
            </button>
          </div>

          {/* Rotate control */}
          <button
            onClick={() => setRotation((r) => (r + 90) % 360)}
            className="p-2 rounded-xl bg-white/[0.04] hover:bg-white/[0.08] text-zinc-400 hover:text-white border border-white/[0.08] transition-colors"
            title="Rotate 90°"
          >
            <RotateCw className="w-4 h-4" />
          </button>

          {/* Download Original */}
          <button
            onClick={handleDownload}
            className="p-2 rounded-xl bg-white/[0.04] hover:bg-white/[0.08] text-zinc-400 hover:text-white border border-white/[0.08] transition-colors"
            title="Download Document"
          >
            <Download className="w-4 h-4" />
          </button>

          {/* Close Button */}
          <button
            onClick={onClose}
            className="p-2 rounded-xl bg-yellow-400 hover:bg-yellow-300 text-black font-bold transition-all shadow-md shadow-yellow-500/20 ml-2"
            title="Close Viewer (ESC)"
          >
            <X className="w-4 h-4 stroke-[2.5]" />
          </button>
        </div>
      </div>

      {/* Main Document View Area */}
      <div className="flex-1 overflow-auto p-4 sm:p-8 flex items-center justify-center relative">
        {localUrl ? (
          isPdf ? (
            <div
              className="w-full h-full max-w-5xl rounded-2xl overflow-hidden border border-white/[0.1] bg-[var(--bg-raised)] shadow-2xl transition-transform duration-200"
              style={{
                transform: `scale(${zoom}) rotate(${rotation}deg)`,
                transformOrigin: "center center",
              }}
            >
              <iframe
                src={`${localUrl}#toolbar=0&navpanes=0`}
                title={fileName}
                className="w-full h-full min-h-[70vh] border-0 rounded-2xl bg-[var(--bg-raised)]"
              />
            </div>
          ) : isWord ? (
            <div className="text-center text-zinc-300 space-y-4"><FileText className="w-12 h-12 mx-auto text-yellow-400" /><p>Word certificate</p><a href={localUrl} download={fileName} className="text-yellow-400 text-sm">Download to open in Word</a></div>
          ) : (
            <div
              className="relative transition-transform duration-200 max-w-4xl max-h-[82vh] flex items-center justify-center select-none"
              style={{
                transform: `scale(${zoom}) rotate(${rotation}deg)`,
                transformOrigin: "center center",
              }}
            >
              <img
                src={localUrl}
                alt={fileName}
                className="max-w-full max-h-[80vh] object-contain rounded-2xl border border-white/[0.1] shadow-2xl bg-[var(--bg-raised)]"
              />

              {/* OCR Highlighting Bounding Boxes if available */}
              {extractedBoxes.map((box, idx) => {
                const [ymin, xmin, ymax, xmax] = box.box;
                return (
                  <div
                    key={idx}
                    className="absolute border-2 border-yellow-400 bg-yellow-400/10 rounded pointer-events-none transition-opacity"
                    style={{
                      top: `${ymin * 100}%`,
                      left: `${xmin * 100}%`,
                      width: `${(xmax - xmin) * 100}%`,
                      height: `${(ymax - ymin) * 100}%`,
                    }}
                  >
                    <span className="absolute -top-5 left-0 px-1.5 py-0.2 rounded bg-yellow-400 text-black font-mono text-[9px] font-bold">
                      {box.label}
                    </span>
                  </div>
                );
              })}
            </div>
          )
        ) : (
          <div className="text-center space-y-2 text-zinc-500">
            <FileText className="w-10 h-10 mx-auto text-zinc-600 animate-pulse" />
            <p className="text-xs font-mono">Preparing document viewport...</p>
          </div>
        )}
      </div>

      {/* Bottom Status Bar */}
      <div className="px-6 py-2 border-t border-white/[0.06] bg-[var(--bg-surface)]/95 text-[11px] font-mono text-zinc-500 flex items-center justify-between">
        <span>Press <kbd className="px-1.5 py-0.5 rounded bg-white/[0.08] text-zinc-300">ESC</kbd> to exit • <kbd className="px-1.5 py-0.5 rounded bg-white/[0.08] text-zinc-300">+</kbd> / <kbd className="px-1.5 py-0.5 rounded bg-white/[0.08] text-zinc-300">-</kbd> to zoom</span>
        <span className="text-yellow-400 font-semibold">ARTPortal Document Engine</span>
      </div>
    </div>
  );
}
