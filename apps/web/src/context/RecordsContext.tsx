"use client";

import React, { createContext, useContext, useState, useEffect, useCallback, useRef } from "react";
import { api, DBRecord, StatsData, VerificationResult } from "@/lib/api";

interface RecordsContextType {
  records: DBRecord[];
  totalRecords: number;
  stats: StatsData | null;
  loading: boolean;
  refreshing: boolean;
  filterPlatform: string;
  setFilterPlatform: (p: string) => void;
  filterStatus: string;
  setFilterStatus: (s: string) => void;
  filterInstitution: string;
  setFilterInstitution: (inst: string) => void;
  searchQuery: string;
  setSearchQuery: (q: string) => void;
  refreshRecords: (force?: boolean) => Promise<void>;
  addOrUpdateRecord: (record: DBRecord) => void;
  deleteRecord: (identifier: string) => Promise<{ success: boolean; message?: string }>;
  updateRecord: (
    identifier: string,
    updates: Partial<DBRecord>
  ) => Promise<{ success: boolean; message?: string; certificate?: DBRecord }>;
  reverifyRecord: (record: DBRecord) => Promise<VerificationResult>;
}

import { usePathname } from "next/navigation";
import { useAuth } from "@/context/AuthContext";

const RecordsContext = createContext<RecordsContextType | undefined>(undefined);

export function RecordsProvider({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { ready, user } = useAuth();
  const needsRegistry = ["/", "/records", "/analytics", "/admin", "/institution", "/verifier"].includes(pathname);
  const [records, setRecords] = useState<DBRecord[]>([]);
  const [totalRecords, setTotalRecords] = useState(0);
  const [stats, setStats] = useState<StatsData | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const [filterPlatform, setFilterPlatform] = useState("ALL");
  const [filterStatus, setFilterStatus] = useState("ALL");
  const [filterInstitution, setFilterInstitution] = useState("ALL");
  const [searchQuery, setSearchQuery] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");

  const debounceTimerRef = useRef<NodeJS.Timeout | null>(null);
  const isFetchingRef = useRef(false);
  const fetchVersionRef = useRef(0);

  // Debounce search query to prevent hammering API on every keystroke
  useEffect(() => {
    if (debounceTimerRef.current) clearTimeout(debounceTimerRef.current);
    debounceTimerRef.current = setTimeout(() => {
      setDebouncedSearch(searchQuery.trim());
    }, 320); // 320ms debounce

    return () => {
      if (debounceTimerRef.current) clearTimeout(debounceTimerRef.current);
    };
  }, [searchQuery]);

  const refreshRecords = useCallback(
    async (force = false) => {
      // Prevent concurrent duplicate fetch runs
      if (isFetchingRef.current && !force) return;
      const version = ++fetchVersionRef.current;
      isFetchingRef.current = true;
      setRefreshing(true);

      try {
        const [recData, statsData] = await Promise.all([
          api.getRecords({
            q: debouncedSearch,
            platform: filterPlatform,
            status: filterStatus,
            limit: 100,
          }),
          api.getStats().catch(() => null),
        ]);

        if (version !== fetchVersionRef.current) return;
        if (recData && Array.isArray(recData.records)) {
          setRecords(recData.records);
          setTotalRecords(recData.total);
        }

        if (statsData) {
          setStats(statsData);
        }
      } catch (e) {
        console.error("Failed to refresh records context:", e);
      } finally {
        if (version === fetchVersionRef.current) {
          setLoading(false);
          setRefreshing(false);
          isFetchingRef.current = false;
        }
      }
    },
    [debouncedSearch, filterPlatform, filterStatus]
  );

  // Synchronous immediate local update on new uploads + lightweight background sync
  const addOrUpdateRecord = useCallback((newRec: DBRecord) => {

    setRecords((prev) => {
      const existsIndex = prev.findIndex(
        (r) =>
          (newRec.cert_hash && r.cert_hash && r.cert_hash.toLowerCase() === newRec.cert_hash.toLowerCase()) ||
          (newRec.cert_id && r.cert_id && r.cert_id.toLowerCase() === newRec.cert_id.toLowerCase())
      );

      if (existsIndex >= 0) {
        const updated = [...prev];
        updated[existsIndex] = { ...updated[existsIndex], ...newRec };
        return updated;
      } else {
        return [newRec, ...prev];
      }
    });

    if (!records.some((r) => (newRec.cert_id && r.cert_id === newRec.cert_id) || (newRec.cert_hash && r.cert_hash === newRec.cert_hash))) {
      setTotalRecords((prev) => prev + 1);
    }

    // Refresh stats in background without blocking UI
    api.getStats()
      .then((s) => {
        if (s) setStats(s);
      })
      .catch(() => {});
  }, [records]);

  // Delete credential via backend API with guaranteed UI sync (Section 11 & 18 Optimistic)
  const deleteRecord = useCallback(
    async (identifier: string): Promise<{ success: boolean; message?: string }> => {
      // Optimistically remove
      const previousRecords = [...records];
      setRecords((prev) =>
        prev.filter(
          (r) =>
            r.cert_id !== identifier &&
            r.cert_hash !== identifier &&
            (!r._id || r._id !== identifier)
        )
      );
      setTotalRecords((prev) => Math.max(0, prev - 1));

      try {
        const res = await api.deleteCertificate(identifier);
        if (res && res.success) {
          api.getStats().then((s) => s && setStats(s)).catch(() => {});
          return { success: true, message: res.message };
        } else {
          // Rollback on server refusal
          setRecords(previousRecords);
          setTotalRecords(previousRecords.length);
          return { success: false, message: "Deletion unsuccessful on server." };
        }
      } catch (err: any) {
        // Rollback on failure
        setRecords(previousRecords);
        setTotalRecords(previousRecords.length);
        console.error("Delete record failed:", err);
        return { success: false, message: err.message || "Failed to delete record from database." };
      }
    },
    [records]
  );

  // Edit credential metadata via backend API
  const updateRecord = useCallback(
    async (
      identifier: string,
      updates: Partial<DBRecord>
    ): Promise<{ success: boolean; message?: string; certificate?: DBRecord }> => {
      try {
        const res = await api.updateCertificate(identifier, updates);
        if (res && res.success) {
          const updatedDoc = res.certificate || updates;
          setRecords((prev) =>
            prev.map((r) => {
              if (r.cert_id === identifier || r.cert_hash === identifier || r._id === identifier) {
                return { ...r, ...updatedDoc };
              }
              return r;
            })
          );
          return { success: true, message: res.message, certificate: res.certificate };
        }
        return { success: false, message: "Update rejected by server." };
      } catch (err: any) {
        console.error("Update record failed:", err);
        return { success: false, message: err.message || "Failed to update record." };
      }
    },
    []
  );

  // Re-verify existing certificate (Verify Again: Authority Enforcement)
  const reverifyRecord = useCallback(
    async (record: DBRecord): Promise<VerificationResult> => {
      const result = await api.reverifyRecord(record);
      if (result) {
        const finalStatus = result.verdict;

        const freshDoc: DBRecord = {
          ...(result.persisted_record || record),
          status: finalStatus,
          is_revoked: finalStatus === "REVOKED",
          confidence_score: result.confidence_score ?? result.match_score ?? result.persisted_record?.confidence_score ?? record.confidence_score,
          verified_at: new Date().toISOString(),
        };

        // Update targeted record in local state directly
        setRecords((prev) => {
          const idx = prev.findIndex(
            (r) =>
              (freshDoc.cert_id && r.cert_id === freshDoc.cert_id) ||
              (freshDoc.cert_hash && r.cert_hash === freshDoc.cert_hash)
          );
          if (idx >= 0) {
            const next = [...prev];
            next[idx] = { ...next[idx], ...freshDoc };
            return next;
          }
          return [freshDoc, ...prev];
        });

        // Update stats
        api.getStats().then((s) => s && setStats(s)).catch(() => {});
      }
      return result;
    },
    []
  );

  useEffect(() => {
    if (!ready || !needsRegistry) {
      setLoading(false);
      return;
    }
    void refreshRecords(true);
    return () => {
      fetchVersionRef.current += 1;
      isFetchingRef.current = false;
    };
  }, [refreshRecords, ready, needsRegistry, user?.id]);

  return (
    <RecordsContext.Provider
      value={{
        records,
        totalRecords,
        stats,
        loading,
        refreshing,
        filterPlatform,
        setFilterPlatform,
        filterStatus,
        setFilterStatus,
        filterInstitution,
        setFilterInstitution,
        searchQuery,
        setSearchQuery,
        refreshRecords,
        addOrUpdateRecord,
        deleteRecord,
        updateRecord,
        reverifyRecord,
      }}
    >
      {children}
    </RecordsContext.Provider>
  );
}

export function useRecords() {
  const context = useContext(RecordsContext);
  if (!context) {
    throw new Error("useRecords must be used within a RecordsProvider");
  }
  return context;
}
