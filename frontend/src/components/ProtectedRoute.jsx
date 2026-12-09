import React from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';

export default function ProtectedRoute({ children, allowedRoles = ['admin', 'teacher'], allowPasswordChange = false }) {
  const { isAuthenticated, loading, role, mustChangePassword } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-950 text-white">
        <div className="flex flex-col items-center gap-3">
          <div className="w-10 h-10 border-4 border-blue-500 border-t-transparent rounded-full animate-spin" />
          <p className="text-sm text-slate-300">Verifying session...</p>
        </div>
      </div>
    );
  }

  if (!isAuthenticated) {
    const loginPath = location.pathname.startsWith('/teacher') ? '/teacher/login' : '/login';
    return <Navigate to={loginPath} state={{ from: location }} replace />;
  }

  if (role === 'teacher' && mustChangePassword && !allowPasswordChange) {
    return <Navigate to="/teacher/change-password" replace />;
  }

  if (allowedRoles && !allowedRoles.includes(role)) {
    const fallback = role === 'teacher' ? '/teacher/dashboard' : '/dashboard';
    return <Navigate to={fallback} replace />;
  }

  return children;
}
