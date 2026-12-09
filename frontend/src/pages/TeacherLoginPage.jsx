import React, { useState } from 'react';
import { Link, Navigate, useNavigate } from 'react-router-dom';
import {
  AlertCircle,
  ArrowRight,
  BarChart3,
  BookOpen,
  Camera,
  Eye,
  EyeOff,
  GraduationCap,
  Info,
  Loader2,
  Lock,
  ScanFace,
  ShieldCheck,
  User,
  UserCheck,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';

const TEACHER_FEATURES = [
  {
    icon: BookOpen,
    title: 'Assigned Subjects',
    desc: 'Dedicated workspace scoped strictly to your assigned classes.',
  },
  {
    icon: UserCheck,
    title: 'Student Attendance',
    desc: 'Track enrolled students and daily attendance with confidence scores.',
  },
  {
    icon: BarChart3,
    title: 'Attendance Reports',
    desc: 'View subject trends and export clean CSV & PDF reports.',
  },
  {
    icon: Camera,
    title: 'Live Monitoring',
    desc: 'Run real-time AI camera sessions directly for your classroom.',
  },
];

export default function TeacherLoginPage() {
  const { teacherLogin, isAuthenticated, isTeacher, mustChangePassword } = useAuth();
  const navigate = useNavigate();

  const [identifier, setIdentifier] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [rememberMe, setRememberMe] = useState(true);
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  if (isAuthenticated) {
    if (isTeacher) {
      return (
        <Navigate
          to={mustChangePassword ? '/teacher/change-password' : '/teacher/dashboard'}
          replace
        />
      );
    }
    return <Navigate to="/dashboard" replace />;
  }

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');

    if (!identifier.trim() || !password) {
      setError('Please enter your Teacher ID (or email) and password.');
      return;
    }

    setSubmitting(true);
    try {
      const profile = await teacherLogin(identifier.trim(), password, rememberMe);
      if (profile.must_change_password) {
        navigate('/teacher/change-password', { replace: true });
      } else {
        navigate('/teacher/dashboard', { replace: true });
      }
    } catch (err) {
      setError(err.message || 'Teacher authentication failed.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen flex bg-slate-50">
      {/* Left Brand Panel (Navy-Indigo Accent for Faculty Portal) */}
      <div className="hidden lg:flex lg:w-[52%] relative overflow-hidden flex-col justify-between p-12 bg-gradient-to-br from-navy-950 via-[#101c42] to-indigo-950 text-white">
        <div className="absolute inset-0 bg-navy-grid opacity-60 pointer-events-none" />
        <div className="absolute -top-28 -left-24 w-96 h-96 rounded-full bg-indigo-500/20 blur-3xl pointer-events-none" />
        <div className="absolute -bottom-32 -right-24 w-[28rem] h-[28rem] rounded-full bg-sky-500/15 blur-3xl pointer-events-none" />

        {/* Project Logo & Name */}
        <div className="relative z-10 flex items-center gap-3.5">
          <div className="w-12 h-12 rounded-2xl bg-gradient-to-br from-indigo-500 to-blue-600 flex items-center justify-center shadow-lg shadow-indigo-600/30 ring-1 ring-white/20">
            <GraduationCap className="w-6 h-6 text-white" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="font-display text-lg font-bold tracking-tight text-white">
                SmartAttend AI
              </span>
              <span className="px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider rounded-full bg-indigo-500/25 text-indigo-200 border border-indigo-400/30">
                Faculty
              </span>
            </div>
            <p className="text-xs text-indigo-200/80 font-medium">
              AI-Based Face Recognition Attendance Management System
            </p>
          </div>
        </div>

        {/* Hero Heading + Feature Cards */}
        <div className="relative z-10 max-w-xl space-y-7 my-auto py-8">
          <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full bg-white/10 border border-white/15 backdrop-blur-sm text-xs font-medium text-indigo-100">
            <ScanFace className="w-3.5 h-3.5 text-indigo-300" />
            Faculty &amp; Subject Teacher Workspace
          </div>

          <div className="space-y-3">
            <h1 className="font-display text-4xl xl:text-[2.65rem] font-bold leading-[1.15] tracking-tight text-white">
              Teacher Attendance &amp; Classroom Portal
            </h1>
            <p className="text-slate-300 text-sm xl:text-[15px] leading-relaxed">
              Sign in with the Teacher ID or email issued by your Administrator to launch live
              biometric attendance, monitor student participation, and export subject reports.
            </p>
          </div>

          <div className="grid grid-cols-2 gap-3.5 pt-1">
            {TEACHER_FEATURES.map(({ icon: Icon, title, desc }) => (
              <div
                key={title}
                className="group p-4 rounded-2xl bg-white/[0.06] hover:bg-white/[0.11] border border-white/10 hover:border-indigo-400/35 backdrop-blur-sm transition-all duration-200 hover:-translate-y-0.5"
              >
                <div className="w-9 h-9 rounded-xl bg-indigo-500/20 border border-indigo-400/30 flex items-center justify-center text-indigo-300 group-hover:scale-105 transition-transform">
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
          <span>Role-Based Access Control • Strict Class Isolation</span>
          <span className="text-indigo-300/90 font-medium">Admin-Managed Accounts</span>
        </div>
      </div>

      {/* Right Login Card */}
      <div className="flex-1 flex items-center justify-center p-6 sm:p-10 bg-slate-50">
        <div className="w-full max-w-md animate-fade-in-up">
          {/* Mobile Brand Header */}
          <div className="lg:hidden flex items-center gap-3 mb-6">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-indigo-600 to-blue-700 flex items-center justify-center shadow-md shadow-indigo-600/20">
              <GraduationCap className="w-5 h-5 text-white" />
            </div>
            <div>
              <span className="font-display text-base font-bold text-slate-900 block leading-tight">
                SmartAttend AI • Teacher
              </span>
              <span className="text-[11px] text-slate-500">
                AI-Based Face Recognition Attendance System
              </span>
            </div>
          </div>

          <div className="bg-white rounded-3xl shadow-elevated border border-slate-200/80 p-8 sm:p-9">
            <div className="flex items-center justify-between">
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-semibold bg-indigo-50 text-indigo-700 border border-indigo-200/80">
                <GraduationCap className="w-3.5 h-3.5" />
                Faculty Portal
              </span>
            </div>

            <h2 className="mt-4 font-display text-2xl font-bold text-slate-900 tracking-tight">
              Teacher Sign In
            </h2>
            <p className="mt-1.5 text-sm text-slate-500">
              Access your assigned subjects, enrolled students, live attendance, and reports.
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
                  Teacher ID or Email
                </label>
                <div className="relative group">
                  <User className="w-4 h-4 text-slate-400 group-focus-within:text-indigo-600 transition-colors absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    type="text"
                    value={identifier}
                    onChange={(e) => setIdentifier(e.target.value)}
                    placeholder="TCH-0001 or teacher@university.edu"
                    autoComplete="username"
                    className="w-full pl-10 pr-4 py-2.5 rounded-xl border border-slate-200 bg-slate-50/50 focus:bg-white text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/25 focus:border-indigo-600 transition-all"
                  />
                </div>
              </div>

              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1.5">
                  Password
                </label>
                <div className="relative group">
                  <Lock className="w-4 h-4 text-slate-400 group-focus-within:text-indigo-600 transition-colors absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    type={showPassword ? 'text' : 'password'}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="••••••••"
                    autoComplete="current-password"
                    className="w-full pl-10 pr-11 py-2.5 rounded-xl border border-slate-200 bg-slate-50/50 focus:bg-white text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/25 focus:border-indigo-600 transition-all"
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
                    className="w-4 h-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500/30"
                  />
                  <span>Remember me</span>
                </label>
                <span className="text-slate-400">Admin-issued credentials</span>
              </div>

              <button
                type="submit"
                disabled={submitting}
                className="w-full py-2.5 px-4 rounded-xl bg-gradient-to-r from-indigo-600 to-blue-600 hover:from-indigo-700 hover:to-blue-700 active:scale-[0.99] disabled:opacity-60 text-white font-semibold text-sm shadow-lg shadow-indigo-600/25 transition-all flex items-center justify-center gap-2"
              >
                {submitting ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    Signing in...
                  </>
                ) : (
                  <>
                    Sign In to Teacher Portal
                    <ArrowRight className="w-4 h-4" />
                  </>
                )}
              </button>
            </form>

            <div className="mt-6 flex items-start gap-2.5 p-3.5 rounded-2xl bg-slate-50 border border-slate-200/80 text-xs text-slate-600">
              <Info className="w-4 h-4 text-indigo-600 shrink-0 mt-0.5" />
              <div>
                <p className="font-semibold text-slate-800">Admin-Controlled Registration</p>
                <p className="mt-0.5 leading-relaxed">
                  Teacher accounts are managed by the System Administrator. Contact your admin if
                  you need a password reset or subject assignment.
                </p>
              </div>
            </div>

            <div className="mt-6 pt-5 border-t border-slate-100 flex items-center justify-between text-xs">
              <span className="text-slate-500">System Administrator?</span>
              <Link
                to="/login"
                className="inline-flex items-center gap-1.5 font-semibold text-slate-700 hover:text-blue-600 transition-colors"
              >
                <ShieldCheck className="w-4 h-4" />
                Admin Login
                <ArrowRight className="w-3.5 h-3.5" />
              </Link>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
