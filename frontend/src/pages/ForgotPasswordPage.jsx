import React, { useState } from 'react';
import { Link, Navigate } from 'react-router-dom';
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Info,
  KeyRound,
  Loader2,
  Mail,
  ScanFace,
  ShieldCheck,
} from 'lucide-react';
import { api } from '../api/client';
import { useAuth } from '../context/AuthContext';

export default function ForgotPasswordPage() {
  const { isAuthenticated, isTeacher, setupRequired, setupLoading } = useAuth();
  const [email, setEmail] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [infoMessage, setInfoMessage] = useState('');
  const [smtpMissing, setSmtpMissing] = useState(false);

  if (isAuthenticated) {
    return <Navigate to={isTeacher ? '/teacher/dashboard' : '/dashboard'} replace />;
  }

  if (!setupLoading && setupRequired) {
    return <Navigate to="/setup" replace />;
  }

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (submitting) return;
    setError('');
    setInfoMessage('');
    setSmtpMissing(false);

    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
      setError('Please enter a valid registered email address.');
      return;
    }

    setSubmitting(true);
    try {
      const res = await api.forgotPassword(email.trim());
      if (res && res.smtp_configured === false) {
        setSmtpMissing(true);
      }
      setInfoMessage(
        res?.message ||
          'If an administrator account is registered with that email, a password reset link has been sent.'
      );
    } catch (err) {
      setError(err.message || 'Unable to process password reset request.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen flex bg-slate-50">
      {/* Left Brand Panel */}
      <div className="hidden lg:flex lg:w-[52%] relative overflow-hidden flex-col justify-between p-12 bg-gradient-to-br from-navy-950 via-navy-900 to-brand-900 text-white">
        <div className="absolute inset-0 bg-navy-grid opacity-60 pointer-events-none" />
        <div className="absolute -top-28 -left-24 w-96 h-96 rounded-full bg-blue-500/20 blur-3xl pointer-events-none" />
        <div className="absolute -bottom-32 -right-24 w-[28rem] h-[28rem] rounded-full bg-blue-600/20 blur-3xl pointer-events-none" />

        <div className="relative z-10 flex items-center gap-3.5">
          <div className="w-12 h-12 rounded-2xl bg-gradient-to-br from-blue-500 to-blue-700 flex items-center justify-center shadow-lg shadow-blue-600/30 ring-1 ring-white/20">
            <ScanFace className="w-6 h-6 text-white" />
          </div>
          <div>
            <span className="font-display text-lg font-bold tracking-tight text-white">
              SmartAttend AI
            </span>
            <p className="text-xs text-blue-200/80 font-medium">
              AI-Based Face Recognition Attendance Management System
            </p>
          </div>
        </div>

        <div className="relative z-10 max-w-xl space-y-6 my-auto py-8">
          <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full bg-white/10 border border-white/15 backdrop-blur-sm text-xs font-medium text-blue-100">
            <KeyRound className="w-3.5 h-3.5 text-blue-300" />
            Account Recovery
          </div>

          <h1 className="font-display text-4xl font-bold leading-tight tracking-tight text-white">
            Secure Administrator Password Recovery
          </h1>
          <p className="text-slate-300 text-sm leading-relaxed">
            Request a single-use, time-limited password reset link to your registered administrator
            email address, or use the owner-assisted local CLI recovery procedure on self-hosted
            deployments.
          </p>
        </div>

        <div className="relative z-10 flex items-center justify-between text-xs text-slate-400 border-t border-white/10 pt-5">
          <span>SHA-256 Hashed Reset Tokens • 15-Minute Expiry</span>
          <span className="text-blue-300/90 font-medium">Single-Use Verification</span>
        </div>
      </div>

      {/* Right Card */}
      <div className="flex-1 flex items-center justify-center p-6 sm:p-10 bg-slate-50">
        <div className="w-full max-w-md animate-fade-in-up">
          <div className="bg-white rounded-3xl shadow-elevated border border-slate-200/80 p-8 sm:p-9">
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-semibold bg-blue-50 text-blue-700 border border-blue-200/80">
              <ShieldCheck className="w-3.5 h-3.5" />
              Password Recovery
            </span>

            <h2 className="mt-4 font-display text-2xl font-bold text-slate-900 tracking-tight">
              Forgot Password
            </h2>
            <p className="mt-1.5 text-sm text-slate-500">
              Enter your registered Administrator email address to receive a password reset link.
            </p>

            {error && (
              <div className="mt-5 flex items-start gap-2.5 p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-sm">
                <AlertCircle className="w-4 h-4 mt-0.5 shrink-0" />
                <span>{error}</span>
              </div>
            )}

            {infoMessage && (
              <div
                className={`mt-5 flex items-start gap-2.5 p-3.5 rounded-xl border text-sm ${
                  smtpMissing
                    ? 'bg-amber-50 border-amber-200 text-amber-900'
                    : 'bg-emerald-50 border-emerald-200 text-emerald-800'
                }`}
              >
                {smtpMissing ? (
                  <Info className="w-4 h-4 mt-0.5 shrink-0 text-amber-600" />
                ) : (
                  <CheckCircle2 className="w-4 h-4 mt-0.5 shrink-0 text-emerald-600" />
                )}
                <div className="space-y-1.5">
                  <p>{infoMessage}</p>
                  {smtpMissing && (
                    <p className="text-xs text-amber-800">
                      Server command:{' '}
                      <code className="bg-amber-100 px-1.5 py-0.5 rounded font-mono">
                        python -m app.cli_reset_admin_password --identifier &lt;username&gt;
                      </code>
                    </p>
                  )}
                </div>
              </div>
            )}

            <form onSubmit={handleSubmit} className="mt-6 space-y-5">
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1.5">
                  Registered Admin Email
                </label>
                <div className="relative group">
                  <Mail className="w-4 h-4 text-slate-400 group-focus-within:text-blue-600 transition-colors absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="admin@college.edu"
                    autoComplete="email"
                    className="w-full pl-10 pr-4 py-2.5 rounded-xl border border-slate-200 bg-slate-50/50 focus:bg-white text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-blue-500/25 focus:border-blue-600 transition-all"
                  />
                </div>
              </div>

              <button
                type="submit"
                disabled={submitting}
                className="w-full py-2.5 px-4 rounded-xl bg-gradient-to-r from-blue-600 to-blue-700 hover:from-blue-700 hover:to-blue-800 active:scale-[0.99] disabled:opacity-60 text-white font-semibold text-sm shadow-lg shadow-blue-600/25 transition-all flex items-center justify-center gap-2"
              >
                {submitting ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    Sending Reset Link...
                  </>
                ) : (
                  <>
                    Send Reset Link
                    <ArrowRight className="w-4 h-4" />
                  </>
                )}
              </button>
            </form>

            <div className="mt-6 pt-5 border-t border-slate-100 flex items-center justify-between text-xs">
              <Link
                to="/login"
                className="inline-flex items-center gap-1.5 font-semibold text-blue-600 hover:text-blue-700 transition-colors"
              >
                <ArrowLeft className="w-3.5 h-3.5" />
                Back to Admin Login
              </Link>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
