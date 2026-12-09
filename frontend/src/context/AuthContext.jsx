import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import {
  api,
  clearStoredAuth,
  getStoredAdmin,
  getStoredToken,
  setStoredAuth,
} from '../api/client';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => getStoredAdmin());
  const [token, setToken] = useState(() => getStoredToken());
  const [loading, setLoading] = useState(Boolean(getStoredToken()));
  const [setupRequired, setSetupRequired] = useState(false);
  const [setupLoading, setSetupLoading] = useState(true);

  const refreshSetupStatus = useCallback(async () => {
    try {
      const res = await api.getSetupStatus();
      setSetupRequired(Boolean(res?.setup_required));
      return Boolean(res?.setup_required);
    } catch {
      setSetupRequired(false);
      return false;
    } finally {
      setSetupLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshSetupStatus();
  }, [refreshSetupStatus]);

  const logout = useCallback(async () => {
    try {
      if (getStoredToken()) {
        await api.logout();
      }
    } catch {
      // Ignore network errors during logout cleanup
    } finally {
      clearStoredAuth();
      setToken(null);
      setUser(null);
    }
  }, []);

  useEffect(() => {
    const handleUnauthorized = () => {
      setToken(null);
      setUser(null);
    };
    window.addEventListener('auth:unauthorized', handleUnauthorized);
    return () => window.removeEventListener('auth:unauthorized', handleUnauthorized);
  }, []);

  useEffect(() => {
    let active = true;
    async function verifySession() {
      if (!token) {
        setLoading(false);
        return;
      }
      try {
        const profile = await api.getProfile();
        if (active) {
          setUser(profile);
          setStoredAuth(token, profile);
        }
      } catch {
        if (active) {
          clearStoredAuth();
          setToken(null);
          setUser(null);
        }
      } finally {
        if (active) setLoading(false);
      }
    }
    verifySession();
    return () => {
      active = false;
    };
  }, [token]);

  const login = async (username, password, rememberMe = false) => {
    const res = await api.login(username, password, rememberMe);
    const profile = { ...res.admin, role: res.role || res.admin?.role || 'admin' };
    setStoredAuth(res.access_token, profile);
    setToken(res.access_token);
    setUser(profile);
    return profile;
  };

  const teacherLogin = async (identifier, password, rememberMe = false) => {
    const res = await api.teacherLogin(identifier, password, rememberMe);
    const profile = {
      ...res.teacher,
      role: 'teacher',
      must_change_password: Boolean(res.must_change_password),
    };
    setStoredAuth(res.access_token, profile);
    setToken(res.access_token);
    setUser(profile);
    return profile;
  };

  const updateAuthUser = (updatedProfile) => {
    setUser(updatedProfile);
    if (token) setStoredAuth(token, updatedProfile);
  };

  const refreshProfile = async () => {
    const profile = await api.getProfile();
    setUser(profile);
    if (token) setStoredAuth(token, profile);
    return profile;
  };

  const role = user?.role || null;

  return (
    <AuthContext.Provider
      value={{
        user,
        admin: role === 'admin' ? user : null,
        teacher: role === 'teacher' ? user : null,
        role,
        isAdmin: role === 'admin',
        isTeacher: role === 'teacher',
        mustChangePassword: Boolean(role === 'teacher' && user?.must_change_password),
        token,
        isAuthenticated: Boolean(token && user),
        loading,
        setupRequired,
        setupLoading,
        refreshSetupStatus,
        login,
        teacherLogin,
        updateAuthUser,
        logout,
        refreshProfile,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
