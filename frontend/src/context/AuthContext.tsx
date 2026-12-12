import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
} from "react";
import { authApi } from "../api/auth";
import { tokenStorage } from "../api/client";
import { UserResponse } from "../types/api";

interface AuthContextValue {
  user: UserResponse | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  login: (usernameOrEmail: string, password: string) => Promise<void>;
  register: (payload: {
    email: string;
    username: string;
    password: string;
    full_name: string;
  }) => Promise<void>;
  logout: () => void;
  refreshProfile: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({
  children,
}) => {
  const [user, setUser] = useState<UserResponse | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);

  const refreshProfile = useCallback(async () => {
    const token = tokenStorage.getAccessToken();
    if (!token) {
      setUser(null);
      setIsLoading(false);
      return;
    }
    try {
      const me = await authApi.getMe();
      setUser(me);
    } catch {
      tokenStorage.clear();
      setUser(null);
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshProfile();
    const handleAuthExpired = () => {
      tokenStorage.clear();
      setUser(null);
    };
    window.addEventListener("ld-auth-expired", handleAuthExpired);
    return () => {
      window.removeEventListener("ld-auth-expired", handleAuthExpired);
    };
  }, [refreshProfile]);

  const login = useCallback(
    async (usernameOrEmail: string, password: string) => {
      const res = await authApi.login({
        username_or_email: usernameOrEmail,
        password,
      });
      tokenStorage.setTokens(res.access_token, res.refresh_token);
      if (res.user) {
        setUser(res.user);
      } else {
        const me = await authApi.getMe();
        setUser(me);
      }
    },
    []
  );

  const register = useCallback(
    async (payload: {
      email: string;
      username: string;
      password: string;
      full_name: string;
    }) => {
      const res = await authApi.register(payload);
      tokenStorage.setTokens(res.access_token, res.refresh_token);
      if (res.user) {
        setUser(res.user);
      } else {
        const me = await authApi.getMe();
        setUser(me);
      }
    },
    []
  );

  const logout = useCallback(() => {
    tokenStorage.clear();
    setUser(null);
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        isLoading,
        isAuthenticated: Boolean(user),
        login,
        register,
        logout,
        refreshProfile,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside an AuthProvider");
  }
  return ctx;
}
