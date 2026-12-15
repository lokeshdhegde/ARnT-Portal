"use client";

import React, { useState, useMemo, useCallback, useEffect } from "react";
import Link from "next/link";
import dynamic from "next/dynamic";
import {
  Database,
  Search,
  RefreshCw,
  Filter,
  CheckCircle2,
  XCircle,
  AlertTriangle,
  ExternalLink,
  Copy,
  Check,
  Eye,
  Calendar,
  Globe,
  ArrowUpDown,
  FileText,
  Clock,
  Trash2,
  Edit,
  LayoutGrid,
  List,
  Plus,
  ChevronLeft,
  ChevronRight,
} from "lucide-react";
import { useRecords } from "@/context/RecordsContext";
import { useSettings } from "@/context/SettingsContext";
import { useToast } from "@/context/ToastContext";
import { useAuth, canManageRecords } from "@/context/AuthContext";
import { api, DBRecord, CredentialConflict } from "@/lib/api";
import StatusBadge from "@/components/StatusBadge";
import AnimatedNumber from "@/components/AnimatedNumber";
import InstitutionAssignment from "@/components/InstitutionAssignment";

const EditRecordModal = dynamic(() => import("@/components/EditRecordModal"), { ssr: false });
const DeleteConfirmModal = dynamic(() => import("@/components/DeleteConfirmModal"), { ssr: false });
const CredentialCard = dynamic(() => import("@/components/CredentialCard"), { ssr: false });

// Memoized Table Row Component
const RecordRow = React.memo(function RecordRow({
  record,
  isCompact,
  isReverifying,
  canManage,
  onVerifyAgain,
  onEdit,
  onDelete,
  onCopy,
  copiedId,
}: {
  record: DBRecord;
  isCompact: boolean;
  isReverifying: boolean;
  canManage: boolean;
  onVerifyAgain: (r: DBRecord) => void;
  onEdit: (r: DBRecord) => void;
  onDelete: (r: DBRecord) => void;
  onCopy: (text: string, id: string) => void;
  copiedId: string | null;
}) {
  const id = record.cert_id || record.cert_hash || record._id || "";
  const status =
    record.is_revoked || record.status === "REVOKED"
      ? "REVOKED"
      : record.status || "UNVERIFIED";

  // Use only real backend-provided verification URL (Section 16)
  const realVerificationUrl = record.verification_link_opened || record.verification_url;

  return (
    <tr
      className={`hover:bg-white/[0.02] transition-colors group ${
        isCompact ? "text-[11px]" : ""
      }`}
    >
      <td className="p-4 whitespace-nowrap">
        <StatusBadge status={status} size="sm" withPulse={status === "VERIFIED"} />
      </td>

      <td className="p-4 font-bold text-white whitespace-nowrap">
        {record.student_name || "Academic Candidate"}
        {record.institution_assignments?.map(item => <span key={item.institution_id} className="block text-[10px] font-normal text-yellow-400/80 mt-1">{item.institution_name}</span>)}
      </td>

      <td className="p-4 text-zinc-300 font-medium max-w-xs truncate">
        {record.course_name || "Course not extracted"}
      </td>

      <td className="p-4 whitespace-nowrap">
        <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-md bg-white/[0.04] text-yellow-400 border border-white/[0.06] font-mono text-[10px]">
          <Globe className="w-3 h-3 text-yellow-500" />
          {record.platform || record.institution_name || "FirstParty"}
        </span>
      </td>

      <td className="p-4 text-zinc-400 whitespace-nowrap font-mono text-[11px]">
        {record.issue_date || "Recorded"}
      </td>

      <td className="p-4 font-mono text-zinc-400 whitespace-nowrap">
        <div className="flex items-center gap-1.5">
          <span className="truncate max-w-[120px]">{id}</span>
          <button
            onClick={() => onCopy(id, id)}
            className="text-zinc-500 hover:text-yellow-400 transition-colors p-0.5"
            title="Copy ID"
          >
            {copiedId === id ? (
              <Check className="w-3 h-3 text-emerald-400" />
            ) : (
              <Copy className="w-3 h-3" />
            )}
          </button>
        </div>
      </td>

      <td className="p-4 text-right whitespace-nowrap">
        <div className="flex items-center justify-end gap-1.5">
          <InstitutionAssignment record={record} />
          {/* Distinct Action 1: Verify Again */}
          <button
            onClick={() => onVerifyAgain(record)}
            disabled={isReverifying}
            className="px-2.5 py-1 rounded-lg bg-white/[0.04] hover:bg-yellow-400/10 text-zinc-300 hover:text-yellow-400 border border-white/[0.06] text-[11px] font-semibold inline-flex items-center gap-1 transition-colors disabled:opacity-50"
            title="Re-verify this certificate"
          >
            <RefreshCw
              className={`w-3 h-3 ${isReverifying ? "animate-spin text-yellow-400" : ""}`}
            />
            <span className="hidden lg:inline">{isReverifying ? "Checking..." : "Verify Again"}</span>
          </button>

          {/* Distinct Action 2: Open Verification (Only if real URL exists) */}
          {realVerificationUrl && (
            <a
              href={realVerificationUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="p-1.5 rounded-lg bg-white/[0.04] hover:bg-white/[0.08] text-zinc-400 hover:text-yellow-400 border border-white/[0.06] transition-colors"
              title="Open Official Platform Verification Link (New Tab)"
            >
              <ExternalLink className="w-3 h-3" />
            </a>
          )}

          <Link
            href={`/verify/${encodeURIComponent(id)}`}
            className="px-2.5 py-1 rounded-lg bg-white/[0.04] hover:bg-white/[0.08] text-zinc-300 hover:text-white border border-white/[0.06] text-[11px] font-semibold inline-flex items-center gap-1 transition-colors"
            title="Inspect Full Dossier"
          >
            <Eye className="w-3 h-3 text-zinc-400" />
            <span>View</span>
          </Link>

          {canManage && (
            <>
              <button
                onClick={() => onEdit(record)}
                className="p-1.5 rounded-lg bg-white/[0.04] hover:bg-white/[0.08] text-zinc-400 hover:text-yellow-400 border border-white/[0.06] transition-colors"
                title="Edit Metadata"
              >
                <Edit className="w-3 h-3" />
              </button>

              <button
                onClick={() => onDelete(record)}
                className="p-1.5 rounded-lg bg-white/[0.04] hover:bg-rose-500/10 text-zinc-400 hover:text-rose-400 border border-white/[0.06] transition-colors"
                title="Delete Record"
              >
                <Trash2 className="w-3 h-3" />
              </button>
            </>
          )}
        </div>
      </td>
    </tr>
  );
});

export default function RecordsDatabasePage() {
  const {
    records,
    totalRecords,
    stats,
    loading,
    refreshing,
    refreshRecords,
    filterPlatform,
    setFilterPlatform,
    filterStatus,
    setFilterStatus,
    filterInstitution,
    setFilterInstitution,
    searchQuery,
    setSearchQuery,
    reverifyRecord,
  } = useRecords();

  const { settings } = useSettings();
  const { showToast } = useToast();
  const canManage = canManageRecords(useAuth().user);

  const [viewMode, setViewMode] = useState<"table" | "grid">("table");
  const [sortBy, setSortBy] = useState<"newest" | "oldest" | "name">("newest");
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [conflicts, setConflicts] = useState<CredentialConflict[]>([]);
  const loadConflicts = useCallback(() => { void api.getCredentialConflicts().then(data => setConflicts(data.alerts)).catch(() => {}); }, []);
  useEffect(() => { loadConflicts(); }, [loadConflicts]);

  // Pagination states
  const [currentPage, setCurrentPage] = useState(1);
  const pageSize = 15;

  // Modals state
  const [editingRecord, setEditingRecord] = useState<DBRecord | null>(null);
  const [deletingRecord, setDeletingRecord] = useState<DBRecord | null>(null);
  const [reverifyingId, setReverifyingId] = useState<string | null>(null);

  const platforms = ["ALL", "FirstParty", "Coursera", "Udemy", "NPTEL", "Cisco", "University"];
  const statuses = ["ALL", "VERIFIED", "UNVERIFIED", "SUSPICIOUS", "FORGED", "FAKE", "REVOKED", "NOT_FOUND"];

  const copyToClipboard = useCallback(
    (text: string, id: string) => {
      if (typeof navigator !== "undefined" && navigator.clipboard) {
        navigator.clipboard.writeText(text);
        setCopiedId(id);
        setTimeout(() => setCopiedId(null), 2000);
        showToast("Copied to Clipboard", text, "success");
      }
    },
    [showToast]
  );

  // Targeted Verify Again with request deduplication
  const handleVerifyAgain = useCallback(
    async (record: DBRecord) => {
      const id = record.cert_id || record.cert_hash || record._id || "";
      if (reverifyingId === id) return;
      setReverifyingId(id);

      showToast("Re-verifying Credential", `Querying ledger for ${record.student_name}...`, "info");

      try {
        const res = await reverifyRecord(record);
        loadConflicts();
        showToast(
          "Re-verification Complete",
          `Fresh status confirmed: ${res.verdict}`,
          res.verdict === "VERIFIED" ? "success" : "warning"
        );
      } catch (err: any) {
        showToast("Verification Error", err.message || "Failed to re-verify.", "error");
      } finally {
        setReverifyingId(null);
      }
    },
    [reverifyingId, reverifyRecord, showToast, loadConflicts]
  );

  // Memoized filter and sort calculation
  const sortedRecords = useMemo(() => {
    const filtered = records.filter((r) => {
      if (filterInstitution !== "ALL" && r.institution_name !== filterInstitution) {
        return false;
      }
      return true;
    });

    return filtered.sort((a, b) => {
      if (sortBy === "newest") {
        return (b.created_at || b.issue_date || "").localeCompare(a.created_at || a.issue_date || "");
      } else if (sortBy === "oldest") {
        return (a.created_at || a.issue_date || "").localeCompare(b.created_at || b.issue_date || "");
      } else {
        return (a.student_name || "").localeCompare(b.student_name || "");
      }
    });
  }, [records, filterInstitution, sortBy]);

  // Paginated records
  const paginatedRecords = useMemo(() => {
    const start = (currentPage - 1) * pageSize;
    return sortedRecords.slice(start, start + pageSize);
  }, [sortedRecords, currentPage, pageSize]);

  const totalPages = Math.max(1, Math.ceil(sortedRecords.length / pageSize));

  return (
    <div className="space-y-8 py-4">
      {/* Header Banner */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-white/[0.08] pb-6">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <span className="w-2 h-2 rounded-full bg-yellow-400" />
            <span className="text-[10px] font-mono uppercase tracking-wider text-yellow-400 font-bold">
              Authoritative Registry
            </span>
          </div>
          <h1 className="text-3xl sm:text-4xl font-extrabold text-white tracking-tight">
            Credentials Database
          </h1>
          <p className="text-xs sm:text-sm text-zinc-400 mt-1">
            Browse, inspect, and verify all credentials persisted in the decentralized registry.
          </p>
        </div>

        <div className="flex items-center gap-2.5 self-start sm:self-center flex-wrap">
          <button
            onClick={() => { void refreshRecords(true); loadConflicts(); }}
            disabled={refreshing}
            className="flex items-center gap-2 px-3.5 py-2 rounded-xl bg-white/[0.04] hover:bg-white/[0.08] border border-white/[0.08] text-zinc-300 text-xs font-semibold transition-all disabled:opacity-50"
            title="Refresh database records"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${refreshing ? "animate-spin text-yellow-400" : ""}`} />
            <span>Sync</span>
          </button>

          <Link
            href="/"
            className="flex items-center gap-1.5 px-4 py-2 rounded-xl bg-yellow-400 hover:bg-yellow-300 text-black text-xs font-extrabold transition-all shadow-md shadow-yellow-500/20"
          >
            <Plus className="w-4 h-4 stroke-[2.5]" />
            <span>Verify New</span>
          </Link>
        </div>
      </div>

      {conflicts.length > 0 && <section className="rounded-2xl border border-amber-400/30 bg-amber-400/[0.05] p-5 space-y-3">
        <h2 className="flex gap-2 items-center text-sm font-bold text-amber-300"><AlertTriangle className="w-4 h-4" /> Credential ID conflicts · {conflicts.length}</h2>
        <p className="text-xs text-zinc-400">Different uploaded documents claim the same issuer ID with different printed names or courses. Compare their claims and issuer evidence before deciding.</p>
        {conflicts.map(alert => <div key={`${alert.platform}:${alert.issuer_id}`} className="border-t border-white/10 pt-3 text-xs space-y-2"><strong className="text-white">{alert.platform} · {alert.issuer_id}</strong><div className="grid sm:grid-cols-2 gap-2">{alert.documents.map(doc => <div key={doc.doc_hash} className="rounded-lg bg-black/20 p-2"><p>{doc.name || "Name unread"} · {doc.course || "Course unread"}</p><p className="text-zinc-500 break-all">{doc.filename} · {doc.verdict}</p><p className="text-zinc-600 font-mono break-all">{doc.doc_hash}</p>{doc.record_id && <Link className="text-yellow-400" href={`/verify/${encodeURIComponent(doc.record_id)}`}>Inspect record</Link>}</div>)}</div></div>)}
      </section>}

      {/* KPI Stats Strip */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3.5">
        <div className="p-4 rounded-2xl bg-[var(--bg-raised)]/95  border border-white/[0.08] space-y-1">
          <span className="text-[10px] font-mono uppercase text-zinc-500 block font-semibold">
            Total Records
          </span>
          <span className="text-2xl font-black text-white font-mono block">
            <AnimatedNumber value={totalRecords} />
          </span>
        </div>

        <div className="p-4 rounded-2xl bg-[var(--bg-raised)]/95  border border-emerald-500/20 space-y-1">
          <span className="text-[10px] font-mono uppercase text-emerald-400 block font-semibold">
            Verified
          </span>
          <span className="text-2xl font-black text-emerald-400 font-mono block">
            <AnimatedNumber value={stats?.verified_count ?? records.filter((r) => !r.is_revoked && ["VERIFIED", "ISSUED"].includes(r.status || "")).length} />
          </span>
        </div>

        <div className="p-4 rounded-2xl bg-[var(--bg-raised)]/95  border border-amber-500/20 space-y-1">
          <span className="text-[10px] font-mono uppercase text-amber-400 block font-semibold">
            Third-Party Verified
          </span>
          <span className="text-2xl font-black text-amber-400 font-mono block">
            <AnimatedNumber value={stats?.third_party_count ?? records.filter((r) => r.certificate_type === "ThirdParty" || r.platform !== "FirstParty").length} />
          </span>
        </div>

        <div className="p-4 rounded-2xl bg-[var(--bg-raised)]/95  border border-rose-500/20 space-y-1">
          <span className="text-[10px] font-mono uppercase text-rose-400 block font-semibold">
            Revoked
          </span>
          <span className="text-2xl font-black text-rose-400 font-mono block">
            <AnimatedNumber value={stats?.revoked_count ?? records.filter((r) => r.is_revoked || r.status === "REVOKED").length} />
          </span>
        </div>
      </div>

      {/* Search, Filters & Controls Bar */}
      <div className="flex flex-col md:flex-row items-stretch md:items-center justify-between gap-3 p-3 rounded-2xl bg-[var(--bg-raised)]/95  border border-white/[0.08] shadow-lg">
        {/* Search Field */}
        <div className="flex-1 relative">
          <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 w-4 h-4 text-zinc-500" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => {
              setSearchQuery(e.target.value);
              setCurrentPage(1);
            }}
            placeholder="Search by candidate name, course, certificate ID, or SHA-256 hash..."
            className="w-full pl-10 pr-4 py-2 rounded-xl bg-[var(--bg-surface)] border border-white/[0.08] text-white text-xs font-mono placeholder:text-zinc-600 focus:outline-none focus:border-yellow-400 transition-colors"
          />
        </div>

        {/* Filters Group */}
        <div className="flex items-center gap-2 flex-wrap">
          {/* Platform Filter */}
          <select
            value={filterPlatform}
            onChange={(e) => {
              setFilterPlatform(e.target.value);
              setCurrentPage(1);
            }}
            className="bg-[var(--bg-surface)] border border-white/[0.08] text-white rounded-xl px-3 py-2 text-xs font-mono focus:outline-none focus:border-yellow-400 cursor-pointer"
          >
            {platforms.map((p) => (
              <option key={p} value={p}>
                Platform: {p}
              </option>
            ))}
          </select>

          {/* Status Filter */}
          <select
            value={filterStatus}
            onChange={(e) => {
              setFilterStatus(e.target.value);
              setCurrentPage(1);
            }}
            className="bg-[var(--bg-surface)] border border-white/[0.08] text-white rounded-xl px-3 py-2 text-xs font-mono focus:outline-none focus:border-yellow-400 cursor-pointer"
          >
            {statuses.map((s) => (
              <option key={s} value={s}>
                Status: {s}
              </option>
            ))}
          </select>

          {/* Sort By */}
          <select
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as any)}
            className="bg-[var(--bg-surface)] border border-white/[0.08] text-white rounded-xl px-3 py-2 text-xs font-mono focus:outline-none focus:border-yellow-400 cursor-pointer"
          >
            <option value="newest">Sort: Newest First</option>
            <option value="oldest">Sort: Oldest First</option>
            <option value="name">Sort: Candidate Name</option>
          </select>

          {/* View Mode Toggle */}
          <div className="flex bg-white/[0.04] p-0.5 rounded-xl border border-white/[0.08]">
            <button
              onClick={() => setViewMode("table")}
              className={`p-1.5 rounded-lg transition-colors ${
                viewMode === "table" ? "bg-yellow-400 text-black shadow-sm" : "text-zinc-400 hover:text-white"
              }`}
              title="Table View"
            >
              <List className="w-3.5 h-3.5" />
            </button>
            <button
              onClick={() => setViewMode("grid")}
              className={`p-1.5 rounded-lg transition-colors ${
                viewMode === "grid" ? "bg-yellow-400 text-black shadow-sm" : "text-zinc-400 hover:text-white"
              }`}
              title="Card Grid View"
            >
              <LayoutGrid className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </div>

      {/* Main Records Content */}
      {loading ? (
        <div className="py-24 text-center space-y-3">
          <div className="w-8 h-8 border-2 border-yellow-400 border-t-transparent rounded-full animate-spin mx-auto" />
          <p className="text-xs font-mono text-zinc-400">Loading authentic ledger records...</p>
        </div>
      ) : sortedRecords.length === 0 ? (
        <div className="p-16 rounded-3xl bg-[var(--bg-raised)]/60  border border-white/[0.08] text-center space-y-4">
          <div className="w-14 h-14 rounded-3xl bg-yellow-400/10 border border-yellow-400/20 text-yellow-400 flex items-center justify-center mx-auto">
            <Database className="w-7 h-7 stroke-[1.5]" />
          </div>
          <div>
            <h3 className="text-lg font-extrabold text-white">No credentials found</h3>
            <p className="text-xs text-zinc-400 mt-1 max-w-sm mx-auto">
              {searchQuery
                ? `No credentials match query "${searchQuery}". Try clearing filters.`
                : "No authentic credentials recorded in registry yet."}
            </p>
          </div>
          <Link
            href="/"
            className="px-5 py-2.5 rounded-xl bg-yellow-400 hover:bg-yellow-300 text-black text-xs font-bold transition-all shadow-md shadow-yellow-500/20 inline-flex items-center gap-1.5"
          >
            <Plus className="w-4 h-4 stroke-[2.5]" />
            <span>Upload First Credential</span>
          </Link>
        </div>
      ) : viewMode === "table" ? (
        /* Table View */
        <div className="rounded-3xl bg-[var(--bg-raised)]/95  border border-white/[0.08] overflow-hidden shadow-2xl">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-white/[0.08] bg-white/[0.02] text-[10px] font-mono uppercase text-zinc-400 tracking-wider">
                  <th className="p-4 font-bold">Status</th>
                  <th className="p-4 font-bold">Candidate</th>
                  <th className="p-4 font-bold">Qualification / Course</th>
                  <th className="p-4 font-bold">Platform</th>
                  <th className="p-4 font-bold">Date</th>
                  <th className="p-4 font-bold">Credential ID</th>
                  <th className="p-4 font-bold text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/[0.04]">
                {paginatedRecords.map((r) => {
                  const id = r.cert_id || r.cert_hash || r._id || "";
                  return (
                    <RecordRow
                      key={r._id || id}
                      record={r}
                      isCompact={settings.compactRecords}
                      isReverifying={reverifyingId === id}
                      canManage={canManage}
                      onVerifyAgain={handleVerifyAgain}
                      onEdit={(rec) => setEditingRecord(rec)}
                      onDelete={(rec) => setDeletingRecord(rec)}
                      onCopy={copyToClipboard}
                      copiedId={copiedId}
                    />
                  );
                })}
              </tbody>
            </table>
          </div>

          {/* Pagination Controls */}
          {totalPages > 1 && (
            <div className="p-4 border-t border-white/[0.08] bg-white/[0.01] flex items-center justify-between text-xs font-mono text-zinc-400">
              <span>
                Page {currentPage} of {totalPages} ({sortedRecords.length} total)
              </span>

              <div className="flex items-center gap-1.5">
                <button
                  onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
                  disabled={currentPage === 1}
                  className="p-1.5 rounded-lg bg-white/[0.04] hover:bg-white/[0.08] disabled:opacity-30 transition-colors"
                  title="Previous Page"
                >
                  <ChevronLeft className="w-4 h-4" />
                </button>
                <span className="px-2 font-bold text-white">{currentPage}</span>
                <button
                  onClick={() => setCurrentPage((p) => Math.min(totalPages, p + 1))}
                  disabled={currentPage === totalPages}
                  className="p-1.5 rounded-lg bg-white/[0.04] hover:bg-white/[0.08] disabled:opacity-30 transition-colors"
                  title="Next Page"
                >
                  <ChevronRight className="w-4 h-4" />
                </button>
              </div>
            </div>
          )}
        </div>
      ) : (
        /* Card Grid View */
        <div className="space-y-6">
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {paginatedRecords.map((r) => {
              const id = r.cert_id || r.cert_hash || r._id || "";
              return (
                <CredentialCard
                  key={r._id || id}
                  record={r}
                  onVerifyAgain={handleVerifyAgain}
                  isReverifying={reverifyingId === id}
                />
              );
            })}
          </div>

          {/* Pagination Controls for Grid */}
          {totalPages > 1 && (
            <div className="flex items-center justify-between p-4 rounded-2xl bg-[var(--bg-raised)]/95 border border-white/[0.08] text-xs font-mono text-zinc-400">
              <span>Page {currentPage} of {totalPages}</span>
              <div className="flex items-center gap-2">
                <button
                  onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
                  disabled={currentPage === 1}
                  className="px-3 py-1.5 rounded-xl bg-white/[0.04] hover:bg-white/[0.08] disabled:opacity-30 transition-colors"
                >
                  Previous
                </button>
                <button
                  onClick={() => setCurrentPage((p) => Math.min(totalPages, p + 1))}
                  disabled={currentPage === totalPages}
                  className="px-3 py-1.5 rounded-xl bg-white/[0.04] hover:bg-white/[0.08] disabled:opacity-30 transition-colors"
                >
                  Next
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Edit Record Modal */}
      <EditRecordModal
        isOpen={Boolean(editingRecord)}
        onClose={() => setEditingRecord(null)}
        record={editingRecord}
      />

      {/* Delete Confirmation Modal */}
      <DeleteConfirmModal
        isOpen={Boolean(deletingRecord)}
        onClose={() => setDeletingRecord(null)}
        record={deletingRecord}
      />
    </div>
  );
}
