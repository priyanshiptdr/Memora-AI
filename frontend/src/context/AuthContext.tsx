import React, { createContext, useCallback, useContext, useEffect, useState } from "react";

import { registerSessionExpiredHandler } from "@/services/api";
import { authService } from "@/services/authService";
import { tokenStorage } from "@/services/tokenStorage";
import type { LoginPayload, SignupPayload, User } from "@/types/auth";

interface AuthContextValue {
  user: User | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  login: (payload: LoginPayload) => Promise<void>;
  signup: (payload: SignupPayload) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);

  const clearSession = useCallback(() => {
    tokenStorage.clearTokens();
    setUser(null);
  }, []);

  useEffect(() => {
    return registerSessionExpiredHandler(clearSession);
  }, [clearSession]);

  useEffect(() => {
    let active = true;

    async function bootstrapAuth() {
      const accessToken = tokenStorage.getAccessToken();
      const refreshToken = tokenStorage.getRefreshToken();

      if (!accessToken && !refreshToken) {
        if (active) setIsLoading(false);
        return;
      }

      try {
        if (accessToken) {
          const me = await authService.getMe();
          if (active) setUser(me);
        } else if (refreshToken) {
          const refreshed = await authService.refresh(refreshToken);
          tokenStorage.setTokens(refreshed.access_token, refreshed.refresh_token);
          if (active) setUser(refreshed.user);
        }
      } catch {
        if (active) clearSession();
      } finally {
        if (active) setIsLoading(false);
      }
    }

    bootstrapAuth();
    return () => {
      active = false;
    };
  }, [clearSession]);

  const login = useCallback(async (payload: LoginPayload) => {
    const res = await authService.login(payload);
    tokenStorage.setTokens(res.access_token, res.refresh_token, payload.remember_me);
    setUser(res.user);
  }, []);

  const signup = useCallback(async (payload: SignupPayload) => {
    const res = await authService.signup(payload);
    tokenStorage.setTokens(res.access_token, res.refresh_token, false);
    setUser(res.user);
  }, []);

  const logout = useCallback(async () => {
    const refreshToken = tokenStorage.getRefreshToken();
    try {
      await authService.logout(refreshToken);
    } catch {
      // Clear local session even if backend revocation request fails
    } finally {
      clearSession();
    }
  }, [clearSession]);

  return (
    <AuthContext.Provider
      value={{
        user,
        isAuthenticated: user !== null,
        isLoading,
        login,
        signup,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return ctx;
}
