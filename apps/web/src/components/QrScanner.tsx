"use client";

import React, { ChangeEvent, useEffect, useRef, useState } from "react";
import { Camera, CameraOff, ImageUp, ScanLine, RefreshCw } from "lucide-react";

interface QrScannerProps {
  // Verifies the image; resolves true when it produced a result (the camera is then released)
  onImage: (image: File) => Promise<boolean>;
  busy: boolean;
}

function stopTracks(stream: MediaStream | null) {
  stream?.getTracks().forEach((track) => track.stop());
}

export default function QrScanner({ onImage, busy }: QrScannerProps) {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const [cameraOn, setCameraOn] = useState(false);
  const [cameraError, setCameraError] = useState<string | null>(null);

  // Release the camera when the tab closes
  useEffect(() => () => stopTracks(streamRef.current), []);

  const stopCamera = () => {
    stopTracks(streamRef.current);
    streamRef.current = null;
    setCameraOn(false);
  };

  const startCamera = async () => {
    setCameraError(null);
    // Browsers expose the camera only to https:// and localhost pages
    if (!navigator.mediaDevices?.getUserMedia) {
      setCameraError("The live camera needs an https:// or localhost page. Use Take photo instead.");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "environment" },
        audio: false,
      });
      streamRef.current = stream;
      const video = videoRef.current!;
      video.srcObject = stream;
      await video.play();
      setCameraOn(true);
    } catch (err) {
      stopCamera();
      setCameraError(`Camera unavailable: ${err instanceof Error ? err.message : String(err)}`);
    }
  };

  const capture = async () => {
    const video = videoRef.current!;
    const canvas = document.createElement("canvas");
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    canvas.getContext("2d")!.drawImage(video, 0, 0);
    const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.92));
    if (!blob) return;
    if (await onImage(new File([blob], "qr-snapshot.jpg", { type: "image/jpeg" }))) stopCamera();
  };

  const handleFile = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (file) onImage(file);
  };

  const buttonClass =
    "px-4 py-2.5 rounded-xl text-xs font-bold transition-all inline-flex items-center justify-center gap-2 disabled:opacity-50 cursor-pointer";

  return (
    <div className="p-6 sm:p-8 rounded-3xl bg-[var(--bg-raised)]/95  border border-white/[0.08] space-y-5 shadow-2xl">
      <div>
        <label className="block text-xs font-mono uppercase text-zinc-400 mb-1 font-bold">Scan a certificate QR code</label>
        <p className="text-[11px] text-zinc-500">
          Point the camera at the QR code on an ARTPortal certificate or a Coursera / Udemy / NPTEL / Credly / Infosys certificate, or take a
          photo of it.
        </p>
      </div>

      <div className={`relative rounded-2xl overflow-hidden bg-black border border-white/[0.08] ${cameraOn ? "" : "hidden"}`}>
        <video ref={videoRef} playsInline muted className="w-full max-h-[420px] object-cover" />
        <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
          <div className="w-1/2 aspect-square max-w-[260px] rounded-2xl border-2 border-yellow-400/80 shadow-[0_0_0_9999px_rgba(0,0,0,0.35)]" />
        </div>
        {busy && <div className="laser-scanner" />}
      </div>

      {cameraError && <p className="text-xs text-amber-400">{cameraError}</p>}

      <div className="flex flex-wrap gap-2.5">
        {cameraOn ? (
          <>
            <button onClick={capture} disabled={busy} className={`${buttonClass} bg-yellow-400 hover:bg-yellow-300 text-black`}>
              {busy ? <RefreshCw className="w-4 h-4 animate-spin" /> : <ScanLine className="w-4 h-4" />}
              <span>{busy ? "Verifying..." : "Capture & Verify"}</span>
            </button>
            <button onClick={stopCamera} className={`${buttonClass} bg-white/[0.05] hover:bg-white/[0.1] text-zinc-200 border border-white/[0.1]`}>
              <CameraOff className="w-4 h-4" />
              <span>Stop Camera</span>
            </button>
          </>
        ) : (
          <button onClick={startCamera} disabled={busy} className={`${buttonClass} bg-yellow-400 hover:bg-yellow-300 text-black`}>
            <Camera className="w-4 h-4" />
            <span>Start Camera</span>
          </button>
        )}

        <label className={`${buttonClass} bg-white/[0.05] hover:bg-white/[0.1] text-zinc-200 border border-white/[0.1]`}>
          <Camera className="w-4 h-4 text-yellow-400" />
          <span>Take Photo</span>
          <input type="file" accept="image/*" capture="environment" onChange={handleFile} disabled={busy} className="hidden" />
        </label>

        <label className={`${buttonClass} bg-white/[0.05] hover:bg-white/[0.1] text-zinc-200 border border-white/[0.1]`}>
          <ImageUp className="w-4 h-4 text-yellow-400" />
          <span>Upload Screenshot or PDF</span>
          <input type="file" accept="image/*,application/pdf" onChange={handleFile} disabled={busy} className="hidden" />
        </label>
      </div>
    </div>
  );
}
