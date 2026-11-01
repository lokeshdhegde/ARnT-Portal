"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  ShieldCheck,
  Database,
  Lock,
  BarChart3,
  Settings as SettingsIcon,
  CheckCircle2,
  Menu,
  X,
  FileCheck2,
  Sparkles,
  User,
  Briefcase,
  School,
  Command,
  ChevronDown,
  Power,
  LogIn,
} from "lucide-react";
import { useRecords } from "@/context/RecordsContext";
import { useAuth, ROLE_LABELS } from "@/context/AuthContext";
import { api, UserRole } from "@/lib/api";
import dynamic from "next/dynamic";
const CommandPalette = dynamic(() => import("./CommandPalette"));
const ProfileModal = dynamic(() => import("./ProfileModal"));

export default function Navbar() {
  const pathname = usePathname();
  const { totalRecords } = useRecords();
  const { user, ready } = useAuth();
  const [isLive, setIsLive] = useState(true);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [isCommandPaletteOpen, setIsCommandPaletteOpen] = useState(false);
  const [isProfileOpen, setIsProfileOpen] = useState(false);
  const [isStopped, setIsStopped] = useState(false);

  const handleStopAll = async () => {
    if (!window.confirm("Stop all ARTPortal services (the web portal, and the API with its blockchain)?")) return;
    try {
      await api.shutdownAll();
      setIsStopped(true);
    } catch (err) {
      window.alert(`Could not stop services: ${err instanceof Error ? err.message : err}`);
    }
  };

  useEffect(() => {
    let interval: NodeJS.Timeout | null = null;

    const check = () => {
      if (typeof document !== "undefined" && document.hidden) return;
      if (typeof navigator !== "undefined" && !navigator.onLine) {
        setIsLive(false);
        return;
      }
      api.checkHealth()
        .then((h) => setIsLive(h.status === "ok"))
        .catch(() => setIsLive(false));
    };

    check();
    interval = setInterval(check, 25000);

    const handleVisibilityChange = () => {
      if (!document.hidden) check();
    };
    const handleOnline = () => {
      setIsLive(true);
      check();
    };
    const handleOffline = () => {
      setIsLive(false);
    };

    window.addEventListener("visibilitychange", handleVisibilityChange);
    window.addEventListener("online", handleOnline);
    window.addEventListener("offline", handleOffline);

    return () => {
      if (interval) clearInterval(interval);
      window.removeEventListener("visibilitychange", handleVisibilityChange);
      window.removeEventListener("online", handleOnline);
      window.removeEventListener("offline", handleOffline);
    };
  }, []);

  // Role-adaptive Navigation Links (signed-out visitors get the public pages)
  const getNavLinks = (role?: UserRole) => {
    switch (role) {
      case "admin":
        return [
          { name: "Dashboard", href: "/admin", icon: FileCheck2 },
          { name: "Records", href: "/records", icon: Database, badge: totalRecords },
          { name: "Verify", href: "/", icon: ShieldCheck },
          { name: "Analytics", href: "/analytics", icon: BarChart3 },
          { name: "Settings", href: "/settings", icon: SettingsIcon },
        ];
      case "institution":
        return [
          { name: "Institution Portal", href: "/institution", icon: School },
          { name: "Records", href: "/records", icon: Database, badge: totalRecords },
          { name: "Verify", href: "/", icon: ShieldCheck },
          { name: "Analytics", href: "/analytics", icon: BarChart3 },
          { name: "Settings", href: "/settings", icon: SettingsIcon },
        ];
      case "verifier":
        return [
          { name: "Candidate Lookup", href: "/verifier", icon: Briefcase },
          { name: "Verify", href: "/", icon: ShieldCheck },
          { name: "Records", href: "/records", icon: Database, badge: totalRecords },
          { name: "Analytics", href: "/analytics", icon: BarChart3 },
          { name: "Settings", href: "/settings", icon: SettingsIcon },
        ];
      case "student":
        return [
          { name: "Verify", href: "/", icon: ShieldCheck },
          { name: "My Credentials", href: "/vault", icon: Lock },
          { name: "Records", href: "/records", icon: Database, badge: totalRecords },
          { name: "Analytics", href: "/analytics", icon: BarChart3 },
          { name: "Settings", href: "/settings", icon: SettingsIcon },
        ];
      default:
        return [
          { name: "Verify", href: "/", icon: ShieldCheck },
          { name: "Records", href: "/records", icon: Database, badge: totalRecords },
          { name: "Analytics", href: "/analytics", icon: BarChart3 },
          { name: "Settings", href: "/settings", icon: SettingsIcon },
        ];
    }
  };

  const navLinks = getNavLinks(user?.role);

  return (
    <>
      <header className="sticky top-3 z-40 w-full px-3 sm:px-6">
        <div className="max-w-7xl mx-auto flex items-center justify-between gap-3 p-2 sm:p-2.5 rounded-2xl bg-[var(--bg-surface)]/95  border border-white/[0.08] shadow-[0_15px_40px_rgba(0,0,0,0.85)]">
          {/* Brand Logo */}
          <Link href="/" className="flex items-center gap-2.5 pl-1 group">
            <div className="w-8 h-8 rounded-xl bg-gradient-to-tr from-yellow-500 via-amber-400 to-yellow-200 text-black flex items-center justify-center font-black shadow-md shadow-yellow-500/20 group-hover:scale-105 transition-transform duration-200">
              <ShieldCheck className="w-4 h-4 text-black stroke-[2.5]" />
            </div>
            <div>
              <div className="font-extrabold text-sm sm:text-base tracking-tight flex items-center gap-1.5 text-white">
                <span>ART</span>
                <span className="text-yellow-400">Portal</span>

              </div>
              <p className="text-[9px] text-zinc-500 font-mono tracking-wider hidden sm:block">
                CREDENTIAL VERIFIER
              </p>
            </div>
          </Link>

          {/* Center Floating Glass Navigation Items (Desktop) */}
          <nav className="hidden lg:flex items-center gap-1 bg-white/[0.03] p-1 rounded-xl border border-white/[0.06]">
            {navLinks.map((link) => {
              const Icon = link.icon;
              const isActive = pathname === link.href;

              return (
                <Link
                  key={link.href}
                  href={link.href}
                  className={`relative flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-all duration-200 ${isActive
                    ? "bg-white/[0.1] text-white shadow-sm border border-white/[0.12]"
                    : "text-zinc-400 hover:text-white hover:bg-white/[0.04]"
                    }`}
                >
                  <Icon className={`w-3.5 h-3.5 ${isActive ? "text-yellow-400" : "text-zinc-500"}`} />
                  <span>{link.name}</span>
                  {link.badge !== undefined && link.badge > 0 && (
                    <span
                      className={`text-[9px] font-mono px-1.5 py-0.2 rounded-full font-bold ml-0.5 ${isActive
                        ? "bg-yellow-400/20 text-yellow-300"
                        : "bg-white/[0.06] text-zinc-400"
                        }`}
                    >
                      {link.badge}
                    </span>
                  )}
                  {isActive && (
                    <span className="absolute -bottom-1 left-3 right-3 h-[2px] bg-yellow-400 rounded-full shadow-[0_0_8px_#facc15]" />
                  )}
                </Link>
              );
            })}
          </nav>

          {/* Right Action Items */}
          <div className="flex items-center gap-2 pr-1">
            {/* Quick Command Palette Button (⌘K) */}
            <button
              onClick={() => setIsCommandPaletteOpen(true)}
              className="hidden sm:flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl bg-white/[0.03] hover:bg-white/[0.06] border border-white/[0.08] text-zinc-400 hover:text-white text-xs font-medium transition-colors"
              title="Search or jump to command (Ctrl+K)"
            >
              <Command className="w-3.5 h-3.5 text-zinc-500" />
              <span className="text-[11px] text-zinc-400">Search</span>
              <kbd className="text-[9px] font-mono px-1 py-0.2 rounded bg-white/[0.06] text-zinc-500 border border-white/[0.08]">
                ⌘K
              </kbd>
            </button>

            {/* System Live Status */}
            <div className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl bg-white/[0.03] border border-white/[0.08] text-[11px] font-mono text-zinc-300">
              <span className="relative flex h-2 w-2">
                <span
                  className={`animate-ping absolute inline-flex h-full w-full rounded-full opacity-75 ${isLive ? "bg-emerald-400" : "bg-rose-500"
                    }`}
                />
                <span
                  className={`relative inline-flex rounded-full h-2 w-2 ${isLive ? "bg-emerald-400" : "bg-rose-500"
                    }`}
                />
              </span>
              <span className="font-bold text-[10px] uppercase tracking-wider text-white hidden sm:inline">
                {isLive ? "SYSTEM LIVE" : "OFFLINE"}
              </span>
            </div>

            {/* Profile Menu Trigger, or Sign In when signed out (nothing until the session check is done) */}
            {!ready ? null : user ? (
              <button
                onClick={() => setIsProfileOpen(true)}
                className="flex items-center gap-2 px-2.5 py-1.5 rounded-xl bg-white/[0.03] hover:bg-white/[0.06] border border-white/[0.08] text-xs font-semibold text-zinc-200 transition-colors"
                title="Account Profile & Settings"
              >
                <div className="w-5 h-5 rounded-full bg-yellow-400/20 text-yellow-400 flex items-center justify-center font-bold text-[10px] border border-yellow-400/30">
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
                </div>
                <div className="text-left hidden md:block leading-tight">
                  <div className="text-[11px] font-bold text-white truncate max-w-[140px]">{user.name}</div>
                  <div className="text-[9px] font-mono text-yellow-400">{ROLE_LABELS[user.role]}</div>
                </div>
                <ChevronDown className="w-3 h-3 text-zinc-500 ml-0.5" />
              </button>
            ) : (
              <Link
                href="/login"
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-yellow-400 hover:bg-yellow-300 text-black text-xs font-bold whitespace-nowrap transition-colors"
              >
                <LogIn className="w-3.5 h-3.5" />
                <span>Sign In</span>
              </Link>
            )}

            {/* Kill Switch: stop all services */}
            <button
              onClick={handleStopAll}
              className="flex items-center justify-center w-8 h-8 rounded-xl border bg-white/[0.03] border-white/[0.08] text-rose-400 hover:text-white hover:bg-rose-500/20 hover:border-rose-500/40 transition-colors"
              title="Stop all services"
              aria-label="Stop all services"
            >
              <Power className="w-3.5 h-3.5" />
            </button>

            {/* Settings Quick Icon */}
            <Link
              href="/settings"
              className={`flex items-center justify-center w-8 h-8 rounded-xl border transition-colors ${pathname === "/settings"
                ? "bg-yellow-400/10 text-yellow-400 border-yellow-400/30"
                : "bg-white/[0.03] border-white/[0.08] text-zinc-400 hover:text-white hover:bg-white/[0.06]"
                }`}
              title="Portal Settings"
            >
              <SettingsIcon className="w-3.5 h-3.5" />
            </Link>

            {/* Mobile Menu Trigger */}
            <button
              onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
              className="lg:hidden p-2 rounded-xl bg-white/[0.04] text-zinc-300 hover:text-white border border-white/[0.08]"
              aria-label="Toggle Menu"
            >
              {mobileMenuOpen ? <X className="w-4 h-4" /> : <Menu className="w-4 h-4" />}
            </button>
          </div>
        </div>

        {/* Mobile Menu Drawer */}
        {mobileMenuOpen && (
          <div className="lg:hidden mt-2 p-3 rounded-2xl bg-[var(--bg-raised)]/95  border border-white/[0.1] shadow-2xl flex flex-col gap-1 animate-in slide-in-from-top-2">
            <div className="p-2 border-b border-white/[0.06] mb-1 flex items-center justify-between">
              <span className="text-xs font-mono text-zinc-400">
                {user ? (
                  <>
                    Signed in as: <strong className="text-yellow-400 uppercase">{ROLE_LABELS[user.role]}</strong>
                  </>
                ) : (
                  "Not signed in"
                )}
              </span>
              {user ? (
                <button
                  onClick={() => {
                    setMobileMenuOpen(false);
                    setIsProfileOpen(true);
                  }}
                  className="text-xs text-zinc-300 hover:text-yellow-400 underline font-medium"
                >
                  Account
                </button>
              ) : (
                <Link
                  href="/login"
                  onClick={() => setMobileMenuOpen(false)}
                  className="text-xs text-zinc-300 hover:text-yellow-400 underline font-medium"
                >
                  Sign In
                </Link>
              )}
            </div>

            {navLinks.map((link) => {
              const Icon = link.icon;
              const isActive = pathname === link.href;
              return (
                <Link
                  key={link.href}
                  href={link.href}
                  onClick={() => setMobileMenuOpen(false)}
                  className={`flex items-center justify-between p-2.5 rounded-xl text-xs font-semibold transition-colors ${isActive
                    ? "bg-yellow-400/10 text-yellow-300 border border-yellow-400/20"
                    : "text-zinc-400 hover:text-white hover:bg-white/[0.04]"
                    }`}
                >
                  <div className="flex items-center gap-2.5">
                    <Icon className={`w-4 h-4 ${isActive ? "text-yellow-400" : "text-zinc-500"}`} />
                    <span>{link.name}</span>
                  </div>
                  {link.badge !== undefined && link.badge > 0 && (
                    <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-white/[0.08] text-zinc-300 font-bold">
                      {link.badge}
                    </span>
                  )}
                </Link>
              );
            })}
          </div>
        )}
      </header>

      {isStopped && (
        <div className="fixed inset-0 z-[100] flex items-center justify-center bg-black/90 ">
          <div className="text-center p-6 rounded-2xl bg-[var(--bg-raised)] border border-white/[0.1]">
            <Power className="w-6 h-6 text-rose-400 mx-auto mb-3" />
            <p className="text-sm font-semibold text-white">All ARTPortal services stopped.</p>
            <p className="text-xs text-zinc-400 mt-1">You can close this tab.</p>
          </div>
        </div>
      )}

      {/* Global Command Palette */}
      {isCommandPaletteOpen && <CommandPalette
        isOpen={isCommandPaletteOpen}
        onClose={() => setIsCommandPaletteOpen(false)}
      />}

      {/* User Profile Modal */}
      {isProfileOpen && <ProfileModal
        isOpen={isProfileOpen}
        onClose={() => setIsProfileOpen(false)}
      />}
    </>
  );
}
