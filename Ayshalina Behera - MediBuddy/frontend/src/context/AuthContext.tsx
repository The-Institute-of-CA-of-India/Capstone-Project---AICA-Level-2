'use client';

import React, { createContext, useContext, useState, useEffect } from 'react';
import { useRouter, usePathname } from 'next/navigation';
import { User, AuthResponse } from '@/lib/api';

interface AuthContextType {
  user: User | null;
  token: string | null;
  loading: boolean;
  login: (authData: AuthResponse) => void;
  logout: () => void;
}

const AuthContext = createContext<AuthContextType>({
  user: null,
  token: null,
  loading: true,
  login: () => {},
  logout: () => {},
});

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    try {
      const storedUser = localStorage.getItem('medibuddy_user');
      const storedToken = localStorage.getItem('medibuddy_token');
      if (storedUser && storedToken) {
        setUser(JSON.parse(storedUser));
        setToken(storedToken);
      }
    } catch {
      localStorage.removeItem('medibuddy_user');
      localStorage.removeItem('medibuddy_token');
    } finally {
      setLoading(false);
    }
  }, []);

  // Route protection: No routes accessible if user is not logged in (redirect to /)
  useEffect(() => {
    if (!loading && !user && pathname !== '/') {
      router.replace('/');
    }
  }, [user, loading, pathname, router]);

  const login = (authData: AuthResponse) => {
    localStorage.setItem('medibuddy_token', authData.access_token);
    localStorage.setItem('medibuddy_user', JSON.stringify(authData.user));
    setUser(authData.user);
    setToken(authData.access_token);
  };

  const logout = () => {
    localStorage.removeItem('medibuddy_token');
    localStorage.removeItem('medibuddy_user');
    setUser(null);
    setToken(null);
    router.replace('/');
  };

  return (
    <AuthContext.Provider value={{ user, token, loading, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
