import { useQuery, useQueryClient } from '@tanstack/react-query';
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { ApiError } from '../api/client';
import { demoLogin, getMe, login as loginRequest } from '../api/endpoints';
import type { Role, User } from '../api/types';
import { tokenStore, UNAUTHORIZED_EVENT } from './tokenStore';

export type AuthStatus = 'loading' | 'authenticated' | 'anonymous' | 'error';

interface AuthContextValue {
  status: AuthStatus;
  user: User | null;
  error: unknown;
  login: (email: string, password: string) => Promise<User>;
  loginAs: (role: Role) => Promise<User>;
  logout: () => void;
  retry: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export const ME_QUERY_KEY = ['auth', 'me'] as const;

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [token, setToken] = useState<string | null>(() => tokenStore.get());

  const me = useQuery({
    queryKey: ME_QUERY_KEY,
    queryFn: ({ signal }) => getMe(signal),
    enabled: token !== null,
    staleTime: 5 * 60_000,
    retry: false,
  });

  useEffect(() => {
    const onUnauthorized = () => {
      setToken(null);
      queryClient.clear();
    };
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
  }, [queryClient]);

  const login = useCallback(
    async (email: string, password: string) => {
      const res = await loginRequest(email, password);
      tokenStore.set(res.access_token);
      queryClient.setQueryData(ME_QUERY_KEY, res.user);
      setToken(res.access_token);
      return res.user;
    },
    [queryClient],
  );

  const loginAs = useCallback(
    async (role: Role) => {
      const res = await demoLogin(role);
      tokenStore.set(res.access_token);
      queryClient.setQueryData(ME_QUERY_KEY, res.user);
      setToken(res.access_token);
      return res.user;
    },
    [queryClient],
  );

  const logout = useCallback(() => {
    tokenStore.clear();
    setToken(null);
    queryClient.clear();
  }, [queryClient]);

  const refetchMe = me.refetch;
  const retry = useCallback(() => {
    void refetchMe();
  }, [refetchMe]);

  let status: AuthStatus;
  if (token === null) status = 'anonymous';
  else if (me.data) status = 'authenticated';
  else if (me.isError) status = me.error instanceof ApiError && me.error.status === 401 ? 'anonymous' : 'error';
  else status = 'loading';

  const user = status === 'authenticated' ? (me.data ?? null) : null;
  const error = me.error;

  const value = useMemo<AuthContextValue>(
    () => ({ status, user, error, login, loginAs, logout, retry }),
    [status, user, error, login, loginAs, logout, retry],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth debe usarse dentro de AuthProvider');
  return ctx;
}
