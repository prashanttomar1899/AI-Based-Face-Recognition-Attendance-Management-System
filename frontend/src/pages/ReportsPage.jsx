import React, { useEffect, useState } from 'react';
import { AlertCircle, Download, FileSpreadsheet, FileText, Percent } from 'lucide-react';
import { api } from '../api/client';
import { useAuth } from '../context/AuthContext';
import StatusBadge from '../components/StatusBadge';

export default function ReportsPage() {
  const { user, isTeacher } = useAuth();
  const teacherSubjects = isTeacher
    ? user?.assigned_subjects && user.assigned_subjects.length > 0
      ? user.assigned_subjects
      : user?.assignment
      ? [user.assignment]
      : []
    : [];
  const [summaries, setSummaries] = useState([]);
  const [filters, setFilters] = useState({
    subjects: [],
    departments: [],
    semesters: [],
    sections: [],
  });

  const [subject, setSubject] = useState('');
  const [department, setDepartment] = useState('');
  const [semester, setSemester] = useState('');
  const [section, setSection] = useState('');
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');

  const [loading, setLoading] = useState(true);
  const [exporting, setExporting] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    api
      .getAttendanceFilters()
      .then(setFilters)
      .catch(() => {});
  }, []);

  const loadSummaries = async () => {
    setLoading(true);
    setError('');
    try {
      const data = await api.getAttendanceSummary({
        subject,
        department,
        semester,
        section,
        start_date: startDate,
        end_date: endDate,
      });
      setSummaries(data);
    } catch (err) {
      setError(err.message || 'Failed to compute attendance summary.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadSummaries();
  }, [subject, department, semester, section, startDate, endDate]);

  const handleExport = async (format) => {
    setExporting(format);
    setError('');
    try {
      await api.downloadAttendanceExport(format, {
        subject,
        department,
        semester,
        section,
        start_date: startDate,
        end_date: endDate,
      });
    } catch (err) {
      setError(err.message || `Failed to export ${format.toUpperCase()} report.`);
    } finally {
      setExporting('');
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">
            {isTeacher ? 'My Subject Reports & Export' : 'Reports & Analytics'}
          </h1>
          <p className="text-sm text-slate-500">
            {isTeacher
              ? `Attendance percentages and CSV/Excel exports scoped strictly to your assigned subjects (${teacherSubjects
                  .map((s) => s.subject_name)
                  .join(', ') || 'None'}).`
              : 'Student attendance percentages across tracked sessions with CSV and Excel exports.'}
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          <button
            type="button"
            onClick={() => handleExport('csv')}
            disabled={Boolean(exporting)}
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl border border-slate-300 bg-white hover:bg-slate-50 text-slate-800 text-sm font-semibold shadow-sm"
          >
            <FileText className="w-4 h-4 text-blue-600" />
            {exporting === 'csv' ? 'Exporting...' : 'Export CSV'}
          </button>
          <button
            type="button"
            onClick={() => handleExport('excel')}
            disabled={Boolean(exporting)}
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-sm font-semibold shadow-sm"
          >
            <FileSpreadsheet className="w-4 h-4" />
            {exporting === 'excel' ? 'Exporting...' : 'Export Excel (.xlsx)'}
          </button>
        </div>
      </div>

      {error && (
        <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-sm flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Report Filters */}
      <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-sm grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3 items-end">
        <div>
          <label className="block text-xs font-semibold text-slate-600 mb-1">Subject</label>
          <select
            value={subject}
            onChange={(e) => setSubject(e.target.value)}
            className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            <option value="">{isTeacher ? 'All My Subjects' : 'All Subjects'}</option>
            {(filters.subjects || []).map((sub) => (
              <option key={sub} value={sub}>
                {sub}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-600 mb-1">Department</label>
          <select
            value={department}
            onChange={(e) => setDepartment(e.target.value)}
            className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            <option value="">All Departments</option>
            {filters.departments.map((d) => (
              <option key={d} value={d}>
                {d}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-600 mb-1">Semester &amp; Sec</label>
          <div className="flex gap-1.5">
            <select
              value={semester}
              onChange={(e) => setSemester(e.target.value)}
              className="w-1/2 px-2.5 py-2 rounded-xl border border-slate-300 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-blue-500"
            >
              <option value="">All Sem</option>
              {(filters.semesters || []).map((sem) => (
                <option key={sem} value={sem}>
                  Sem {sem}
                </option>
              ))}
            </select>
            <select
              value={section}
              onChange={(e) => setSection(e.target.value)}
              className="w-1/2 px-2.5 py-2 rounded-xl border border-slate-300 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-blue-500"
            >
              <option value="">All Sec</option>
              {(filters.sections || []).map((sec) => (
                <option key={sec} value={sec}>
                  {sec.toLowerCase() === 'other' ? 'Other' : `Sec ${sec}`}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-600 mb-1">From Date</label>
          <input
            type="date"
            value={startDate}
            onChange={(e) => setStartDate(e.target.value)}
            className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-600 mb-1">To Date</label>
          <input
            type="date"
            value={endDate}
            onChange={(e) => setEndDate(e.target.value)}
            className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
        </div>

        <div>
          <button
            type="button"
            onClick={() => {
              setSubject('');
              setDepartment('');
              setSemester('');
              setSection('');
              setStartDate('');
              setEndDate('');
            }}
            className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm font-medium text-slate-600 hover:bg-slate-50"
          >
            Reset Filters
          </button>
        </div>
      </div>

      {/* Student Percentage Breakdown */}
      <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Percent className="w-4 h-4 text-blue-600" />
            <h2 className="text-base font-semibold text-slate-900">
              Student Attendance Percentage Report
            </h2>
          </div>
          <span className="text-xs text-slate-500 flex items-center gap-1">
            <Download className="w-3.5 h-3.5" /> Exports respect active filters
          </span>
        </div>

        {loading ? (
          <div className="p-10 text-center text-sm text-slate-500">Calculating percentages...</div>
        ) : summaries.length === 0 ? (
          <div className="p-12 text-center text-sm text-slate-400">
            No students found for the selected filters.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-6 py-3.5">Student ID</th>
                  <th className="px-6 py-3.5">Full Name</th>
                  <th className="px-6 py-3.5">Department</th>
                  <th className="px-6 py-3.5">Course / Sem</th>
                  <th className="px-6 py-3.5">Section (SEC)</th>
                  <th className="px-6 py-3.5">Sessions Attended</th>
                  <th className="px-6 py-3.5">Attendance %</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {summaries.map((item) => {
                  const pct = item.attendance_percentage;
                  const badgeVariant =
                    pct >= 75 ? 'success' : pct >= 50 ? 'warning' : 'danger';
                  return (
                    <tr key={item.student_id} className="hover:bg-slate-50/80">
                      <td className="px-6 py-3.5 font-mono font-semibold text-slate-800">
                        {item.student_id}
                      </td>
                      <td className="px-6 py-3.5 font-medium text-slate-900">{item.full_name}</td>
                      <td className="px-6 py-3.5 text-slate-600">{item.department}</td>
                      <td className="px-6 py-3.5 text-slate-600">
                        {item.course} • Sem {item.semester}
                      </td>
                      <td className="px-6 py-3.5">
                        <StatusBadge variant="info">
                          {(item.section || 'A').toLowerCase() === 'other'
                            ? 'Other'
                            : `Sec ${item.section || 'A'}`}
                        </StatusBadge>
                      </td>
                      <td className="px-6 py-3.5 text-slate-700 font-medium">
                        {item.days_present} / {item.total_tracked_days}
                      </td>
                      <td className="px-6 py-3.5">
                        <div className="flex items-center gap-3">
                          <div className="w-24 h-2 bg-slate-100 rounded-full overflow-hidden">
                            <div
                              className={`h-full rounded-full ${
                                pct >= 75
                                  ? 'bg-emerald-500'
                                  : pct >= 50
                                  ? 'bg-amber-500'
                                  : 'bg-rose-500'
                              }`}
                              style={{ width: `${Math.min(pct, 100)}%` }}
                            />
                          </div>
                          <StatusBadge variant={badgeVariant}>{pct.toFixed(1)}%</StatusBadge>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
