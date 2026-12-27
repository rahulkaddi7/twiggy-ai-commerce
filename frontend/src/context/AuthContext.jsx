import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { authApi } from "../services/api";

const TOKEN_STORAGE_KEY = "twiggy_access_token";
const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [token, setToken] = useState(() => localStorage.getItem(TOKEN_STORAGE_KEY) || "");
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(Boolean(localStorage.getItem(TOKEN_STORAGE_KEY)));

  const persistAuth = useCallback((nextToken, nextUser) => {
    if (nextToken) {
      localStorage.setItem(TOKEN_STORAGE_KEY, nextToken);
    } else {
      localStorage.removeItem(TOKEN_STORAGE_KEY);
    }
    setToken(nextToken || "");
    setUser(nextUser || null);
  }, []);

  const logout = useCallback(() => {
    persistAuth("", null);
  }, [persistAuth]);

  const refreshUser = useCallback(async () => {
    if (!token) {
      setUser(null);
      setLoading(false);
      return null;
    }
    try {
      const me = await authApi.getMe(token);
      setUser(me);
      return me;
    } catch {
      logout();
      return null;
    } finally {
      setLoading(false);
    }
  }, [token, logout]);

  useEffect(() => {
    refreshUser();
  }, [refreshUser]);

  const login = useCallback(
    async (email, password) => {
      const res = await authApi.login({ email, password });
      persistAuth(res.access_token, res.user);
      return res.user;
    },
    [persistAuth]
  );

  const signup = useCallback(
    async (payload) => {
      const res = await authApi.signup(payload);
      persistAuth(res.access_token, res.user);
      return res.user;
    },
    [persistAuth]
  );

  const updateProfile = useCallback(
    async (payload) => {
      const updated = await authApi.updateProfile(token, payload);
      setUser(updated);
      return updated;
    },
    [token]
  );

  return (
    <AuthContext.Provider
      value={{
        token,
        user,
        loading,
        isAuthenticated: Boolean(token && user),
        login,
        signup,
        logout,
        refreshUser,
        updateProfile,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
