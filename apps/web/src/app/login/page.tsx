"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import {
  Lock,
  Mail,
  User,
  Building2,
  ArrowRight,
  RefreshCw,
  AlertCircle,
  FileCheck2,
  School,
  Briefcase,
  GraduationCap,
  IdCard,
} from "lucide-react";
import { useAuth, ROLE_LABELS, ROLE_HOME } from "@/context/AuthContext";
import { useToast } from "@/context/ToastContext";
import { api, RegisterInput, UserProfile, UserRole } from "@/lib/api";

const ROLE_ICONS: Record<UserRole, React.ElementType> = {
  admin: FileCheck2,
  institution: School,
  student: GraduationCap,
  verifier: Briefcase,
};

const inputClass =
  "w-full pl-10 pr-3.5 py-3 rounded-xl bg-[var(--bg-surface)] border border-white/[0.1] text-white text-xs font-medium focus:outline-none focus:border-yellow-400 transition-colors";
const labelClass = "block text-[10px] font-mono uppercase text-zinc-400 mb-1.5 font-semibold";

function Field({
  label,
  icon: Icon,
  ...input
}: { label: string; icon: React.ElementType } & React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <label className="block">
      <span className={labelClass}>{label}</span>
      <span className="relative block">
        <Icon className="absolute left-3.5 top-1/2 -translate-y-1/2 w-4 h-4 text-zinc-500" />
        <input {...input} className={inputClass} />
      </span>
    </label>
  );
}

export default function LoginPage() {
  const router = useRouter();
  const { user, login, register, logout } = useAuth();
  const { showToast } = useToast();

  const [mode, setMode] = useState<"signin" | "register">("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [role, setRole] = useState<RegisterInput["role"]>("student");
  const [institutionName, setInstitutionName] = useState("");
  const [studentId, setStudentId] = useState("");
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const finish = async (attempt: Promise<UserProfile>, verb: string) => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const profile = await attempt;
      showToast(verb, `${profile.name} • ${ROLE_LABELS[profile.role]}`, "success");
      router.push(ROLE_HOME[profile.role]);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Could not reach the API.";
      setErrorMsg(msg);
      showToast("Authentication Failed", msg, "error");
    } finally {
      setLoading(false);
    }
  };

  const handleSignIn = (e: React.FormEvent) => {
    e.preventDefault();
    finish(login(email, password), "Signed In");
  };

  const handleRegister = (e: React.FormEvent) => {
    e.preventDefault();
    finish(
      register({
        name,
        email,
        password,
        role,
        institution_name: institutionName || undefined,
        student_id: role === "student" ? studentId || undefined : undefined,
      }),
      "Account Created"
    );
  };

  return (
    <div className="py-12 max-w-lg mx-auto space-y-8 animate-in fade-in duration-300">
      {/* Brand Header */}
      <div className="text-center space-y-2.5">
        <div className="inline-flex items-center gap-2 px-3.5 py-1 rounded-full bg-white/[0.04] border border-white/[0.08]  text-xs font-mono text-zinc-300">
          <span className="w-1.5 h-1.5 rounded-full bg-yellow-400 animate-pulse" />
          <span>CRYPTOGRAPHIC IDENTITY GATEWAY</span>
        </div>
        <h1 className="text-3xl sm:text-4xl font-extrabold text-white tracking-tight">
          ART<span className="shimmer-gold-text">Portal</span>
        </h1>
        <p className="text-xs sm:text-sm text-zinc-400 max-w-sm mx-auto">
          Sign in with your admin, institution, student or verifier profile.
        </p>
      </div>

      {user && (
        <div className="p-4 rounded-2xl bg-emerald-500/[0.06] border border-emerald-500/30 text-xs flex items-center justify-between gap-3 flex-wrap">
          <span className="text-emerald-300">
            Signed in as <strong>{user.name}</strong> ({ROLE_LABELS[user.role]})
          </span>
          <span className="flex gap-2">
            <Link href={ROLE_HOME[user.role]} className="px-3 py-1.5 rounded-lg bg-emerald-500/20 text-emerald-200 font-semibold">
              Dashboard
            </Link>
            <button onClick={logout} className="px-3 py-1.5 rounded-lg bg-white/[0.06] text-zinc-200 font-semibold">
              Sign Out
            </button>
          </span>
        </div>
      )}

      <div className="p-6 sm:p-8 rounded-3xl bg-[var(--bg-raised)]/95  border border-white/[0.08] shadow-2xl space-y-6">
        {/* Mode Selector */}
        <div className="grid grid-cols-2 gap-2.5 p-1 rounded-2xl bg-white/[0.03] border border-white/[0.06]">
          {(["signin", "register"] as const).map((m) => (
            <button
              key={m}
              type="button"
              onClick={() => {
                setMode(m);
                setErrorMsg(null);
              }}
              className={`py-3 px-3 rounded-xl text-xs font-bold transition-all ${
                mode === m
                  ? "bg-yellow-400 text-black shadow-lg shadow-yellow-500/20 ring-1 ring-yellow-400"
                  : "text-zinc-400 hover:text-white hover:bg-white/[0.04]"
              }`}
            >
              {m === "signin" ? "Sign In" : "Create Account"}
            </button>
          ))}
        </div>

        {errorMsg && (
          <div className="p-3.5 rounded-2xl bg-rose-500/10 border border-rose-500/20 text-rose-400 text-xs font-semibold flex items-center gap-2 animate-in fade-in">
            <AlertCircle className="w-4 h-4 flex-shrink-0" />
            <span>{errorMsg}</span>
          </div>
        )}

        {mode === "signin" ? (
          <form onSubmit={handleSignIn} className="space-y-4">
            <Field label="Email / Login ID" icon={Mail} type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="username" />
            <Field label="Password" icon={Lock} type="password" value={password} onChange={(e) => setPassword(e.target.value)} required autoComplete="current-password" />

            <button
              type="submit"
              disabled={loading}
              className="w-full py-3.5 rounded-2xl bg-yellow-400 hover:bg-yellow-300 text-black font-extrabold text-xs transition-all shadow-lg shadow-yellow-500/20 inline-flex items-center justify-center gap-2 disabled:opacity-50"
            >
              {loading ? <RefreshCw className="w-4 h-4 animate-spin" /> : <ArrowRight className="w-4 h-4 stroke-[2.5]" />}
              <span>{loading ? "Authenticating..." : "Sign In"}</span>
            </button>
          </form>
        ) : (
          <form onSubmit={handleRegister} className="space-y-4">
            <Field label="Full Name" icon={User} value={name} onChange={(e) => setName(e.target.value)} required autoComplete="name" />
            <Field label="Email" icon={Mail} type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="username" />
            <Field label="Password (at least 8 characters)" icon={Lock} type="password" value={password} onChange={(e) => setPassword(e.target.value)} required minLength={8} autoComplete="new-password" />

            <div>
              <span className={labelClass}>Profile</span>
              <div className="grid grid-cols-3 gap-2">
                {(["institution", "student", "verifier"] as const).map((r) => {
                  const Icon = ROLE_ICONS[r];
                  return (
                    <button
                      key={r}
                      type="button"
                      onClick={() => setRole(r)}
                      className={`py-2.5 rounded-xl text-xs font-bold border inline-flex items-center justify-center gap-1.5 transition-all ${
                        role === r
                          ? "bg-yellow-400/15 border-yellow-400/60 text-yellow-300"
                          : "bg-white/[0.02] border-white/[0.08] text-zinc-400 hover:text-white"
                      }`}
                    >
                      <Icon className="w-3.5 h-3.5" />
                      <span>{ROLE_LABELS[r]}</span>
                    </button>
                  );
                })}
              </div>
            </div>

            <Field
              label={role === "institution" ? "Institution Name" : "Institution / Organisation (optional)"}
              icon={Building2}
              value={institutionName}
              onChange={(e) => setInstitutionName(e.target.value)}
              required={role === "institution"}
            />
            {role === "student" && (
              <Field label="Student ID (as printed on your certificates)" icon={IdCard} value={studentId} onChange={(e) => setStudentId(e.target.value)} />
            )}

            <button
              type="submit"
              disabled={loading}
              className="w-full py-3.5 rounded-2xl bg-yellow-400 hover:bg-yellow-300 text-black font-extrabold text-xs transition-all shadow-lg shadow-yellow-500/20 inline-flex items-center justify-center gap-2 disabled:opacity-50"
            >
              {loading ? <RefreshCw className="w-4 h-4 animate-spin" /> : <ArrowRight className="w-4 h-4 stroke-[2.5]" />}
              <span>{loading ? "Creating account..." : "Create Account"}</span>
            </button>
          </form>
        )}

        <div className="text-center pt-2 border-t border-white/[0.06]">
          <Link href="/" className="text-[11px] text-zinc-400 hover:text-yellow-400 transition-colors font-mono">
            ← Return to Public Verification Portal
          </Link>
        </div>
      </div>
    </div>
  );
}
