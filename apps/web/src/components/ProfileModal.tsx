"use client";

import React from "react";
import { useRouter } from "next/navigation";
import { X, User, LogOut, Settings as SettingsIcon, FileCheck2, School, ArrowRight } from "lucide-react";
import { useAuth, ROLE_LABELS, ROLE_HOME } from "@/context/AuthContext";
import { useToast } from "@/context/ToastContext";

interface ProfileModalProps {
  isOpen: boolean;
  onClose: () => void;
}

export default function ProfileModal({ isOpen, onClose }: ProfileModalProps) {
  const router = useRouter();
  const { user, logout } = useAuth();
  const { showToast } = useToast();

  if (!isOpen || !user) return null;

  const handleLogout = () => {
    logout();
    showToast("Signed Out", "You have been signed out of ARTPortal.", "info");
    onClose();
    router.push("/login");
  };

  const handleNavigate = (path: string) => {
    onClose();
    router.push(path);
  };

  const RoleIcon = user.role === "admin" ? FileCheck2 : user.role === "institution" ? School : User;
  const details = [
    { label: "Login ID", value: user.email, mono: true },
    { label: "Profile", value: ROLE_LABELS[user.role] },
    { label: "Institution", value: user.institution_name },
    { label: "Student ID", value: user.student_id, mono: true },
  ];

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80  animate-in fade-in duration-150"
      onClick={onClose}
    >
      <div
        className="w-full max-w-md rounded-3xl bg-[var(--bg-raised)] border border-white/[0.1] shadow-[0_30px_70px_rgba(0,0,0,0.95)] overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Top Header */}
        <div className="flex items-center justify-between p-6 border-b border-white/[0.08] bg-white/[0.02]">
          <div className="flex items-center gap-3 min-w-0">
            <div className="w-10 h-10 flex-shrink-0 rounded-2xl bg-gradient-to-tr from-yellow-500 to-amber-300 text-black flex items-center justify-center shadow-md shadow-yellow-500/20">
              <RoleIcon className="w-5 h-5 stroke-[2.5]" />
            </div>
            <div className="min-w-0">
              <h2 className="text-sm font-extrabold text-white flex items-center gap-2">
                <span className="truncate">{user.name}</span>
                <span className="w-2 h-2 flex-shrink-0 rounded-full bg-emerald-400" />
              </h2>
              <p className="text-[11px] text-zinc-400 font-mono">{ROLE_LABELS[user.role]}</p>
            </div>
          </div>

          <button
            onClick={onClose}
            className="p-2 rounded-xl bg-white/[0.04] hover:bg-white/[0.08] text-zinc-400 hover:text-white transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Content Body */}
        <div className="p-6 space-y-4">
          <div className="p-4 rounded-2xl bg-[var(--bg-surface)] border border-white/[0.06] space-y-2.5">
            {details
              .filter((d) => d.value)
              .map((d) => (
                <div key={d.label} className="flex items-center justify-between gap-3 text-xs">
                  <span className="text-zinc-500 font-mono text-[10px] uppercase">{d.label}</span>
                  <span className={`text-zinc-200 font-medium truncate max-w-[220px] ${d.mono ? "font-mono" : ""}`}>{d.value}</span>
                </div>
              ))}
          </div>

          <div className="space-y-2 pt-2">
            {[
              { path: ROLE_HOME[user.role], label: "My Dashboard", Icon: ArrowRight },
              { path: "/profile", label: "Profile Details", Icon: User },
              { path: "/settings", label: "Settings", Icon: SettingsIcon },
            ].map(({ path, label, Icon }) => (
              <button
                key={path}
                onClick={() => handleNavigate(path)}
                className="w-full p-3 rounded-2xl bg-white/[0.03] hover:bg-white/[0.06] border border-white/[0.06] text-left flex items-center justify-between text-xs font-semibold text-zinc-200 hover:text-white transition-colors"
              >
                <div className="flex items-center gap-2.5">
                  <Icon className="w-4 h-4 text-zinc-400" />
                  <span>{label}</span>
                </div>
                <ArrowRight className="w-3.5 h-3.5 text-zinc-500" />
              </button>
            ))}
          </div>
        </div>

        {/* Footer with Sign Out */}
        <div className="p-4 border-t border-white/[0.08] bg-white/[0.02] flex items-center justify-between">
          <span className="text-[10px] font-mono text-zinc-500">Session: Active</span>

          <button
            onClick={handleLogout}
            className="px-4 py-2 rounded-xl bg-rose-500/10 hover:bg-rose-500/20 text-rose-400 border border-rose-500/20 text-xs font-semibold inline-flex items-center gap-1.5 transition-colors"
          >
            <LogOut className="w-3.5 h-3.5" />
            <span>Sign Out</span>
          </button>
        </div>
      </div>
    </div>
  );
}
