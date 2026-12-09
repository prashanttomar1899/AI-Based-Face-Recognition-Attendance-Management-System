import React, { useEffect, useState } from 'react';
import { AlertCircle, Eye, Search, Users } from 'lucide-react';
import { api } from '../api/client';
import { useAuth } from '../context/AuthContext';
import Modal from '../components/Modal';
import StatusBadge from '../components/StatusBadge';

export default function TeacherStudentsPage() {
  const { user } = useAuth();
  const assignment = user?.assignment;

  const [students, setStudents] = useState([]);
  const [total, setTotal] = useState(0);
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [viewingStudent, setViewingStudent] = useState(null);

  const loadStudents = async () => {
    setLoading(true);
    setError('');
    try {
      const res = await api.listStudents({ search });
      setStudents(res.items || []);
      setTotal(res.total || 0);
    } catch (err) {
      setError(err.message || 'Failed to load assigned students.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadStudents();
  }, [search]);

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">My Assigned Students</h1>
          <p className="text-sm text-slate-500">
            Showing {total} student(s) in Semester {assignment?.semester || '—'} • Section{' '}
            {assignment?.section || '—'} for <strong>{assignment?.subject_name || '—'}</strong>.
          </p>
        </div>
        <StatusBadge variant="info">
          <Users className="w-3.5 h-3.5" />
          Sem {assignment?.semester} • Sec {assignment?.section}
        </StatusBadge>
      </div>

      {error && (
        <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-sm flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-sm">
        <div className="relative">
          <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search assigned students by ID, name, or email..."
            className="w-full pl-10 pr-4 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
        </div>
      </div>

      <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm overflow-hidden">
        {loading ? (
          <div className="p-10 text-center text-sm text-slate-500">Loading assigned students...</div>
        ) : students.length === 0 ? (
          <div className="p-12 text-center text-sm text-slate-500">
            No active students found in Semester {assignment?.semester}, Section{' '}
            {assignment?.section}.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-5 py-3.5">Student ID</th>
                  <th className="px-5 py-3.5">Full Name</th>
                  <th className="px-5 py-3.5">Department / Course</th>
                  <th className="px-5 py-3.5">Sem / Section</th>
                  <th className="px-5 py-3.5">Face Enrollment</th>
                  <th className="px-5 py-3.5 text-right">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {students.map((st) => (
                  <tr key={st.id} className="hover:bg-slate-50/70">
                    <td className="px-5 py-3.5 font-mono font-semibold text-slate-800">
                      {st.student_id}
                    </td>
                    <td className="px-5 py-3.5">
                      <div className="font-medium text-slate-900">{st.full_name}</div>
                      <div className="text-xs text-slate-500">{st.email}</div>
                    </td>
                    <td className="px-5 py-3.5">
                      <div className="text-slate-800">{st.department}</div>
                      <div className="text-xs text-slate-500">{st.course}</div>
                    </td>
                    <td className="px-5 py-3.5">
                      <StatusBadge variant="info">
                        Sem {st.semester} • Sec {st.section}
                      </StatusBadge>
                    </td>
                    <td className="px-5 py-3.5">
                      {st.face_samples_count > 0 ? (
                        <StatusBadge variant="success">
                          {st.face_samples_count} sample(s)
                        </StatusBadge>
                      ) : (
                        <StatusBadge variant="warning">Not enrolled</StatusBadge>
                      )}
                    </td>
                    <td className="px-5 py-3.5 text-right">
                      <button
                        type="button"
                        onClick={() => setViewingStudent(st)}
                        className="p-1.5 rounded-lg text-slate-500 hover:text-blue-600 hover:bg-slate-100"
                        title="View Student Details"
                      >
                        <Eye className="w-4 h-4" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <Modal
        isOpen={Boolean(viewingStudent)}
        onClose={() => setViewingStudent(null)}
        title="Student Details"
      >
        {viewingStudent && (
          <div className="space-y-4 text-sm">
            <div className="p-4 rounded-2xl bg-slate-50 border border-slate-200 flex items-center justify-between">
              <div>
                <h3 className="text-lg font-bold text-slate-900">{viewingStudent.full_name}</h3>
                <p className="text-xs font-mono text-slate-500">{viewingStudent.student_id}</p>
              </div>
              <StatusBadge variant={viewingStudent.face_samples_count > 0 ? 'success' : 'warning'}>
                {viewingStudent.face_samples_count} face sample(s)
              </StatusBadge>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="p-3 rounded-xl border border-slate-200">
                <p className="text-xs text-slate-500">Department</p>
                <p className="font-semibold text-slate-900 mt-0.5">{viewingStudent.department}</p>
              </div>
              <div className="p-3 rounded-xl border border-slate-200">
                <p className="text-xs text-slate-500">Course</p>
                <p className="font-semibold text-slate-900 mt-0.5">{viewingStudent.course}</p>
              </div>
              <div className="p-3 rounded-xl border border-slate-200">
                <p className="text-xs text-slate-500">Semester &amp; Section</p>
                <p className="font-semibold text-slate-900 mt-0.5">
                  Sem {viewingStudent.semester} • Sec {viewingStudent.section}
                </p>
              </div>
              <div className="p-3 rounded-xl border border-slate-200">
                <p className="text-xs text-slate-500">Email</p>
                <p className="font-medium text-slate-900 mt-0.5 break-all">{viewingStudent.email}</p>
              </div>
            </div>
            <div className="flex justify-end pt-2">
              <button
                type="button"
                onClick={() => setViewingStudent(null)}
                className="px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-sm font-semibold"
              >
                Close
              </button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
