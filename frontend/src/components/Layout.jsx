import React, { useEffect, useRef, useState } from 'react';
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import {
  Activity,
  BarChart3,
  Bell,
  BookOpen,
  Camera,
  CheckCircle2,
  ClipboardList,
  GraduationCap,
  KeyRound,
  Layers,
  LayoutDashboard,
  LogOut,
  Menu,
  ScanFace,
  Settings,
  ShieldCheck,
  Sparkles,
  UserCircle2,
  Users,
  X,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';

const ADMIN_NAV_ITEMS = [
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/teachers', label: 'Teacher Management', icon: GraduationCap },
  { to: '/students', label: 'Student Management', icon: Users },
  { to: '/subjects', label: 'Subject Management', icon: BookOpen },
  { to: '/sections', label: 'Section Management', icon: Layers },
  { to: '/face-registration', label: 'Face Registration', icon: ScanFace },
  { to: '/live-attendance', label: 'Live Attendance', icon: Camera },
  { to: '/attendance-history', label: 'Attendance History', icon: ClipboardList },
  { to: '/recognition-logs', label: 'Recognition Logs', icon: Activity },
  { to: '/reports', label: 'Reports & Export', icon: BarChart3 },
  { to: '/settings', label: 'Admin Settings', icon: Settings },
];

const TEACHER_NAV_ITEMS = [
  { to: '/teacher/dashboard', label: 'Teacher Dashboard', icon: LayoutDashboard },
  { to: '/teacher/subjects', label: 'My Subjects', icon: BookOpen },
  { to: '/teacher/students', label: 'Student Management', icon: Users },
  { to: '/teacher/face-registration', label: 'Face Registration', icon: ScanFace },
  { to: '/teacher/live-attendance', label: 'Live Attendance', icon: Camera },
  { to: '/teacher/attendance-history', label: 'Attendance History', icon: ClipboardList },
  { to: '/teacher/reports', label: 'My Reports & Export', icon: BarChart3 },
  { to: '/teacher/profile', label: 'Profile', icon: UserCircle2 },
  { to: '/teacher/change-password', label: 'Change Password', icon: KeyRound },
];

export default function Layout() {
  const { user, isTeacher, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const notifRef = useRef(null);

  const navItems = isTeacher ? TEACHER_NAV_ITEMS : ADMIN_NAV_ITEMS;
  const currentNav = navItems.find((item) => location.pathname.startsWith(item.to));
  const pageTitle = currentNav?.label || (isTeacher ? 'Faculty Portal' : 'Admin Console');

  const assignedSubjects =
    user?.assigned_subjects && user.assigned_subjects.length > 0
      ? user.assigned_subjects
      : user?.assignment
      ? [user.assignment]
      : [];

  useEffect(() => {
    const handleClickOutside = (e) => {
      if (notifRef.current && !notifRef.current.contains(e.target)) {
        setNotifOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const handleLogout = async () => {
    const targetLogin = isTeacher ? '/teacher/login' : '/login';
    await logout();
    navigate(targetLogin);
  };

  return (
    <div className="min-h-screen flex bg-slate-50 text-slate-900">
      {/* Mobile overlay */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-30 bg-navy-950/60 backdrop-blur-xs lg:hidden transition-opacity"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Dark Navy Sidebar */}
      <aside
        className={`fixed lg:sticky lg:top-0 lg:h-screen inset-y-0 left-0 z-40 w-[264px] shrink-0 flex flex-col bg-gradient-to-b from-navy-950 via-navy-900 to-navy-950 text-slate-100 border-r border-slate-800/80 shadow-xl transition-transform duration-200 ease-out ${
          sidebarOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'
        }`}
      >
        {/* Brand Header */}
        <div className="flex items-center justify-between px-5 py-5 border-b border-white/10">
          <div className="flex items-center gap-3">
            <div
              className={`w-10 h-10 rounded-xl flex items-center justify-center shadow-lg ring-1 ring-white/20 ${
                isTeacher
                  ? 'bg-gradient-to-br from-indigo-500 to-blue-600 shadow-indigo-600/30'
                  : 'bg-gradient-to-br from-blue-500 to-blue-700 shadow-blue-600/30'
              }`}
            >
              <ShieldCheck className="w-5 h-5 text-white" />
            </div>
            <div>
              <h1 className="font-display text-base font-bold tracking-tight text-white leading-tight">
                SmartAttend AI
              </h1>
              <p className="text-[11px] text-blue-300/80 font-medium">
                {isTeacher ? 'Faculty Portal' : 'Biometric Attendance'}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setSidebarOpen(false)}
            className="lg:hidden p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-white/10 transition-colors"
            aria-label="Close sidebar"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Teacher Assigned Subjects Pill Box */}
        {isTeacher && (
          <div className="mx-3.5 mt-4 p-3 rounded-xl bg-white/[0.06] border border-white/10">
            <div className="flex items-center justify-between text-[11px] font-semibold uppercase tracking-wider text-indigo-300">
              <span className="inline-flex items-center gap-1.5">
                <BookOpen className="w-3.5 h-3.5" />
                Assigned Subjects
              </span>
              <span className="font-mono bg-indigo-500/20 px-1.5 py-0.5 rounded text-indigo-200">
                {assignedSubjects.length}
              </span>
            </div>
            {assignedSubjects.length > 0 ? (
              <div className="flex flex-wrap gap-1.5 mt-2">
                {assignedSubjects.map((sub) => (
                  <span
                    key={sub.subject_id}
                    className="px-2 py-0.5 rounded-md bg-indigo-500/20 border border-indigo-400/30 text-[11px] font-medium text-white truncate max-w-full"
                    title={
                      sub.subject_code ? `${sub.subject_name} (${sub.subject_code})` : sub.subject_name
                    }
                  >
                    {sub.subject_name}
                  </span>
                ))}
              </div>
            ) : (
              <p className="text-xs text-slate-300 mt-1">Unassigned</p>
            )}
          </div>
        )}

        {/* Navigation Links */}
        <nav className="flex-1 px-3.5 py-4 space-y-1 overflow-y-auto">
          <p className="px-3 pb-1.5 text-[10px] font-semibold uppercase tracking-widest text-slate-400/80">
            {isTeacher ? 'Classroom Menu' : 'Management'}
          </p>
          {navItems.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              onClick={() => setSidebarOpen(false)}
              className={({ isActive }) =>
                `group flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-[13.5px] font-medium transition-all duration-150 ${
                  isActive
                    ? isTeacher
                      ? 'bg-gradient-to-r from-indigo-600 to-blue-600 text-white shadow-md shadow-indigo-600/25'
                      : 'bg-gradient-to-r from-blue-600 to-blue-700 text-white shadow-md shadow-blue-600/25'
                    : 'text-slate-300/90 hover:bg-white/[0.07] hover:text-white'
                }`
              }
            >
              <Icon className="w-4 h-4 shrink-0 opacity-90 group-hover:scale-105 transition-transform" />
              <span className="truncate">{label}</span>
            </NavLink>
          ))}
        </nav>

        {/* User Footer */}
        <div className="p-3.5 border-t border-white/10 bg-black/20">
          <div className="flex items-center gap-3 mb-3 px-1.5">
            <div
              className={`w-9 h-9 rounded-full flex items-center justify-center font-semibold text-sm border ${
                isTeacher
                  ? 'bg-indigo-500/20 border-indigo-400/40 text-indigo-200'
                  : 'bg-blue-500/20 border-blue-400/40 text-blue-200'
              }`}
            >
              {(user?.full_name || 'U')[0].toUpperCase()}
            </div>
            <div className="min-w-0 flex-1">
              <p className="text-sm font-semibold text-white truncate">{user?.full_name}</p>
              <p className="text-[11px] text-slate-400 truncate">
                {isTeacher ? user?.teacher_id : user?.email}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={handleLogout}
            className="w-full flex items-center justify-center gap-2 px-3 py-2 rounded-xl text-xs font-semibold text-slate-200 bg-white/[0.07] hover:bg-rose-600 hover:text-white border border-white/10 hover:border-rose-500 transition-all duration-150"
          >
            <LogOut className="w-3.5 h-3.5" />
            Sign Out
          </button>
        </div>
      </aside>

      {/* Main Content Shell */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top Navigation Bar */}
        <header className="sticky top-0 z-20 bg-white/85 backdrop-blur-md border-b border-slate-200/80 px-4 lg:px-8 py-3 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setSidebarOpen(true)}
              className="lg:hidden p-2 rounded-xl text-slate-600 hover:bg-slate-100 transition-colors"
              aria-label="Open menu"
            >
              <Menu className="w-5 h-5" />
            </button>
            <div className="hidden sm:flex items-center gap-2 text-sm">
              <span className="text-slate-400 font-medium">
                {isTeacher ? 'Teacher Portal' : 'Admin Console'}
              </span>
              <span className="text-slate-300">/</span>
              <span className="font-semibold text-slate-800 truncate">{pageTitle}</span>
            </div>
            <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-emerald-700 bg-emerald-50 border border-emerald-200/80 px-2.5 py-1 rounded-full">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
              FaceNet AI Active
            </span>
          </div>

          <div className="flex items-center gap-3">
            {/* Notification Bell UI */}
            <div className="relative" ref={notifRef}>
              <button
                type="button"
                onClick={() => setNotifOpen((prev) => !prev)}
                className="relative p-2 rounded-xl text-slate-500 hover:text-slate-800 hover:bg-slate-100 transition-colors"
                aria-label="Notifications"
              >
                <Bell className="w-4 h-4" />
                <span className="absolute top-1.5 right-1.5 w-2 h-2 rounded-full bg-blue-600 ring-2 ring-white" />
              </button>

              {notifOpen && (
                <div className="absolute right-0 mt-2 w-80 bg-white rounded-2xl shadow-elevated border border-slate-200/90 overflow-hidden z-50 animate-scale-in">
                  <div className="px-4 py-3 border-b border-slate-100 flex items-center justify-between bg-slate-50/70">
                    <span className="text-xs font-semibold text-slate-800">System Status</span>
                    <span className="text-[11px] font-medium text-blue-600">Live</span>
                  </div>
                  <div className="p-3 space-y-2">
                    <div className="flex items-start gap-2.5 p-2.5 rounded-xl bg-emerald-50/60 border border-emerald-100">
                      <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                      <div>
                        <p className="text-xs font-semibold text-slate-800">
                          AI Recognition Engine Ready
                        </p>
                        <p className="text-[11px] text-slate-500 mt-0.5">
                          512-D FaceNet embeddings &amp; liveness checks operational.
                        </p>
                      </div>
                    </div>
                    <div className="flex items-start gap-2.5 p-2.5 rounded-xl bg-blue-50/60 border border-blue-100">
                      <Sparkles className="w-4 h-4 text-blue-600 shrink-0 mt-0.5" />
                      <div>
                        <p className="text-xs font-semibold text-slate-800">
                          {isTeacher ? 'Faculty Session Isolated' : 'Admin Session Active'}
                        </p>
                        <p className="text-[11px] text-slate-500 mt-0.5">
                          {isTeacher
                            ? `Signed in as ${user?.teacher_id} (${assignedSubjects.length} subject${
                                assignedSubjects.length === 1 ? '' : 's'
                              })`
                            : `Authenticated as @${user?.username}`}
                        </p>
                      </div>
                    </div>
                  </div>
                </div>
              )}
            </div>

            {/* User Pill */}
            <div className="hidden sm:flex items-center gap-2.5 pl-3 border-l border-slate-200">
              <div
                className={`w-8 h-8 rounded-full flex items-center justify-center text-xs font-bold ${
                  isTeacher
                    ? 'bg-indigo-50 text-indigo-700 border border-indigo-200'
                    : 'bg-blue-50 text-blue-700 border border-blue-200'
                }`}
              >
                {(user?.full_name || 'U')[0].toUpperCase()}
              </div>
              <div className="text-left leading-tight">
                <p className="text-xs font-semibold text-slate-800 truncate max-w-[140px]">
                  {user?.full_name}
                </p>
                <p className="text-[11px] text-slate-500">
                  {isTeacher ? user?.teacher_id : `@${user?.username}`}
                </p>
              </div>
            </div>
          </div>
        </header>

        {/* Main Page Content */}
        <main className="flex-1 p-4 sm:p-6 lg:p-8 max-w-7xl w-full mx-auto">
          <div key={location.pathname} className="page-transition">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}
