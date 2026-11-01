"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import { Lock, Plus, RefreshCw } from "lucide-react";
import { api, DBRecord, VaultItem } from "@/lib/api";
import { useRecords } from "@/context/RecordsContext";
import { useToast } from "@/context/ToastContext";
import { useRequireRole } from "@/context/AuthContext";
import CredentialCard from "@/components/CredentialCard";

function vaultRecord(item: VaultItem): DBRecord {
  return {
    cert_id: item.id,
    student_name: item.student_name,
    course_name: item.title,
    institution_name: item.issuer,
    certificate_type: item.type,
    status: item.status,
    cert_hash: item.hash,
    issue_date: item.date,
  };
}

export default function StudentVaultPage() {
  const user = useRequireRole("student");
  const { reverifyRecord } = useRecords();
  const { showToast } = useToast();

  const [credentials, setCredentials] = useState<DBRecord[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reverifyingId, setReverifyingId] = useState<string | null>(null);

  // Certificates whose student ID or email belongs to the signed-in student
  const userId = user?.id;
  useEffect(() => {
    if (!userId) return;
    api
      .getVaultCredentials()
      .then((data) => setCredentials(data.credentials.map(vaultRecord)))
      .catch((err) => setError(err instanceof Error ? err.message : String(err)));
  }, [userId]);

  const handleVerifyAgain = async (record: DBRecord) => {
    const id = record.cert_id || record.cert_hash || "";
    setReverifyingId(id);
    showToast("Re-verifying Credential", `Connecting ledger for ${id}...`, "info");

    try {
      const res = await reverifyRecord(record);
      setCredentials((prev) => prev && prev.map((c) => (c.cert_id === record.cert_id ? { ...c, status: res.verdict } : c)));
      showToast("Verification Refreshed", `Verdict: ${res.verdict}`, res.verdict === "VERIFIED" ? "success" : "warning");
    } catch (err) {
      showToast("Verification Error", err instanceof Error ? err.message : "Failed to re-verify.", "error");
    } finally {
      setReverifyingId(null);
    }
  };

  if (!user) {
    return <div className="py-24 text-center text-xs font-mono text-zinc-400">Checking your session...</div>;
  }

  return (
    <div className="space-y-8 py-4">
      {/* Header Banner */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-white/[0.08] pb-6">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <span className="w-2 h-2 rounded-full bg-yellow-400" />
            <span className="text-[10px] font-mono uppercase tracking-wider text-yellow-400 font-bold">
              Personal Academic Portfolio
            </span>
          </div>
          <h1 className="text-3xl sm:text-4xl font-extrabold text-white tracking-tight">
            Digital Credential Vault
          </h1>
          <p className="text-xs sm:text-sm text-zinc-400 mt-1">
            Certificates issued to {user.name}
            {user.student_id ? ` (student ID ${user.student_id})` : ""}.
          </p>
        </div>

        <Link
          href="/"
          className="flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-yellow-400 hover:bg-yellow-300 text-black text-xs font-extrabold transition-all shadow-md shadow-yellow-500/20 self-start sm:self-center"
        >
          <Plus className="w-4 h-4 stroke-[2.5]" />
          <span>Verify a Credential</span>
        </Link>
      </div>

      {error ? (
        <div className="p-6 rounded-3xl bg-rose-500/[0.06] border border-rose-500/30 text-xs text-rose-300">
          Could not load your vault: {error}
        </div>
      ) : credentials === null ? (
        <div className="py-20 text-center text-zinc-500 text-xs">
          <RefreshCw className="w-6 h-6 text-yellow-400 animate-spin mx-auto mb-2" />
          Loading your credentials...
        </div>
      ) : credentials.length === 0 ? (
        <div className="p-16 rounded-3xl bg-[var(--bg-raised)]/60  border border-white/[0.08] text-center space-y-4">
          <div className="w-16 h-16 rounded-3xl bg-yellow-400/10 border border-yellow-400/20 text-yellow-400 flex items-center justify-center mx-auto">
            <Lock className="w-8 h-8 stroke-[1.5]" />
          </div>
          <div>
            <h3 className="text-xl font-extrabold text-white">No credentials yet</h3>
            <p className="text-xs text-zinc-400 mt-1 max-w-sm mx-auto">
              No certificate in the registry carries your student ID or email yet. Certificates your institution issues to
              you appear here.
            </p>
          </div>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {credentials.map((cred) => {
            const id = cred.cert_id || cred.cert_hash || "";
            return (
              <CredentialCard
                key={id}
                record={cred}
                onVerifyAgain={handleVerifyAgain}
                isReverifying={reverifyingId === id}
              />
            );
          })}
        </div>
      )}
    </div>
  );
}
