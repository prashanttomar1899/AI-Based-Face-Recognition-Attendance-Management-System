import React, { useState } from 'react';
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom';
import {
  Activity,
  AlertCircle,
  ArrowRight,
  BarChart3,
  Eye,
  EyeOff,
  GraduationCap,
  Loader2,
  Lock,
  ScanFace,
  ShieldCheck,
  Sparkles,
  User,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';

const ADMIN_FEATURES = [
  {
    icon: ScanFace,
    title: 'AI Face Recognition',
    desc: '512-D deep facial embeddings with high-accuracy verification.',
  },
  {
    icon: Activity,
    title: 'Real-Time Attendance',
    desc: 'Instant multi-face detection and automated classroom logging.',
  },
  {
    icon: ShieldCheck,
    title: 'Secure Data Management',
    desc: 'Encrypted JWT sessions, role isolation, and consent tracking.',
  },
  {
    icon: BarChart3,
    title: 'Smart Analytics',
    desc: 'Interactive trends, department metrics, and exportable reports.',
  },
];

export default function LoginPage() {
  const { login, isAuthenticated, isTeacher, setupRequired, setupLoading } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = location.state?.from?.pathname || '/dashboard';

  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [rememberMe, setRememberMe] = useState(true);
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  if (isAuthenticated) {
    return <Navigate to={isTeacher ? '/teacher/dashboard' : from} replace />;
  }

  if (!setupLoading && setupRequired) {
    return <Navigate to="/setup" replace />;
  }

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');

    if (!username.trim() || !password) {
      setError('Please enter both username (or email) and password.');
      return;
    }

    setSubmitting(true);
    try {
      await login(username.trim(), password, rememberMe);
      navigate(from, { replace: true });
    } catch (err) {
      setError(err.message || 'Authentication failed.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen flex bg-slate-50">
      {/* Left Brand Panel */}
      <div className="hidden lg:flex lg:w-[52%] relative overflow-hidden flex-col justify-between p-12 bg-gradient-to-br from-navy-950 via-navy-900 to-brand-900 text-white">
        {/* Decorative ambient glow & subtle dot grid */}
        <div className="absolute inset-0 bg-navy-grid opacity-60 pointer-events-none" />
        <div className="absolute -top-28 -left-24 w-96 h-96 rounded-full bg-blue-500/20 blur-3xl pointer-events-none" />
        <div className="absolute -bottom-32 -right-24 w-[28rem] h-[28rem] rounded-full bg-blue-600/20 blur-3xl pointer-events-none" />

        {/* Project Logo & Name */}
        <div className="relative z-10 flex items-center gap-3.5">
          <div className="w-12 h-12 rounded-2xl bg-gradient-to-br from-blue-500 to-blue-700 flex items-center justify-center shadow-lg shadow-blue-600/30 ring-1 ring-white/20">
            <ScanFace className="w-6 h-6 text-white" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="font-display text-lg font-bold tracking-tight text-white">
                SmartAttend AI
              </span>
              <span className="px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider rounded-full bg-blue-500/20 text-blue-200 border border-blue-400/30">
                Admin
              </span>
            </div>
            <p className="text-xs text-blue-200/80 font-medium">
              AI-Based Face Recognition Attendance Management System
            </p>
          </div>
        </div>

        {/* Hero Heading + Feature Cards */}
        <div className="relative z-10 max-w-xl space-y-7 my-auto py-8">
          <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full bg-white/10 border border-white/15 backdrop-blur-sm text-xs font-medium text-blue-100">
            <Sparkles className="w-3.5 h-3.5 text-blue-300" />
            Next-Gen Biometric Campus Automation
          </div>

          <div className="space-y-3">
            <h1 className="font-display text-4xl xl:text-[2.65rem] font-bold leading-[1.15] tracking-tight text-white">
              Smart Attendance Powered by Artificial Intelligence
            </h1>
            <p className="text-slate-300 text-sm xl:text-[15px] leading-relaxed">
              Automate classroom attendance with real-time facial recognition, anti-spoofing
              verification, and centralized analytics for administrators and faculty.
            </p>
          </div>

          <div className="grid grid-cols-2 gap-3.5 pt-1">
            {ADMIN_FEATURES.map(({ icon: Icon, title, desc }) => (
              <div
                key={title}
                className="group p-4 rounded-2xl bg-white/[0.06] hover:bg-white/[0.11] border border-white/10 hover:border-blue-400/30 backdrop-blur-sm transition-all duration-200 hover:-translate-y-0.5"
              >
                <div className="w-9 h-9 rounded-xl bg-blue-500/20 border border-blue-400/25 flex items-center justify-center text-blue-300 group-hover:scale-105 transition-transform">
                  <Icon className="w-4 h-4" />
                </div>
                <h3 className="mt-3 text-sm font-semibold text-white">{title}</h3>
                <p className="mt-1 text-xs text-slate-300/85 leading-relaxed">{desc}</p>
              </div>
            ))}
          </div>
        </div>

        {/* Footer */}
        <div className="relative z-10 flex items-center justify-between text-xs text-slate-400 border-t border-white/10 pt-5">
          <span>Enterprise Biometric Security • JWT Protected</span>
          <span className="text-blue-300/90 font-medium">FaceNet InceptionResnetV1</span>
        </div>
      </div>

      {/* Right Login Card */}
      <div className="flex-1 flex items-center justify-center p-6 sm:p-10 bg-slate-50">
        <div className="w-full max-w-md animate-fade-in-up">
          {/* Mobile Brand Header */}
          <div className="lg:hidden flex items-center gap-3 mb-6">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-blue-600 to-blue-800 flex items-center justify-center shadow-md shadow-blue-600/20">
              <ScanFace className="w-5 h-5 text-white" />
            </div>
            <div>
              <span className="font-display text-base font-bold text-slate-900 block leading-tight">
                SmartAttend AI
              </span>
              <span className="text-[11px] text-slate-500">
                AI-Based Face Recognition Attendance System
              </span>
            </div>
          </div>

          <div className="bg-white rounded-3xl shadow-elevated border border-slate-200/80 p-8 sm:p-9">
            <div className="flex items-center justify-between">
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-semibold bg-blue-50 text-blue-700 border border-blue-200/80">
                <ShieldCheck className="w-3.5 h-3.5" />
                Administrator Portal
              </span>
            </div>

            <h2 className="mt-4 font-display text-2xl font-bold text-slate-900 tracking-tight">
              Admin Login
            </h2>
            <p className="mt-1.5 text-sm text-slate-500">
              Sign in with your administrator credentials to manage students, faculty, and attendance.
            </p>

            {error && (
              <div className="mt-5 flex items-start gap-2.5 p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-sm">
                <AlertCircle className="w-4 h-4 mt-0.5 shrink-0" />
                <span>{error}</span>
              </div>
            )}

            <form onSubmit={handleSubmit} className="mt-6 space-y-5">
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1.5">
                  Email or Username
                </label>
                <div className="relative group">
                  <User className="w-4 h-4 text-slate-400 group-focus-within:text-blue-600 transition-colors absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    type="text"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    placeholder="admin or admin@university.edu"
                    autoComplete="username"
                    className="w-full pl-10 pr-4 py-2.5 rounded-xl border border-slate-200 bg-slate-50/50 focus:bg-white text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-blue-500/25 focus:border-blue-600 transition-all"
                  />
                </div>
              </div>

              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1.5">
                  Password
                </label>
                <div className="relative group">
                  <Lock className="w-4 h-4 text-slate-400 group-focus-within:text-blue-600 transition-colors absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    type={showPassword ? 'text' : 'password'}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="••••••••"
                    autoComplete="current-password"
                    className="w-full pl-10 pr-11 py-2.5 rounded-xl border border-slate-200 bg-slate-50/50 focus:bg-white text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-blue-500/25 focus:border-blue-600 transition-all"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((prev) => !prev)}
                    className="absolute right-3 top-1/2 -translate-y-1/2 p-1 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100 transition-colors"
                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                  >
                    {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
              </div>

              <div className="flex items-center justify-between text-xs">
                <label className="inline-flex items-center gap-2 text-slate-600 cursor-pointer select-none">
                  <input
                    type="checkbox"
                    checked={rememberMe}
                    onChange={(e) => setRememberMe(e.target.checked)}
                    className="w-4 h-4 rounded border-slate-300 text-blue-600 focus:ring-blue-500/30"
                  />
                  <span>Remember me</span>
                </label>

                <Link
                  to="/forgot-password"
                  className="font-semibold text-blue-600 hover:text-blue-700 transition-colors"
                >
                  Forgot Password?
                </Link>
              </div>

              <button
                type="submit"
                disabled={submitting}
                className="w-full py-2.5 px-4 rounded-xl bg-gradient-to-r from-blue-600 to-blue-700 hover:from-blue-700 hover:to-blue-800 active:scale-[0.99] disabled:opacity-60 text-white font-semibold text-sm shadow-lg shadow-blue-600/25 transition-all flex items-center justify-center gap-2"
              >
                {submitting ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    Signing in...
                  </>
                ) : (
                  <>
                    Sign In
                    <ArrowRight className="w-4 h-4" />
                  </>
                )}
              </button>
            </form>

            <div className="mt-6 pt-5 border-t border-slate-100 flex items-center justify-between text-xs">
              <span className="text-slate-500">Faculty / Subject Teacher?</span>
              <Link
                to="/teacher/login"
                className="inline-flex items-center gap-1.5 font-semibold text-blue-600 hover:text-blue-700 transition-colors"
              >
                <GraduationCap className="w-4 h-4" />
                Teacher Login
                <ArrowRight className="w-3.5 h-3.5" />
              </Link>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
