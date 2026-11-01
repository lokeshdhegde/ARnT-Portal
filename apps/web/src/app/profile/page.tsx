"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  User,
  LogOut,
  Settings as SettingsIcon,
  FileCheck2,
  School,
  ArrowRight,
  Save,
  RefreshCw,
  Pencil,
} from "lucide-react";
import { useAuth, useRequireRole, ROLE_LABELS, ROLE_HOME } from "@/context/AuthContext";
import { useToast } from "@/context/ToastContext";
import { UserProfile } from "@/lib/api";

function ProfileEditor({ user }: { user: UserProfile }) {
  const { updateProfile } = useAuth();
  const { showToast } = useToast();
  const [name, setName] = useState(user.name);
  const [institutionName, setInstitutionName] = useState(user.institution_name || "");
  const [saving, setSaving] = useState(false);

  const changed = name.trim() !== user.name || institutionName.trim() !== (user.institution_name || "");

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await updateProfile({ name: name.trim(), institution_name: institutionName.trim() });
      showToast("Profile Updated", "Your profile details were saved.", "success");
    } catch (err) {
      showToast("Update Failed", err instanceof Error ? err.message : "Could not save the profile.", "error");
    } finally {
      setSaving(false);
    }
  };

  const inputClass =
    "w-full px-3.5 py-2.5 rounded-xl bg-[var(--bg-surface)] border border-white/[0.1] text-white text-xs font-semibold focus:outline-none focus:border-yellow-400 transition-colors";

  return (
    <form onSubmit={handleSave} className="space-y-4">
      <div>
        <label htmlFor="profile-name" className="block text-[10px] font-mono uppercase text-zinc-500 mb-1 font-semibold">
          Name
        </label>
        <input id="profile-name" value={name} onChange={(e) => setName(e.target.value)} required className={inputClass} />
      </div>

      <div>
        <label htmlFor="profile-institution" className="block text-[10px] font-mono uppercase text-zinc-500 mb-1 font-semibold">
          {user.role === "institution" ? "Institution Name (printed on issued certificates)" : "Institution / Organisation"}
        </label>
        <input
          id="profile-institution"
          value={institutionName}
          onChange={(e) => setInstitutionName(e.target.value)}
          required={user.role === "institution"}
          className={inputClass}
        />
      </div>

      <div className="flex justify-end">
        <button
          type="submit"
          disabled={saving || !changed}
          className="px-4 py-2 rounded-xl bg-yellow-400 hover:bg-yellow-300 text-black text-xs font-bold inline-flex items-center gap-1.5 transition-colors disabled:opacity-50"
        >
          {saving ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Save className="w-3.5 h-3.5" />}
          <span>{saving ? "Saving..." : "Save Changes"}</span>
        </button>
      </div>
    </form>
  );
}

export default function ProfilePage() {
  const router = useRouter();
  const user = useRequireRole("admin", "institution", "student", "verifier");
  const { logout } = useAuth();
  const { showToast } = useToast();

  if (!user) {
    return <div className="py-24 text-center text-xs font-mono text-zinc-400">Checking your session...</div>;
  }

  const handleSignOut = () => {
    logout();
    showToast("Signed Out", "You have been signed out of ARTPortal.", "info");
    router.push("/login");
  };

  const RoleIcon = user.role === "admin" ? FileCheck2 : user.role === "institution" ? School : User;
  const readOnly = [
    { label: "Login ID", value: user.email },
    { label: "Profile", value: ROLE_LABELS[user.role] },
    { label: "Student ID", value: user.student_id },
    { label: "Wallet", value: user.wallet },
  ].filter((f) => f.value);

  return (
    <div className="py-8 max-w-2xl mx-auto space-y-6 animate-in fade-in duration-300">
      {/* Header Banner */}
      <div className="p-6 rounded-3xl bg-[var(--bg-raised)]/95  border border-white/[0.08] shadow-2xl">
        <div className="flex items-start justify-between flex-wrap gap-4">
          <div className="flex items-center gap-3.5 min-w-0">
            <div className="w-12 h-12 flex-shrink-0 rounded-2xl bg-gradient-to-tr from-yellow-500 via-amber-400 to-yellow-200 text-black flex items-center justify-center shadow-lg shadow-yellow-500/20">
              <RoleIcon className="w-6 h-6 stroke-[2.5]" />
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2 flex-wrap">
                <h1 className="text-xl font-extrabold text-white truncate">{user.name}</h1>
                <span className="px-2 py-0.5 rounded-full bg-yellow-400/10 text-yellow-400 text-[10px] font-mono font-bold border border-yellow-400/20 uppercase">
                  {ROLE_LABELS[user.role]}
                </span>
              </div>
              <p className="text-xs text-zinc-400 font-mono mt-0.5">{user.email}</p>
            </div>
          </div>

          <button
            onClick={handleSignOut}
            className="px-3.5 py-2 rounded-xl bg-rose-500/10 hover:bg-rose-500/20 border border-rose-500/20 text-rose-400 text-xs font-semibold inline-flex items-center gap-1.5 transition-colors"
          >
            <LogOut className="w-3.5 h-3.5" />
            <span>Sign Out</span>
          </button>
        </div>
      </div>

      {/* Account Details Card */}
      <div className="p-6 rounded-3xl bg-[var(--bg-surface)]/95  border border-white/[0.08] shadow-xl space-y-6">
        <div className="flex items-center justify-between border-b border-white/[0.06] pb-4">
          <div>
            <h2 className="text-sm font-bold text-white uppercase tracking-wider font-mono">Account Profile</h2>
            <p className="text-[11px] text-zinc-400 mt-0.5">Your ARTPortal account as stored by the API.</p>
          </div>
          <Pencil className="w-4 h-4 text-zinc-500" />
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          {readOnly.map((f) => (
            <div key={f.label} className="p-4 rounded-2xl bg-[var(--bg-surface)] border border-white/[0.05] min-w-0">
              <span className="text-[10px] font-mono uppercase text-zinc-500 block font-semibold">{f.label}</span>
              <span className="text-xs font-mono font-bold text-white mt-0.5 block truncate">{f.value}</span>
            </div>
          ))}
        </div>

        <ProfileEditor key={`${user.name}|${user.institution_name}`} user={user} />

        {/* Quick Navigation Links */}
        <div className="pt-4 border-t border-white/[0.06] flex items-center justify-between flex-wrap gap-3">
          <Link
            href={ROLE_HOME[user.role]}
            className="px-4 py-2 rounded-xl bg-yellow-400 hover:bg-yellow-300 text-black text-xs font-bold inline-flex items-center gap-1.5 transition-colors"
          >
            <span>Go to My Dashboard</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </Link>

          <Link
            href="/settings"
            className="px-3.5 py-2 rounded-xl bg-white/[0.04] hover:bg-white/[0.08] text-zinc-300 hover:text-white text-xs font-semibold inline-flex items-center gap-1.5 transition-colors border border-white/[0.06]"
          >
            <SettingsIcon className="w-3.5 h-3.5" />
            <span>Settings</span>
          </Link>
        </div>
      </div>
    </div>
  );
}
