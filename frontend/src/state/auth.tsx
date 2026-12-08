/**
 * JWT-backed session authentication (in memory only: never written to localStorage,
 * sessionStorage, or cookies). Exchanges username + password at POST /api/v1/auth/login
 * for a signed HS256 Bearer JWT and attaches it to API requests via api/client.ts.
 */
import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { ApiError, postJson, setAccessToken } from "@/api/client";

interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  username: string;
}

interface AuthState {
  user: string | null;
  token: string | null;
  requireAuth: boolean;
  login: (
    username: string,
    password: string,
  ) => Promise<{ ok: true } | { ok: false; error: string }>;
  logout: () => void;
}

const DEFAULT_AUTH: AuthState = {
  user: null,
  token: null,
  requireAuth: false,
  login: async () => ({ ok: false, error: "Sign in is unavailable." }),
  logout: () => {},
};

const AuthContext = createContext<AuthState>(DEFAULT_AUTH);

export function AuthProvider({
  children,
  initialUser = null,
  initialToken = null,
}: {
  children: ReactNode;
  initialUser?: string | null;
  initialToken?: string | null;
}) {
  const [user, setUser] = useState<string | null>(initialUser);
  const [token, setToken] = useState<string | null>(initialToken);

  useEffect(() => {
    setAccessToken(token);
    return () => setAccessToken(null);
  }, [token]);

  const value = useMemo<AuthState>(
    () => ({
      user,
      token,
      requireAuth: true,
      async login(username: string, password: string) {
        const trimmed = username.trim();
        if (!trimmed || !password) {
          return { ok: false, error: "Enter both username and password." };
        }
        try {
          const res = await postJson<TokenResponse>("/auth/login", {
            username: trimmed,
            password,
          });
          setAccessToken(res.access_token);
          setToken(res.access_token);
          setUser(res.username);
          return { ok: true };
        } catch (err) {
          if (err instanceof ApiError) {
            return { ok: false, error: err.message };
          }
          return { ok: false, error: "Could not reach the authentication server." };
        }
      },
      logout() {
        setAccessToken(null);
        setToken(null);
        setUser(null);
      },
    }),
    [user, token],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  return useContext(AuthContext);
}
