"use client";

import React, { useState, useEffect, useRef, useMemo } from "react";
import { useRouter } from "next/navigation";
import {
  Search,
  UploadCloud,
  ShieldCheck,
  Database,
  Lock,
  BarChart3,
  Settings,
  FileCheck2,
  Briefcase,
  School,
  X,
  ArrowRight,
  ExternalLink,
  Sparkles,
  Command,
} from "lucide-react";
import { useRecords } from "@/context/RecordsContext";
import { useAuth, ROLE_LABELS } from "@/context/AuthContext";

interface CommandPaletteProps {
  isOpen: boolean;
  onClose: () => void;
}

export default function CommandPalette({ isOpen, onClose }: CommandPaletteProps) {
  const router = useRouter();
  const { records } = useRecords();
  const { user } = useAuth();
  const [query, setQuery] = useState("");
  const [selectedIndex, setSelectedIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement | null>(null);

  // Focus input on open
  useEffect(() => {
    if (isOpen) {
      setQuery("");
      setSelectedIndex(0);
      setTimeout(() => inputRef.current?.focus(), 50);
    }
  }, [isOpen]);

  // Global keydown listeners for shortcuts
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        if (isOpen) onClose();
      } else if (e.key === "Escape" && isOpen) {
        onClose();
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, onClose]);

  // Base navigation commands based on user role
  const baseCommands = useMemo(() => {
    const all = [
      {
        id: "upload",
        title: "Upload Credential",
        category: "Verification",
        icon: UploadCloud,
        action: () => {
          router.push("/");
          onClose();
        },
      },
      {
        id: "verify",
        title: "Verify by Credential ID or Hash",
        category: "Verification",
        icon: ShieldCheck,
        action: () => {
          router.push("/");
          onClose();
        },
      },
      {
        id: "records",
        title: "Open Records Database",
        category: "Navigation",
        icon: Database,
        action: () => {
          router.push("/records");
          onClose();
        },
      },
      {
        id: "vault",
        title: "My Digital Credential Vault",
        category: "Navigation",
        icon: Lock,
        role: "student",
        action: () => {
          router.push("/vault");
          onClose();
        },
      },
      {
        id: "analytics",
        title: "Platform Analytics & Telemetry",
        category: "Navigation",
        icon: BarChart3,
        action: () => {
          router.push("/analytics");
          onClose();
        },
      },
      {
        id: "settings",
        title: "Portal Settings",
        category: "Configuration",
        icon: Settings,
        action: () => {
          router.push("/settings");
          onClose();
        },
      },
      {
        id: "institution",
        title: "Institution Registry & Issuance",
        category: "Administration",
        icon: School,
        role: "institution",
        action: () => {
          router.push("/institution");
          onClose();
        },
      },
      {
        id: "verifier",
        title: "Employer Verifier Terminal",
        category: "Administration",
        icon: Briefcase,
        role: "verifier",
        action: () => {
          router.push("/verifier");
          onClose();
        },
      },
      {
        id: "admin",
        title: "System Administration",
        category: "Administration",
        icon: FileCheck2,
        role: "admin",
        action: () => {
          router.push("/admin");
          onClose();
        },
      },
    ];

    // Role pages are listed for their own profile only (admins see the institution and verifier tools too)
    const role = user?.role;
    return all.filter((cmd) => !cmd.role || cmd.role === role || (role === "admin" && cmd.role !== "student"));
  }, [router, onClose, user?.role]);

  // Filtered commands and matched records
  const filteredItems = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return baseCommands;

    const matchedCommands = baseCommands.filter(
      (cmd) =>
        cmd.title.toLowerCase().includes(q) ||
        cmd.category.toLowerCase().includes(q)
    );

    // Also match live records by student name, course, or cert_id
    const matchedRecords = records
      .filter(
        (r) =>
          r.student_name?.toLowerCase().includes(q) ||
          r.course_name?.toLowerCase().includes(q) ||
          r.cert_id?.toLowerCase().includes(q)
      )
      .slice(0, 5)
      .map((r) => ({
        id: `rec-${r.cert_id || r.cert_hash}`,
        title: `${r.student_name || "Candidate"} — ${r.course_name || "Credential"}`,
        category: "Records",
        subtitle: `ID: ${r.cert_id || "N/A"} • ${r.platform || "FirstParty"}`,
        icon: ShieldCheck,
        action: () => {
          router.push(`/verify/${encodeURIComponent(r.cert_id || r.cert_hash || "")}`);
          onClose();
        },
      }));

    return [...matchedCommands, ...matchedRecords];
  }, [baseCommands, query, records, router, onClose]);

  // Keyboard navigation within list
  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setSelectedIndex((idx) => (idx + 1) % Math.max(1, filteredItems.length));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setSelectedIndex((idx) =>
        idx <= 0 ? filteredItems.length - 1 : idx - 1
      );
    } else if (e.key === "Enter") {
      e.preventDefault();
      if (filteredItems[selectedIndex]) {
        filteredItems[selectedIndex].action();
      }
    }
  };

  if (!isOpen) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center pt-16 sm:pt-24 px-4 bg-black/80  animate-in fade-in duration-150"
      onClick={onClose}
    >
      <div
        className="w-full max-w-2xl rounded-3xl bg-[var(--bg-raised)]/95 border border-white/[0.1] shadow-[0_30px_70px_rgba(0,0,0,0.95)] overflow-hidden"
        onClick={(e) => e.stopPropagation()}
        onKeyDown={handleKeyDown}
      >
        {/* Search Input Bar */}
        <div className="flex items-center gap-3 px-5 py-4 border-b border-white/[0.08] bg-white/[0.02]">
          <Search className="w-5 h-5 text-yellow-400 flex-shrink-0" />
          <input
            ref={inputRef}
            type="text"
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setSelectedIndex(0);
            }}
            placeholder="Type a command or search credentials..."
            className="flex-1 bg-transparent text-sm text-white placeholder:text-zinc-500 focus:outline-none font-medium"
          />
          {query && (
            <button
              onClick={() => setQuery("")}
              className="p-1 rounded-lg text-zinc-500 hover:text-white"
            >
              <X className="w-4 h-4" />
            </button>
          )}
          <kbd className="hidden sm:inline-flex items-center gap-0.5 px-2 py-0.5 rounded-lg bg-white/[0.06] text-[10px] font-mono text-zinc-400 border border-white/[0.08]">
            ESC
          </kbd>
        </div>

        {/* Results List */}
        <div className="max-h-[60vh] overflow-y-auto p-2 divide-y divide-white/[0.04]">
          {filteredItems.length === 0 ? (
            <div className="py-12 text-center text-zinc-500 space-y-1">
              <p className="text-xs font-mono">No matching commands or credentials found.</p>
              <p className="text-[11px] text-zinc-600">Try searching for &quot;Upload&quot;, &quot;Records&quot;, or a student name.</p>
            </div>
          ) : (
            filteredItems.map((item, idx) => {
              const Icon = item.icon;
              const isSelected = idx === selectedIndex;

              return (
                <button
                  key={item.id}
                  onClick={item.action}
                  onMouseEnter={() => setSelectedIndex(idx)}
                  className={`w-full flex items-center justify-between p-3 rounded-2xl text-left transition-all ${
                    isSelected
                      ? "bg-yellow-400/10 text-white border border-yellow-400/30 shadow-md shadow-yellow-500/10"
                      : "text-zinc-300 hover:bg-white/[0.03]"
                  }`}
                >
                  <div className="flex items-center gap-3 min-w-0">
                    <div
                      className={`w-8 h-8 rounded-xl flex items-center justify-center flex-shrink-0 ${
                        isSelected
                          ? "bg-yellow-400 text-black font-bold"
                          : "bg-white/[0.04] text-zinc-400 border border-white/[0.08]"
                      }`}
                    >
                      <Icon className="w-4 h-4" />
                    </div>
                    <div className="min-w-0">
                      <div className="text-xs font-semibold truncate flex items-center gap-2">
                        <span>{item.title}</span>
                      </div>
                      {"subtitle" in item && item.subtitle && (
                        <p className="text-[10px] font-mono text-zinc-500 truncate mt-0.5">
                          {item.subtitle}
                        </p>
                      )}
                    </div>
                  </div>

                  <div className="flex items-center gap-2 flex-shrink-0 ml-3">
                    <span className="text-[9px] font-mono uppercase px-2 py-0.5 rounded-md bg-white/[0.04] text-zinc-500 border border-white/[0.06]">
                      {item.category}
                    </span>
                    {isSelected && <ArrowRight className="w-3.5 h-3.5 text-yellow-400" />}
                  </div>
                </button>
              );
            })
          )}
        </div>

        {/* Footer info bar */}
        <div className="px-5 py-2.5 border-t border-white/[0.06] bg-[var(--bg-surface)]/95 text-[11px] font-mono text-zinc-500 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <span><kbd className="text-zinc-400">↑↓</kbd> navigate</span>
            <span><kbd className="text-zinc-400">↵</kbd> select</span>
          </div>
          <span className="text-[10px] text-zinc-600">
            Profile: <strong className="text-yellow-400 uppercase">{user ? ROLE_LABELS[user.role] : "Signed out"}</strong>
          </span>
        </div>
      </div>
    </div>
  );
}
