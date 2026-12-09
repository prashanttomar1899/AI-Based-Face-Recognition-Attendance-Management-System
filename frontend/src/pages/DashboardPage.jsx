import React, { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  BookOpen,
  Camera,
  GraduationCap,
  Layers,
  Percent,
  RefreshCw,
  ScanFace,
  Search,
  UserCheck,
  UserX,
  Users,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../api/client';
import StatCard from '../components/StatCard';
import StatusBadge from '../components/StatusBadge';

export default function DashboardPage() {
  const [summary, setSummary] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [days, setDays] = useState(1);
  const [activitySearch, setActivitySearch] = useState('');

  const loadDashboard = async (range = days) => {
    setLoading(true);
    setError('');
    try {
      const data = await api.getDashboardSummary(range);
      setSummary(data);
    } catch (err) {
      setError(err.message || 'Failed to load dashboard metrics.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadDashboard(days);
  }, [days]);

  const filteredActivity = useMemo(() => {
    const records = summary?.recent_activity || [];
    const q = activitySearch.trim().toLowerCase();
    if (!q) return records;
    return records.filter(
      (rec) =>
        (rec.full_name || '').toLowerCase().includes(q) ||
        (rec.student_id || '').toLowerCase().includes(q) ||
        (rec.department || '').toLowerCase().includes(q) ||
        (rec.subject || '').toLowerCase().includes(q)
    );
  }, [summary, activitySearch]);

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-bold text-slate-900 tracking-tight">
            Admin Dashboard
          </h1>
          <p className="text-sm text-slate-500 mt-0.5">
            Real-time overview of enrolled students, faculty activity, and AI face recognition.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <select
            value={days}
            onChange={(e) => setDays(Number(e.target.value))}
            className="px-3.5 py-2 rounded-xl border border-slate-200 bg-white text-sm font-medium text-slate-700 shadow-sm focus:outline-none focus:ring-2 focus:ring-blue-500/25 focus:border-blue-600 transition-all"
          >
            <option value={1}>Today</option>
            <option value={7}>Last 7 Days</option>
            <option value={14}>Last 14 Days</option>
            <option value={30}>Last 30 Days</option>
          </select>
          <button
            type="button"
            onClick={() => loadDashboard(days)}
            disabled={loading}
            className="btn-secondary py-2 px-3.5"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
            Refresh
          </button>
          <Link to="/live-attendance" className="btn-primary py-2 px-4">
            <Camera className="w-4 h-4" />
            Live Attendance
          </Link>
        </div>
      </div>

      {error && (
        <div className="p-4 rounded-2xl bg-rose-50 border border-rose-200 text-rose-700 text-sm flex items-center gap-2.5">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {loading && !summary ? (
        <div className="space-y-6">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-4">
            {[...Array(6)].map((_, idx) => (
              <div
                key={idx}
                className="h-32 rounded-2xl bg-white border border-slate-200/80 animate-pulse"
              />
            ))}
          </div>
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <div className="lg:col-span-2 h-80 rounded-2xl bg-white border border-slate-200/80 animate-pulse" />
            <div className="h-80 rounded-2xl bg-white border border-slate-200/80 animate-pulse" />
          </div>
        </div>
      ) : summary ? (
        <>
          {/* KPI Cards */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-4">
            <StatCard
              title="Total Students"
              value={summary.total_students}
              subtitle="Registered students"
              icon={Users}
              accent="blue"
            />
            <StatCard
              title="Total Teachers"
              value={summary.total_teachers ?? 0}
              subtitle={`${summary.active_teachers ?? 0} active accounts`}
              icon={GraduationCap}
              accent="indigo"
            />
            <StatCard
              title="Total Sections"
              value={summary.total_sections ?? 0}
              subtitle="Configured class sections"
              icon={Layers}
              accent="amber"
            />
            <StatCard
              title="Present Today"
              value={summary.present_students_today}
              subtitle="Marked present today (IST)"
              icon={UserCheck}
              accent="emerald"
            />
            <StatCard
              title="Absent Today"
              value={summary.absent_students_today}
              subtitle={
                summary.absent_students_today > 0
                  ? 'From completed sessions'
                  : 'Completed sessions only'
              }
              icon={UserX}
              accent="rose"
            />
            <StatCard
              title="Attendance %"
              value={`${summary.attendance_percentage_today}%`}
              subtitle="Overall today rate"
              icon={Percent}
              accent="blue"
            />
          </div>

          {/* Empty state onboarding hint if no students exist yet */}
          {summary.total_students === 0 && (
            <div className="p-6 rounded-2xl bg-gradient-to-r from-blue-50 to-indigo-50/70 border border-blue-200/80 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div>
                <h3 className="font-display text-base font-semibold text-blue-950">
                  No students registered yet
                </h3>
                <p className="text-sm text-blue-800/90 mt-1">
                  Start by adding students in Student Management and capturing their facial
                  samples in Face Registration.
                </p>
              </div>
              <div className="flex items-center gap-2.5 shrink-0">
                <Link to="/students" className="btn-primary py-2">
                  Add Student
                </Link>
                <Link to="/face-registration" className="btn-secondary py-2 text-blue-700 border-blue-200">
                  <ScanFace className="w-4 h-4" />
                  Face Registration
                </Link>
              </div>
            </div>
          )}

          {/* Charts + Department Stats */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <div className="lg:col-span-2 saas-card p-6">
              <div className="flex items-center justify-between mb-5">
                <div>
                  <h2 className="font-display text-base font-semibold text-slate-900">
                    Daily Attendance Trend
                  </h2>
                  <p className="text-xs text-slate-500 mt-0.5">
                    {days === 1
                      ? "Today's present vs absent students"
                      : `Present vs absent students over the last ${days} days`}
                  </p>
                </div>
                <StatusBadge variant="info">
                  {days === 1 ? 'Today' : `${days} Days`}
                </StatusBadge>
              </div>
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={summary.daily_trend} barGap={6}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                    <XAxis
                      dataKey="date"
                      tick={{ fontSize: 11, fill: '#64748b' }}
                      axisLine={false}
                      tickLine={false}
                    />
                    <YAxis
                      allowDecimals={false}
                      tick={{ fontSize: 11, fill: '#64748b' }}
                      axisLine={false}
                      tickLine={false}
                    />
                    <Tooltip
                      cursor={{ fill: '#f8fafc' }}
                      contentStyle={{
                        borderRadius: '14px',
                        border: '1px solid #e2e8f0',
                        boxShadow: '0 10px 25px -5px rgba(15, 23, 42, 0.1)',
                        fontSize: '12px',
                      }}
                    />
                    <Legend wrapperStyle={{ fontSize: '12px', paddingTop: '8px' }} />
                    <Bar
                      dataKey="present_count"
                      name="Present"
                      fill="#2563eb"
                      radius={[6, 6, 0, 0]}
                      maxBarSize={36}
                    />
                    <Bar
                      dataKey="absent_count"
                      name="Absent"
                      fill="#cbd5e1"
                      radius={[6, 6, 0, 0]}
                      maxBarSize={36}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="saas-card p-6 flex flex-col">
              <div className="mb-5">
                <h2 className="font-display text-base font-semibold text-slate-900">
                  Department Statistics
                </h2>
                <p className="text-xs text-slate-500 mt-0.5">
                  Today&apos;s attendance rate by department
                </p>
              </div>
              {summary.department_stats.length === 0 ? (
                <div className="flex-1 flex items-center justify-center py-12 text-center text-sm text-slate-400">
                  No department records yet.
                </div>
              ) : (
                <div className="space-y-4">
                  {summary.department_stats.map((dept) => (
                    <div key={dept.department} className="space-y-1.5">
                      <div className="flex items-center justify-between text-sm">
                        <span className="font-medium text-slate-800">{dept.department}</span>
                        <span className="text-xs font-medium text-slate-500">
                          {dept.present_today}/{dept.total_students}{' '}
                          <span className="text-blue-700 font-semibold">
                            ({dept.attendance_rate}%)
                          </span>
                        </span>
                      </div>
                      <div className="w-full h-2.5 bg-slate-100 rounded-full overflow-hidden">
                        <div
                          className="h-full bg-gradient-to-r from-blue-500 to-blue-600 rounded-full transition-all duration-500"
                          style={{ width: `${Math.min(dept.attendance_rate, 100)}%` }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* Teacher-wise & Subject-wise Attendance Monitoring */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="saas-card overflow-hidden">
              <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between bg-slate-50/50">
                <div className="flex items-center gap-2.5">
                  <div className="p-1.5 rounded-lg bg-blue-50 text-blue-600">
                    <GraduationCap className="w-4 h-4" />
                  </div>
                  <h2 className="font-display text-base font-semibold text-slate-900">
                    Teacher-wise Attendance
                  </h2>
                </div>
                <Link
                  to="/teachers"
                  className="inline-flex items-center gap-1 text-xs font-semibold text-blue-600 hover:text-blue-700"
                >
                  Manage Teachers
                  <ArrowRight className="w-3.5 h-3.5" />
                </Link>
              </div>
              {(summary.teacher_wise_attendance || []).length === 0 ? (
                <div className="p-10 text-center text-sm text-slate-400">
                  No teachers registered yet.
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-sm text-left">
                    <thead className="bg-slate-50/80 text-[11px] font-semibold uppercase tracking-wider text-slate-500 border-b border-slate-100">
                      <tr>
                        <th className="px-5 py-3">Teacher</th>
                        <th className="px-5 py-3">Subject</th>
                        <th className="px-5 py-3">Today</th>
                        <th className="px-5 py-3">Total Logs</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {summary.teacher_wise_attendance.map((t) => (
                        <tr key={t.teacher_pk} className="hover:bg-slate-50/80 transition-colors">
                          <td className="px-5 py-3.5">
                            <div className="font-semibold text-slate-900">{t.teacher_name}</div>
                            <div className="text-xs font-mono text-slate-500">{t.teacher_id}</div>
                          </td>
                          <td className="px-5 py-3.5 font-medium text-slate-800">
                            {t.subject_names && t.subject_names.length > 0 ? (
                              <div className="flex flex-wrap gap-1">
                                {t.subject_names.map((sname) => (
                                  <span
                                    key={sname}
                                    className="px-2 py-0.5 rounded-full text-[11px] font-medium bg-blue-50 text-blue-700 border border-blue-200/80"
                                  >
                                    {sname}
                                  </span>
                                ))}
                              </div>
                            ) : (
                              t.subject_name
                            )}
                          </td>
                          <td className="px-5 py-3.5">
                            <span className="text-xs font-semibold text-slate-800">
                              {t.present_today}/{t.total_students} ({t.attendance_rate}%)
                            </span>
                          </td>
                          <td className="px-5 py-3.5 font-mono text-xs text-slate-600">
                            {t.total_records}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            <div className="saas-card overflow-hidden">
              <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between bg-slate-50/50">
                <div className="flex items-center gap-2.5">
                  <div className="p-1.5 rounded-lg bg-blue-50 text-blue-600">
                    <BookOpen className="w-4 h-4" />
                  </div>
                  <h2 className="font-display text-base font-semibold text-slate-900">
                    Subject-wise Attendance
                  </h2>
                </div>
                <Link
                  to="/reports"
                  className="inline-flex items-center gap-1 text-xs font-semibold text-blue-600 hover:text-blue-700"
                >
                  Subject Reports
                  <ArrowRight className="w-3.5 h-3.5" />
                </Link>
              </div>
              {(summary.subject_wise_attendance || []).length === 0 ? (
                <div className="p-10 text-center text-sm text-slate-400">
                  No subjects recorded yet.
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-sm text-left">
                    <thead className="bg-slate-50/80 text-[11px] font-semibold uppercase tracking-wider text-slate-500 border-b border-slate-100">
                      <tr>
                        <th className="px-5 py-3">Subject</th>
                        <th className="px-5 py-3">Teacher</th>
                        <th className="px-5 py-3">Today</th>
                        <th className="px-5 py-3">Logs</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {summary.subject_wise_attendance.map((s) => (
                        <tr key={s.subject_id} className="hover:bg-slate-50/80 transition-colors">
                          <td className="px-5 py-3.5">
                            <div className="font-semibold text-slate-900">{s.subject_name}</div>
                            {s.subject_code && (
                              <div className="text-xs font-mono text-slate-400">
                                {s.subject_code}
                              </div>
                            )}
                          </td>
                          <td className="px-5 py-3.5 text-xs text-slate-600">
                            {s.teacher_name || 'Admin / Unassigned'}
                          </td>
                          <td className="px-5 py-3.5 text-xs font-semibold text-slate-800">
                            {s.present_today}/{s.total_students} ({s.attendance_rate}%)
                          </td>
                          <td className="px-5 py-3.5 font-mono text-xs text-slate-600">
                            {s.total_records}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>

          {/* Semester-wise & Section-wise Attendance */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="saas-card p-6">
              <div className="flex items-center gap-2.5 mb-5">
                <div className="p-1.5 rounded-lg bg-indigo-50 text-indigo-600">
                  <Layers className="w-4 h-4" />
                </div>
                <h2 className="font-display text-base font-semibold text-slate-900">
                  Semester-wise Attendance
                </h2>
              </div>
              {(summary.semester_wise_attendance || []).length === 0 ? (
                <div className="py-8 text-center text-sm text-slate-400">
                  No semester records yet.
                </div>
              ) : (
                <div className="space-y-3.5">
                  {summary.semester_wise_attendance.map((sem) => (
                    <div key={sem.semester} className="space-y-1.5">
                      <div className="flex items-center justify-between text-sm">
                        <span className="font-medium text-slate-800">
                          Semester {sem.semester}
                        </span>
                        <span className="text-xs text-slate-500">
                          {sem.present_today}/{sem.total_students} ({sem.attendance_rate}%)
                        </span>
                      </div>
                      <div className="w-full h-2.5 bg-slate-100 rounded-full overflow-hidden">
                        <div
                          className="h-full bg-gradient-to-r from-indigo-500 to-indigo-600 rounded-full transition-all duration-500"
                          style={{ width: `${Math.min(sem.attendance_rate, 100)}%` }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="saas-card p-6">
              <div className="flex items-center gap-2.5 mb-5">
                <div className="p-1.5 rounded-lg bg-emerald-50 text-emerald-600">
                  <Users className="w-4 h-4" />
                </div>
                <h2 className="font-display text-base font-semibold text-slate-900">
                  Section-wise Attendance
                </h2>
              </div>
              {(summary.section_wise_attendance || []).length === 0 ? (
                <div className="py-8 text-center text-sm text-slate-400">
                  No section records yet.
                </div>
              ) : (
                <div className="space-y-3.5">
                  {summary.section_wise_attendance.map((sec) => (
                    <div key={sec.section} className="space-y-1.5">
                      <div className="flex items-center justify-between text-sm">
                        <span className="font-medium text-slate-800">
                          {sec.section.toLowerCase() === 'other'
                            ? 'Other'
                            : `Section ${sec.section}`}
                        </span>
                        <span className="text-xs text-slate-500">
                          {sec.present_today}/{sec.total_students} ({sec.attendance_rate}%)
                        </span>
                      </div>
                      <div className="w-full h-2.5 bg-slate-100 rounded-full overflow-hidden">
                        <div
                          className="h-full bg-gradient-to-r from-emerald-500 to-emerald-600 rounded-full transition-all duration-500"
                          style={{ width: `${Math.min(sec.attendance_rate, 100)}%` }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* Recent Attendance Activity */}
          <div className="saas-card overflow-hidden">
            <div className="px-6 py-4 border-b border-slate-100 flex flex-col sm:flex-row sm:items-center justify-between gap-3 bg-slate-50/50">
              <div className="flex items-center gap-2.5">
                <div className="p-1.5 rounded-lg bg-blue-50 text-blue-600">
                  <Activity className="w-4 h-4" />
                </div>
                <h2 className="font-display text-base font-semibold text-slate-900">
                  Recent Attendance Activity
                </h2>
              </div>
              <div className="flex items-center gap-3">
                <div className="relative">
                  <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    type="text"
                    value={activitySearch}
                    onChange={(e) => setActivitySearch(e.target.value)}
                    placeholder="Filter activity..."
                    className="pl-8 pr-3 py-1.5 rounded-xl border border-slate-200 bg-white text-xs text-slate-700 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
                  />
                </div>
                <Link
                  to="/attendance-history"
                  className="inline-flex items-center gap-1 text-xs font-semibold text-blue-600 hover:text-blue-700 shrink-0"
                >
                  View all
                  <ArrowRight className="w-3.5 h-3.5" />
                </Link>
              </div>
            </div>
            {filteredActivity.length === 0 ? (
              <div className="p-10 text-center text-sm text-slate-400">
                {summary.recent_activity.length === 0
                  ? 'No attendance has been marked yet. Start Live Attendance to recognize students.'
                  : 'No matching attendance records found.'}
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm text-left">
                  <thead className="bg-slate-50/80 text-[11px] font-semibold uppercase tracking-wider text-slate-500 border-b border-slate-100">
                    <tr>
                      <th className="px-6 py-3">Student</th>
                      <th className="px-6 py-3">Department</th>
                      <th className="px-6 py-3">Subject</th>
                      <th className="px-6 py-3">Date &amp; Time</th>
                      <th className="px-6 py-3">Confidence</th>
                      <th className="px-6 py-3">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {filteredActivity.map((rec) => (
                      <tr key={rec.id} className="hover:bg-slate-50/80 transition-colors">
                        <td className="px-6 py-3.5">
                          <div className="font-semibold text-slate-900">{rec.full_name}</div>
                          <div className="text-xs font-mono text-slate-500">{rec.student_id}</div>
                        </td>
                        <td className="px-6 py-3.5 text-slate-600">
                          <div>{rec.department}</div>
                          <div className="text-xs text-slate-400">
                            {(rec.section || 'A').toLowerCase() === 'other'
                              ? 'Other'
                              : `Sec ${rec.section || 'A'}`}
                          </div>
                        </td>
                        <td className="px-6 py-3.5 font-medium text-slate-800">{rec.subject}</td>
                        <td className="px-6 py-3.5 text-slate-600 text-xs">
                          {new Date(rec.attendance_time).toLocaleString('en-IN', {
                            timeZone: 'Asia/Kolkata',
                          })}
                        </td>
                        <td className="px-6 py-3.5 font-mono text-xs text-slate-700">
                          {(rec.confidence_score * 100).toFixed(1)}%
                        </td>
                        <td className="px-6 py-3.5">
                          <StatusBadge variant="success">{rec.status}</StatusBadge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      ) : null}
    </div>
  );
}
