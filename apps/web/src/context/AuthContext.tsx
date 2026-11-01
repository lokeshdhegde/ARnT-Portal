"use client";

import React, { createContext, useContext, useState, useEffect, useCallback } from "react";
import { useRouter } from "next/navigation";
import { api, ProfileUpdate, RegisterInput, UserProfile, UserRole } from "@/lib/api";

interface AuthContextType {
  user: UserProfile | null;
  // False until the stored session has been checked with the API
  ready: boolean;
  login: (email: string, password: string) => Promise<UserProfile>;
  register: (input: RegisterInput) => Promise<UserProfile>;
  logout: () => void;
  updateProfile: (updates: ProfileUpdate) => Promise<UserProfile>;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export const ROLE_LABELS: Record<UserRole, string> = {
  admin: "Administrator",
  institution: "Institution",
  student: "Student",
  verifier: "Verifier",
};

// The API lets only institution and admin profiles issue, revoke, edit or delete records
export function canManageRecords(user: UserProfile | null): boolean {
  return user?.role === "institution" || user?.role === "admin";
}

// Where each profile lands after signing in
export const ROLE_HOME: Record<UserRole, string> = {
  admin: "/admin",
  institution: "/institution",
  student: "/vault",
  verifier: "/verifier",
};

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    api.onSessionEnded(() => setUser(null));
    api
      .currentUser()
      // A sign-in that finished first wins over the restored session
      .then((profile) => setUser((current) => current ?? profile))
      .finally(() => setReady(true));
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const profile = await api.login(email, password);
    setUser(profile);
    return profile;
  }, []);

  const register = useCallback(async (input: RegisterInput) => {
    const profile = await api.register(input);
    setUser(profile);
    return profile;
  }, []);

  const logout = useCallback(() => {
    api.logout();
    setUser(null);
  }, []);

  const updateProfile = useCallback(async (updates: ProfileUpdate) => {
    const profile = await api.updateProfile(updates);
    setUser(profile);
    return profile;
  }, []);

  return (
    <AuthContext.Provider value={{ user, ready, login, register, logout, updateProfile }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return context;
}

// The signed-in profile when it has one of the roles; otherwise null, and once the session
// check has finished the visitor is sent to the sign-in page.
export function useRequireRole(...roles: UserRole[]): UserProfile | null {
  const { user, ready } = useAuth();
  const router = useRouter();
  const allowed = user !== null && roles.includes(user.role);

  useEffect(() => {
    if (ready && !allowed) router.replace("/login");
  }, [ready, allowed, router]);

  return allowed ? user : null;
}
