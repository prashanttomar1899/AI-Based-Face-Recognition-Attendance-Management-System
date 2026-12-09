import React, { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  BookOpen,
  ClipboardList,
  Percent,
  RefreshCw,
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

export default function TeacherDashboardPage() {
  const [data, setData] = useState(null);
  const [days, setDays] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [recordSearch, setRecordSearch] = useState('');

  const loadDashboard = async (range = days) => {
    setLoading(true);
    setError('');
    try {
      const res = await api.getTeacherDashboard(range);
      setData(res);
    } catch (err) {
      setError(err.message || 'Failed to load teacher dashboard.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadDashboard(days);
  }, [days]);

  const filteredRecords = useMemo(() => {
    const records = data?.recent_attendance_records || [];
    const q = recordSearch.trim().toLowerCase();
    if (!q) return records;
    return records.filter(
      (rec) =>
        (rec.full_name || '').toLowerCase().includes(q) ||
        (rec.student_id || '').toLowerCase().includes(q) ||
        (rec.subject || '').toLowerCase().includes(q)
    );
  }, [data, recordSearch]);

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-bold text-slate-900 tracking-tight">
            Teacher Dashboard
          </h1>
          <p className="text-sm text-slate-500 mt-0.5">
            Strictly isolated faculty overview across your assigned subjects and enrolled students.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <select
            value={days}
            onChange={(e) => setDays(Number(e.target.value))}
            className="px-3.5 py-2 rounded-xl border border-slate-200 bg-white text-sm font-medium text-slate-700 shadow-sm focus:outline-none focus:ring-2 focus:ring-indigo-500/25 focus:border-indigo-600 transition-all"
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
        </div>
      </div>

      {error && (
        <div className="p-4 rounded-2xl bg-rose-50 border border-rose-200 text-rose-700 text-sm flex items-center gap-2.5">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {loading && !data ? (
        <div className="space-y-6">
          <div className="h-28 rounded-2xl bg-white border border-slate-200/80 animate-pulse" />
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
            {[...Array(5)].map((_, idx) => (
              <div
                key={idx}
                className="h-32 rounded-2xl bg-white border border-slate-200/80 animate-pulse"
              />
            ))}
          </div>
        </div>
      ) : data ? (
        <>
          {/* Assignment Banner */}
          <div className="relative overflow-hidden p-6 rounded-2xl bg-gradient-to-r from-navy-950 via-[#101c42] to-indigo-950 text-white shadow-card-hover flex flex-col md:flex-row md:items-center justify-between gap-4">
            <div className="absolute inset-0 bg-navy-grid opacity-40 pointer-events-none" />
            <div className="relative z-10 flex items-start gap-4">
              <div className="w-12 h-12 rounded-2xl bg-indigo-500/25 border border-indigo-400/35 flex items-center justify-center shrink-0">
                <BookOpen className="w-6 h-6 text-indigo-300" />
              </div>
              <div>
                <p className="text-[11px] font-semibold uppercase tracking-wider text-indigo-300">
                  Assigned Subjects ({data.total_assigned_subjects ?? data.assigned_subjects?.length ?? 0}) • {data.teacher_id}
                </p>
                <h2 className="font-display text-xl font-bold mt-0.5 text-white">
                  {data.assigned_subjects && data.assigned_subjects.length > 0
                    ? data.assigned_subjects.map((s) => s.subject_name).join(' • ')
                    : data.assigned_subject_name || 'No Subjects Assigned'}
                </h2>
                <p className="text-xs text-slate-300 mt-1">
                  Instructor: <strong className="text-white">{data.full_name}</strong> • {data.email}
                </p>
              </div>
            </div>

            <div className="relative z-10 flex items-center gap-3 text-xs shrink-0">
              <div className="px-4 py-2.5 rounded-xl bg-white/10 border border-white/15 backdrop-blur-sm">
                <p className="text-slate-300 text-[11px]">Assigned Subjects</p>
                <p className="font-display text-xl font-bold text-white">
                  {data.total_assigned_subjects ?? data.assigned_subjects?.length ?? 0}
                </p>
              </div>
            </div>
          </div>

          {/* KPI Cards */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
            <StatCard
              title="Assigned Subjects"
              value={data.total_assigned_subjects ?? data.assigned_subjects?.length ?? 0}
              subtitle="Managed by Admin"
              icon={BookOpen}
              accent="indigo"
            />
            <StatCard
              title="Enrolled Students"
              value={data.total_assigned_students}
              subtitle={`${data.enrolled_assigned_students} enrolled • ${data.total_embeddings ?? 0} embeddings`}
              icon={Users}
              accent="blue"
            />
            <StatCard
              title="Present Today"
              value={data.present_students_today}
              subtitle="Marked present today (IST)"
              icon={UserCheck}
              accent="emerald"
            />
            <StatCard
              title="Absent Today"
              value={data.absent_students_today}
              subtitle={
                data.absent_students_today > 0
                  ? 'From completed sessions'
                  : 'Completed sessions only'
              }
              icon={UserX}
              accent="rose"
            />
            <StatCard
              title="Today's Attendance %"
              value={`${data.attendance_percentage_today}%`}
              subtitle="Overall today rate"
              icon={Percent}
              accent="amber"
            />
          </div>

          {/* Subject-wise Breakdown Table */}
          <div className="saas-card overflow-hidden">
            <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between bg-slate-50/50">
              <div className="flex items-center gap-2.5">
                <div className="p-1.5 rounded-lg bg-indigo-50 text-indigo-600">
                  <BookOpen className="w-4 h-4" />
                </div>
                <h2 className="font-display text-base font-semibold text-slate-900">
                  Subject-wise Attendance &amp; Student Count
                </h2>
              </div>
              <Link
                to="/teacher/subjects"
                className="inline-flex items-center gap-1 text-xs font-semibold text-indigo-600 hover:text-indigo-700"
              >
                View My Subjects
                <ArrowRight className="w-3.5 h-3.5" />
              </Link>
            </div>
            {(data.assigned_subjects || []).length === 0 ? (
              <div className="p-10 text-center text-sm text-slate-400">
                No subjects assigned to your account yet.
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm text-left">
                  <thead className="bg-slate-50/80 text-[11px] font-semibold uppercase tracking-wider text-slate-500 border-b border-slate-100">
                    <tr>
                      <th className="px-6 py-3">Subject</th>
                      <th className="px-6 py-3">Code</th>
                      <th className="px-6 py-3">Enrolled Students</th>
                      <th className="px-6 py-3">Present Today</th>
                      <th className="px-6 py-3">Absent Today</th>
                      <th className="px-6 py-3">Today Rate</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {data.assigned_subjects.map((sub) => (
                      <tr key={sub.subject_id} className="hover:bg-slate-50/80 transition-colors">
                        <td className="px-6 py-3.5 font-semibold text-slate-900">
                          {sub.subject_name}
                        </td>
                        <td className="px-6 py-3.5 font-mono text-xs text-slate-500">
                          {sub.subject_code || '—'}
                        </td>
                        <td className="px-6 py-3.5 font-mono text-slate-800">
                          {sub.total_students}
                        </td>
                        <td className="px-6 py-3.5 font-mono text-emerald-700 font-semibold">
                          {sub.present_today}
                        </td>
                        <td className="px-6 py-3.5 font-mono text-rose-600 font-semibold">
                          {sub.absent_today ?? 0}
                        </td>
                        <td className="px-6 py-3.5">
                          <StatusBadge
                            variant={
                              sub.attendance_rate >= 75
                                ? 'success'
                                : sub.attendance_rate >= 50
                                ? 'warning'
                                : 'neutral'
                            }
                          >
                            {sub.attendance_rate}%
                          </StatusBadge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          {/* Daily Trend Chart */}
          <div className="saas-card p-6">
            <div className="flex items-center justify-between mb-5">
              <div>
                <h2 className="font-display text-base font-semibold text-slate-900">
                  Daily Attendance Trend (My Subjects)
                </h2>
                <p className="text-xs text-slate-500 mt-0.5">
                  {days === 1
                    ? "Today's present vs absent enrolled students"
                    : `Present vs absent enrolled students over the last ${days} days`}
                </p>
              </div>
              <Link
                to="/teacher/reports"
                className="inline-flex items-center gap-1.5 text-xs font-semibold text-indigo-600 hover:text-indigo-700"
              >
                <ClipboardList className="w-3.5 h-3.5" />
                Export Report
                <ArrowRight className="w-3.5 h-3.5" />
              </Link>
            </div>
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.daily_trend} barGap={6}>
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
                    fill="#4f46e5"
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

          {/* Recent Attendance Records */}
          <div className="saas-card overflow-hidden">
            <div className="px-6 py-4 border-b border-slate-100 flex flex-col sm:flex-row sm:items-center justify-between gap-3 bg-slate-50/50">
              <div className="flex items-center gap-2.5">
                <div className="p-1.5 rounded-lg bg-indigo-50 text-indigo-600">
                  <Activity className="w-4 h-4" />
                </div>
                <h2 className="font-display text-base font-semibold text-slate-900">
                  Recent Attendance Records
                </h2>
              </div>
              <div className="flex items-center gap-3">
                <div className="relative">
                  <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    type="text"
                    value={recordSearch}
                    onChange={(e) => setRecordSearch(e.target.value)}
                    placeholder="Filter records..."
                    className="pl-8 pr-3 py-1.5 rounded-xl border border-slate-200 bg-white text-xs text-slate-700 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500"
                  />
                </div>
                <Link
                  to="/teacher/attendance-history"
                  className="inline-flex items-center gap-1 text-xs font-semibold text-indigo-600 hover:text-indigo-700 shrink-0"
                >
                  View all
                  <ArrowRight className="w-3.5 h-3.5" />
                </Link>
              </div>
            </div>
            {filteredRecords.length === 0 ? (
              <div className="p-10 text-center text-sm text-slate-400">
                {data.recent_attendance_records.length === 0
                  ? 'No attendance records logged for your assigned subjects yet.'
                  : 'No matching attendance records found.'}
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm text-left">
                  <thead className="bg-slate-50/80 text-[11px] font-semibold uppercase tracking-wider text-slate-500 border-b border-slate-100">
                    <tr>
                      <th className="px-6 py-3">Student</th>
                      <th className="px-6 py-3">Subject</th>
                      <th className="px-6 py-3">Semester / Section</th>
                      <th className="px-6 py-3">Date &amp; Time</th>
                      <th className="px-6 py-3">Confidence</th>
                      <th className="px-6 py-3">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {filteredRecords.map((rec) => (
                      <tr key={rec.id} className="hover:bg-slate-50/80 transition-colors">
                        <td className="px-6 py-3.5">
                          <div className="font-semibold text-slate-900">{rec.full_name}</div>
                          <div className="text-xs font-mono text-slate-500">{rec.student_id}</div>
                        </td>
                        <td className="px-6 py-3.5 font-medium text-slate-800">{rec.subject}</td>
                        <td className="px-6 py-3.5 text-slate-600 text-xs">
                          Sem {rec.semester} • Sec {rec.section}
                        </td>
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
