import {
  useCallback,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { AuthContext, type AuthStatus } from "../../hooks/useAuth";
import * as authApi from "../../services/authApi";
import type { LoginPayload, RegisterPayload, User } from "../../types/auth";

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [status, setStatus] = useState<AuthStatus>("loading");

  const refreshUser = useCallback(async (): Promise<User | null> => {
    try {
      const current = await authApi.fetchCurrentUser();
      setUser(current);
      setStatus("authenticated");
      return current;
    } catch {
      setUser(null);
      setStatus("unauthenticated");
      return null;
    }
  }, []);

  useEffect(() => {
    void refreshUser();
  }, [refreshUser]);

  const login = useCallback(async (payload: LoginPayload): Promise<User> => {
    const res = await authApi.loginUser(payload);
    setUser(res.user);
    setStatus("authenticated");
    return res.user;
  }, []);

  const register = useCallback(
    async (payload: RegisterPayload): Promise<string> => {
      const res = await authApi.registerUser(payload);
      return res.message;
    },
    [],
  );

  const logout = useCallback(async () => {
    try {
      await authApi.logoutUser();
    } finally {
      setUser(null);
      setStatus("unauthenticated");
    }
  }, []);

  const updateUser = useCallback((nextUser: User | null) => {
    setUser(nextUser);
    setStatus(nextUser ? "authenticated" : "unauthenticated");
  }, []);

  const value = useMemo(
    () => ({
      status,
      user,
      login,
      register,
      logout,
      refreshUser,
      setUser: updateUser,
    }),
    [status, user, login, register, logout, refreshUser, updateUser],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
