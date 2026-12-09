import React, { useEffect, useState } from 'react';
import {
  AlertCircle,
  Calendar,
  CheckCircle2,
  Edit3,
  Filter,
  Search,
  Trash2,
} from 'lucide-react';
import { api } from '../api/client';
import { useAuth } from '../context/AuthContext';
import Modal from '../components/Modal';
import StatusBadge from '../components/StatusBadge';

export default function AttendanceHistoryPage() {
  const { user, isTeacher } = useAuth();
  const teacherSubjects = isTeacher
    ? user?.assigned_subjects && user.assigned_subjects.length > 0
      ? user.assigned_subjects
      : user?.assignment
      ? [user.assignment]
      : []
    : [];
  const [records, setRecords] = useState([]);
  const [total, setTotal] = useState(0);
  const [filters, setFilters] = useState({
    subjects: [],
    subject_options: [],
    departments: [],
    semesters: [],
    sections: [],
  });

  const [search, setSearch] = useState('');
  const [attendanceDate, setAttendanceDate] = useState('');
  const [subject, setSubject] = useState('');
  const [department, setDepartment] = useState('');
  const [semester, setSemester] = useState('');
  const [section, setSection] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [feedback, setFeedback] = useState('');

  // Admin Edit Attendance Modal
  const [editingRecord, setEditingRecord] = useState(null);
  const [editForm, setEditForm] = useState({
    status: 'Present',
    semester: '',
    section: '',
    subject: '',
  });
  const [editSaving, setEditSaving] = useState(false);

  const loadFilters = async () => {
    try {
      const res = await api.getAttendanceFilters();
      setFilters(res);
    } catch {
      // ignore filter option failures
    }
  };

  const loadAttendance = async () => {
    setLoading(true);
    setError('');
    try {
      const res = await api.listAttendance({
        search,
        attendance_date: attendanceDate,
        subject,
        department,
        semester,
        section,
      });
      setRecords(res.items);
      setTotal(res.total);
    } catch (err) {
      setError(err.message || 'Failed to load attendance history.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadFilters();
  }, []);

  useEffect(() => {
    loadAttendance();
  }, [search, attendanceDate, subject, department, semester, section]);

  const openEditModal = (rec) => {
    setEditingRecord(rec);
    setEditForm({
      status: rec.status || 'Present',
      semester: rec.semester || '',
      section: rec.section || 'A',
      subject: rec.subject || '',
    });
  };

  const handleSaveEdit = async (e) => {
    e.preventDefault();
    if (!editingRecord) return;
    setEditSaving(true);
    setError('');
    try {
      await api.updateAttendanceRecord(editingRecord.id, {
        status: editForm.status,
        semester: editForm.semester.trim(),
        section: editForm.section.trim(),
        subject: editForm.subject.trim(),
      });
      setFeedback(`Updated attendance record #${editingRecord.id} for ${editingRecord.full_name}.`);
      setEditingRecord(null);
      await Promise.all([loadAttendance(), loadFilters()]);
    } catch (err) {
      setError(err.message || 'Failed to update attendance record.');
    } finally {
      setEditSaving(false);
    }
  };

  const handleDeleteRecord = async (rec) => {
    if (
      !window.confirm(
        `Delete attendance record for ${rec.full_name} (${rec.subject} on ${rec.attendance_date})?`
      )
    ) {
      return;
    }
    try {
      await api.deleteAttendanceRecord(rec.id);
      setFeedback(`Deleted attendance record #${rec.id}.`);
      await Promise.all([loadAttendance(), loadFilters()]);
    } catch (err) {
      setError(err.message || 'Failed to delete attendance record.');
    }
  };

  const resetFilters = () => {
    setSearch('');
    setAttendanceDate('');
    setSubject('');
    setDepartment('');
    setSemester('');
    setSection('');
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">
          {isTeacher ? 'My Subject Attendance History' : 'Attendance History'}
        </h1>
        <p className="text-sm text-slate-500">
          {isTeacher
            ? `Showing ${total} record(s) strictly across your assigned subjects (${teacherSubjects
                .map((s) => s.subject_name)
                .join(', ') || 'None'}).`
            : `Search and filter ${total} recorded attendance entries by student, date, subject, or department.`}
        </p>
      </div>

      {feedback && (
        <div className="p-3.5 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-700 text-sm flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 shrink-0" />
            <span>{feedback}</span>
          </div>
          <button
            type="button"
            onClick={() => setFeedback('')}
            className="text-xs font-semibold hover:underline"
          >
            Dismiss
          </button>
        </div>
      )}

      {error && (
        <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-sm flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Filter Bar */}
      <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-sm grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3">
        <div className="relative lg:col-span-2">
          <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search Student ID or Name..."
            className="w-full pl-10 pr-4 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
        </div>

        <div className="relative">
          <Calendar className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="date"
            value={attendanceDate}
            onChange={(e) => setAttendanceDate(e.target.value)}
            className="w-full pl-9 pr-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
        </div>

        <select
          value={subject}
          onChange={(e) => setSubject(e.target.value)}
          className="px-3 py-2 rounded-xl border border-slate-300 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-blue-500"
        >
          <option value="">{isTeacher ? 'All My Subjects' : 'All Subjects'}</option>
          {(filters.subjects || []).map((sub) => (
            <option key={sub} value={sub}>
              {sub}
            </option>
          ))}
        </select>

        <select
          value={department}
          onChange={(e) => setDepartment(e.target.value)}
          className="px-3 py-2 rounded-xl border border-slate-300 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-blue-500"
        >
          <option value="">All Departments</option>
          {filters.departments.map((dept) => (
            <option key={dept} value={dept}>
              {dept}
            </option>
          ))}
        </select>

        <div className="flex gap-2">
          <select
            value={semester}
            onChange={(e) => setSemester(e.target.value)}
            className="flex-1 px-3 py-2 rounded-xl border border-slate-300 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            <option value="">All Sems</option>
            {(filters.semesters || []).map((sem) => (
              <option key={sem} value={sem}>
                Sem {sem}
              </option>
            ))}
          </select>
          <select
            value={section}
            onChange={(e) => setSection(e.target.value)}
            className="flex-1 px-3 py-2 rounded-xl border border-slate-300 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            <option value="">All Secs</option>
            {(filters.sections || []).map((sec) => (
              <option key={sec} value={sec}>
                {sec.toLowerCase() === 'other' ? 'Other' : `Sec ${sec}`}
              </option>
            ))}
          </select>
          <button
            type="button"
            onClick={resetFilters}
            title="Clear filters"
            className="px-3 py-2 rounded-xl border border-slate-300 text-xs font-medium text-slate-600 hover:bg-slate-50"
          >
            <Filter className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* Table */}
      <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm overflow-hidden">
        {loading ? (
          <div className="p-10 text-center text-sm text-slate-500">Loading attendance records...</div>
        ) : records.length === 0 ? (
          <div className="p-12 text-center text-sm text-slate-400">
            No attendance records found matching your criteria.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-5 py-3.5">Student</th>
                  <th className="px-5 py-3.5">Department / Course</th>
                  <th className="px-5 py-3.5">Section (SEC)</th>
                  <th className="px-5 py-3.5">Subject</th>
                  <th className="px-5 py-3.5">Date & Time</th>
                  <th className="px-5 py-3.5">Confidence</th>
                  <th className="px-5 py-3.5">Liveness</th>
                  <th className="px-5 py-3.5">Status</th>
                  {!isTeacher && <th className="px-5 py-3.5 text-right">Action</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {records.map((rec) => (
                  <tr key={rec.id} className="hover:bg-slate-50/80">
                    <td className="px-5 py-3.5">
                      <div className="font-medium text-slate-900">{rec.full_name}</div>
                      <div className="text-xs font-mono text-slate-500">{rec.student_id}</div>
                    </td>
                    <td className="px-5 py-3.5">
                      <div className="text-slate-800">{rec.department}</div>
                      <div className="text-xs text-slate-500">
                        {rec.course} • Sem {rec.semester}
                      </div>
                    </td>
                    <td className="px-5 py-3.5">
                      <StatusBadge variant="info">
                        {(rec.section || 'A').toLowerCase() === 'other'
                          ? 'Other'
                          : `Sec ${rec.section || 'A'}`}
                      </StatusBadge>
                    </td>
                    <td className="px-5 py-3.5 font-medium text-slate-800">{rec.subject}</td>
                    <td className="px-5 py-3.5 text-slate-600">
                      <div>{rec.attendance_date}</div>
                      <div className="text-xs text-slate-400">
                        {new Date(rec.attendance_time).toLocaleTimeString('en-IN', {
                          timeZone: 'Asia/Kolkata',
                        })}
                      </div>
                    </td>
                    <td className="px-5 py-3.5 font-mono text-xs text-slate-700">
                      {(rec.confidence_score * 100).toFixed(1)}%
                    </td>
                    <td className="px-5 py-3.5">
                      <StatusBadge variant={rec.liveness_verified ? 'success' : 'neutral'}>
                        {rec.liveness_verified ? 'Verified' : 'Standard'}
                      </StatusBadge>
                    </td>
                    <td className="px-5 py-3.5">
                      <StatusBadge variant="success">{rec.status}</StatusBadge>
                    </td>
                    {!isTeacher && (
                      <td className="px-5 py-3.5 text-right">
                        <div className="inline-flex items-center gap-1">
                          <button
                            type="button"
                            onClick={() => openEditModal(rec)}
                            className="p-1.5 rounded-lg text-slate-500 hover:text-blue-600 hover:bg-blue-50"
                            title="Edit attendance record"
                          >
                            <Edit3 className="w-4 h-4" />
                          </button>
                          <button
                            type="button"
                            onClick={() => handleDeleteRecord(rec)}
                            className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50"
                            title="Delete record"
                          >
                            <Trash2 className="w-4 h-4" />
                          </button>
                        </div>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Admin Edit Attendance Modal */}
      <Modal
        isOpen={Boolean(editingRecord)}
        onClose={() => setEditingRecord(null)}
        title="Modify Attendance Record"
      >
        {editingRecord && (
          <form onSubmit={handleSaveEdit} className="space-y-4">
            <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 text-xs">
              <p className="font-semibold text-slate-900">
                {editingRecord.full_name} ({editingRecord.student_id})
              </p>
              <p className="text-slate-500 mt-0.5">
                Date: {editingRecord.attendance_date} • Record #{editingRecord.id}
              </p>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Status</label>
                <select
                  value={editForm.status}
                  onChange={(e) => setEditForm({ ...editForm, status: e.target.value })}
                  className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm bg-white"
                >
                  <option value="Present">Present</option>
                  <option value="Late">Late</option>
                  <option value="Excused">Excused</option>
                  <option value="Absent">Absent</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Subject</label>
                <input
                  type="text"
                  value={editForm.subject}
                  onChange={(e) => setEditForm({ ...editForm, subject: e.target.value })}
                  className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Semester</label>
                <input
                  type="text"
                  value={editForm.semester}
                  onChange={(e) => setEditForm({ ...editForm, semester: e.target.value })}
                  className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Section</label>
                <select
                  value={editForm.section}
                  onChange={(e) => setEditForm({ ...editForm, section: e.target.value })}
                  className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm bg-white"
                >
                  {(filters.sections || ['A', 'B', 'C', 'D', 'E', 'F', 'Other']).map((sec) => (
                    <option key={sec} value={sec}>
                      {sec}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setEditingRecord(null)}
                className="px-4 py-2 rounded-xl border border-slate-300 text-sm font-medium text-slate-700 hover:bg-slate-50"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={editSaving}
                className="px-5 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 disabled:opacity-60 text-white text-sm font-semibold"
              >
                {editSaving ? 'Saving...' : 'Save Changes'}
              </button>
            </div>
          </form>
        )}
      </Modal>
    </div>
  );
}
