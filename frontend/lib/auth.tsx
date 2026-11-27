"use client";

import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import { api, getToken, TOKEN_KEY, USER_KEY } from "@/lib/api";
import type { User } from "@/lib/types";

interface AuthContextValue {
  user: User | null;
  token: string | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<User>;
  register: (email: string, password: string, fullName?: string) => Promise<void>;
  logout: () => void;
  refreshUser: () => Promise<User | null>;
  finishWithToken: (token: string) => Promise<User>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

function readStoredUser(): User | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem(USER_KEY);
    return raw ? (JSON.parse(raw) as User) : null;
  } catch {
    return null;
  }
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const clearStorage = useCallback(() => {
    try {
      window.localStorage.removeItem(TOKEN_KEY);
      window.localStorage.removeItem(USER_KEY);
    } catch {
      // localStorage may be unavailable (private mode); ignore.
    }
    setUser(null);
    setToken(null);
  }, []);

  useEffect(() => {
    let active = true;
    const storedToken = getToken();
    if (!storedToken) {
      setLoading(false);
      return;
    }
    setToken(storedToken);
    setUser(readStoredUser());

    api.auth
      .me()
      .then((me) => {
        if (!active) return;
        setUser(me);
        try {
          window.localStorage.setItem(USER_KEY, JSON.stringify(me));
        } catch {
          // ignore
        }
      })
      .catch(() => {
        if (!active) return;
        clearStorage();
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [clearStorage]);

  const login = useCallback(
    async (email: string, password: string) => {
      const data = await api.auth.login(email, password);
      try {
        window.localStorage.setItem(TOKEN_KEY, data.access_token);
        window.localStorage.setItem(USER_KEY, JSON.stringify(data.user));
      } catch {
        // ignore storage failures; in-memory state still works for this session
      }
      setToken(data.access_token);
      setUser(data.user);
      setLoading(false);
      return data.user;
    },
    [],
  );

  const register = useCallback(
    async (email: string, password: string, fullName?: string) => {
      await api.auth.register(email, password, fullName);
      // Registration does not return a token: the user must log in.
    },
    [],
  );

  const logout = useCallback(() => {
    clearStorage();
  }, [clearStorage]);

  const finishWithToken = useCallback(
    async (newToken: string) => {
      try {
        window.localStorage.setItem(TOKEN_KEY, newToken);
      } catch {
        // ignore storage failures; in-memory state still works for this session
      }
      setToken(newToken);
      try {
        const me = await api.auth.me();
        setUser(me);
        try {
          window.localStorage.setItem(USER_KEY, JSON.stringify(me));
        } catch {
          // ignore
        }
        setLoading(false);
        return me;
      } catch {
        clearStorage();
        throw new Error("Sessione SSO non valida. Riprova ad accedere.");
      }
    },
    [clearStorage],
  );

  const refreshUser = useCallback(async () => {
    if (!getToken()) {
      clearStorage();
      return null;
    }
    try {
      const me = await api.auth.me();
      setUser(me);
      try {
        window.localStorage.setItem(USER_KEY, JSON.stringify(me));
      } catch {
        // ignore
      }
      return me;
    } catch {
      clearStorage();
      return null;
    }
  }, [clearStorage]);

  const value = useMemo<AuthContextValue>(
    () => ({ user, token, loading, login, register, logout, refreshUser, finishWithToken }),
    [user, token, loading, login, register, logout, refreshUser, finishWithToken],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth deve essere usato all'interno di AuthProvider");
  }
  return context;
}
