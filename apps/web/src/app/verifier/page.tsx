"use client";

import React, { useState } from "react";
import Link from "next/link";
import {
  Search,
  Briefcase,
  CheckCircle2,
  ShieldCheck,
  MapPin,
  User,
  FileText,
  Calendar,
  XCircle,
  Sparkles,
  Globe,
  ExternalLink,
  ArrowRight,
} from "lucide-react";
import { api } from "@/lib/api";
import StatusBadge from "@/components/StatusBadge";

export default function VerifierDashboard() {
  const [searchId, setSearchId] = useState("");
  const [loading, setLoading] = useState(false);
  const [candidateData, setCandidateData] = useState<any>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!searchId.trim()) return;

    setLoading(true);
    setErrorMsg(null);
    setCandidateData(null);

    try {
      const query = searchId.trim();
      // Exact certificate ID first; otherwise find the record by name / student ID and verify that record's ID
      let res = await api.verifyById(query).catch(() => null);
      if (!res) {
        const recData = await api.getRecords({ q: query, limit: 1 });
        const top = recData.records?.[0];
        if (!top?.cert_id) {
          setErrorMsg(`No candidate or credential found for '${query}'. Please verify the Certificate ID or Name.`);
          return;
        }
        res = await api.verifyById(top.cert_id);
      }

      setCandidateData({
        name: res.certificate?.student_name || "Not available",
        id: res.certificate?.cert_id || query,
        platform: res.certificate?.institution_name || res.source || "Registry",
        status: res.verdict,
        course: res.certificate?.course_name || "Not available",
        hash: res.certificate?.cert_hash || res.doc_hash || "",
        date: res.certificate?.issue_date || "Not available",
        details: res.message || res.details || "",
      });
    } catch (err: any) {
      setErrorMsg("Query failed: " + (err.message || "Network error"));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-8 py-4 max-w-5xl mx-auto">
      {/* Header Banner */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-6 p-7 sm:p-8 rounded-3xl bg-[var(--bg-raised)]/95  border border-white/[0.08] shadow-2xl">
        <div className="flex items-center gap-4">
          <div className="w-14 h-14 rounded-2xl bg-yellow-400 text-black flex items-center justify-center font-black shadow-lg shadow-yellow-500/20 flex-shrink-0">
            <Briefcase className="w-7 h-7" />
          </div>
          <div>
            <div className="inline-flex items-center gap-2 px-2.5 py-0.5 rounded-full bg-yellow-400/10 border border-yellow-400/20 text-yellow-400 text-[10px] font-bold uppercase tracking-wider mb-1">
              <Sparkles className="w-3 h-3" />
              Employer & Recruiter Terminal
            </div>
            <h1 className="text-2xl sm:text-3xl font-extrabold text-white tracking-tight">
              Candidate Background & Credential Dossier
            </h1>
            <p className="text-xs sm:text-sm text-zinc-400 font-medium">
              Look up candidate credentials directly from the decentralized registry and verify authentic qualifications.
            </p>
          </div>
        </div>
      </div>

      {/* Search Bar */}
      <div className="rounded-3xl bg-[var(--bg-raised)]/95  border border-white/[0.08] p-6 sm:p-8 shadow-xl">
        <form onSubmit={handleSearch} className="flex flex-col sm:flex-row gap-3">
          <div className="flex-1 relative">
            <Search className="absolute left-4 top-1/2 -translate-y-1/2 w-4 h-4 text-zinc-500" />
            <input
              type="text"
              placeholder="Enter Candidate Name or Certificate ID (e.g. ARTP-DEG-2024-CS001, Priya Nair)"
              value={searchId}
              onChange={(e) => setSearchId(e.target.value)}
              className="w-full bg-[var(--bg-surface)] border border-white/[0.1] text-white rounded-2xl pl-11 pr-4 py-3.5 focus:outline-none focus:border-yellow-400 transition-colors text-xs font-mono"
            />
          </div>
          <button
            type="submit"
            disabled={loading || !searchId.trim()}
            className="px-8 py-3.5 rounded-2xl bg-yellow-400 hover:bg-yellow-300 text-black text-xs font-bold transition-all shadow-md shadow-yellow-500/20 disabled:opacity-50"
          >
            {loading ? "Searching..." : "Lookup Record"}
          </button>
        </form>

        {errorMsg && (
          <div className="mt-4 p-4 rounded-2xl bg-rose-500/10 border border-rose-500/20 text-rose-400 text-xs font-semibold flex items-center gap-2.5">
            <XCircle className="w-4 h-4 flex-shrink-0" />
            <span>{errorMsg}</span>
          </div>
        )}
      </div>

      {/* Candidate Dossier */}
      {candidateData && (
        <div className="space-y-6">
          <div className="p-6 sm:p-8 rounded-3xl bg-[var(--bg-raised)]/95  border border-white/[0.08] shadow-2xl space-y-6">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-white/[0.08] pb-6">
              <div className="flex items-center gap-4">
                <div className="w-16 h-16 rounded-2xl bg-yellow-400/10 border border-yellow-400/30 flex items-center justify-center text-yellow-400 font-black">
                  <User className="w-8 h-8" />
                </div>
                <div>
                  <h2 className="text-2xl font-black text-white">{candidateData.name}</h2>
                  <div className="flex flex-wrap items-center gap-2 mt-1 text-xs text-zinc-400 font-mono">
                    <span className="text-zinc-300">ID: {candidateData.id}</span>
                    <span>•</span>
                    <span className="text-yellow-400 font-bold">{candidateData.platform}</span>
                  </div>
                </div>
              </div>

              <StatusBadge status={candidateData.status} size="md" withPulse={candidateData.status === "VERIFIED"} />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs bg-[var(--bg-surface)] p-6 rounded-2xl border border-white/[0.06]">
              <div>
                <span className="text-zinc-500 font-bold block uppercase text-[10px] font-mono">Academic Award / Qualification</span>
                <span className="text-base font-black text-white mt-1 block">{candidateData.course}</span>
              </div>
              <div>
                <span className="text-zinc-500 font-bold block uppercase text-[10px] font-mono">Conferment Date</span>
                <span className="text-base font-semibold text-zinc-300 mt-1 block">{candidateData.date}</span>
              </div>
              <div className="sm:col-span-2 pt-2 border-t border-white/[0.06]">
                <span className="text-zinc-500 font-bold block uppercase text-[10px] font-mono">Cryptographic SHA-256 Digest</span>
                <span className="font-mono text-yellow-400 text-xs break-all mt-0.5 block">{candidateData.hash}</span>
              </div>
            </div>

            <div className="flex justify-end pt-2">
              <Link
                href={`/verify/${encodeURIComponent(candidateData.id)}`}
                className="px-6 py-2.5 rounded-xl bg-yellow-400 hover:bg-yellow-300 text-black text-xs font-bold inline-flex items-center gap-2 transition-all shadow-md shadow-yellow-500/20"
              >
                <ShieldCheck className="w-4 h-4 stroke-[2.5]" />
                <span>Open Full Verification Dossier</span>
                <ArrowRight className="w-4 h-4" />
              </Link>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
