import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertCircle,
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  Edit3,
  Eye,
  GraduationCap,
  Plus,
  Power,
  Search,
  Trash2,
  UserPlus,
  Users,
  X,
} from 'lucide-react';
import { api } from '../api/client';
import { useAuth } from '../context/AuthContext';
import Modal from '../components/Modal';
import StatCard from '../components/StatCard';
import StatusBadge from '../components/StatusBadge';

const EMPTY_FORM = {
  name: '',
  subject_code: '',
  department: '',
  semester: '',
  associated_sections: [],
};

export default function SubjectsPage() {
  const { isTeacher } = useAuth();

  const [subjects, setSubjects] = useState([]);
  const [teachers, setTeachers] = useState([]);
  const [availableSections, setAvailableSections] = useState([]);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all'); // 'all' | 'active' | 'inactive'
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [feedback, setFeedback] = useState('');

  // Admin Create/Edit Modal
  const [modalOpen, setModalOpen] = useState(false);
  const [editingSubject, setEditingSubject] = useState(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [formError, setFormError] = useState('');
  const [saving, setSaving] = useState(false);

  // Admin Assign Teachers to Subject Modal
  const [teacherModalSubject, setTeacherModalSubject] = useState(null);
  const [selectedTeacherPks, setSelectedTeacherPks] = useState([]);
  const [savingTeachers, setSavingTeachers] = useState(false);

  // Admin Delete Subject Confirmation Modal
  const [deleteModalSubject, setDeleteModalSubject] = useState(null);
  const [deletingSubject, setDeletingSubject] = useState(false);

  // Admin View Enrolled Students Modal
  const [enrolledModalSubject, setEnrolledModalSubject] = useState(null);
  const [enrolledStudents, setEnrolledStudents] = useState([]);
  const [loadingEnrolled, setLoadingEnrolled] = useState(false);

  const loadSubjects = async () => {
    setLoading(true);
    setError('');
    try {
      if (isTeacher) {
        const items = await api.getTeacherSubjects();
        setSubjects(items || []);
      } else {
        const [subjRes, tchRes, secRes] = await Promise.all([
          api.listSubjects(false),
          api.listTeachers().catch(() => ({ items: [] })),
          api.listSections(true).catch(() => ({ items: [] })),
        ]);
        setSubjects(subjRes.items || []);
        setTeachers(tchRes.items || []);
        setAvailableSections(secRes.items || []);
      }
    } catch (err) {
      setError(err.message || 'Failed to load subjects.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadSubjects();
  }, [isTeacher]);

  const openCreateModal = () => {
    setEditingSubject(null);
    setForm(EMPTY_FORM);
    setFormError('');
    setModalOpen(true);
  };

  const openEditModal = (subj) => {
    setEditingSubject(subj);
    setForm({
      name: subj.name || '',
      subject_code: subj.subject_code || '',
      department: subj.department || '',
      semester: subj.semester || '',
      associated_sections: subj.associated_sections || [],
    });
    setFormError('');
    setModalOpen(true);
  };

  const toggleAssociatedSection = (secName) => {
    setForm((prev) => {
      const exists = prev.associated_sections.some(
        (s) => s.toUpperCase() === secName.toUpperCase()
      );
      return {
        ...prev,
        associated_sections: exists
          ? prev.associated_sections.filter((s) => s.toUpperCase() !== secName.toUpperCase())
          : [...prev.associated_sections, secName],
      };
    });
  };

  const openTeacherModal = (subj) => {
    setTeacherModalSubject(subj);
    setSelectedTeacherPks((subj.assigned_teachers || []).map((t) => t.teacher_pk));
  };

  const toggleTeacherPk = (teacherPk) => {
    setSelectedTeacherPks((prev) =>
      prev.includes(teacherPk) ? prev.filter((id) => id !== teacherPk) : [...prev, teacherPk]
    );
  };

  const handleSaveSubjectTeachers = async (e) => {
    e.preventDefault();
    if (!teacherModalSubject) return;
    setSavingTeachers(true);
    setError('');
    try {
      await api.updateSubjectTeachers(teacherModalSubject.id, selectedTeacherPks);
      setFeedback(`Updated teacher assignments for "${teacherModalSubject.name}".`);
      setTeacherModalSubject(null);
      await loadSubjects();
    } catch (err) {
      setError(err.message || 'Failed to update teacher assignments.');
    } finally {
      setSavingTeachers(false);
    }
  };

  const handleRemoveTeacherAssignment = async (subj, teacherItem) => {
    if (
      !window.confirm(
        `Remove "${subj.name}" assignment from ${teacherItem.full_name} (${teacherItem.teacher_id})? Historical attendance records will remain intact.`
      )
    ) {
      return;
    }
    setError('');
    try {
      await api.removeTeacherFromSubject(subj.id, teacherItem.teacher_pk);
      setFeedback(`Removed "${subj.name}" from ${teacherItem.full_name}.`);
      await loadSubjects();
    } catch (err) {
      setError(err.message || 'Failed to remove teacher assignment.');
    }
  };

  const handleSave = async (e) => {
    e.preventDefault();
    if (form.name.trim().length < 2) {
      setFormError('Subject name must be at least 2 characters.');
      return;
    }
    setSaving(true);
    setFormError('');
    try {
      const payload = {
        name: form.name.trim(),
        subject_code: form.subject_code.trim() || null,
        department: form.department.trim() || null,
        semester: form.semester.trim() || null,
        associated_sections: form.associated_sections,
      };
      if (editingSubject) {
        await api.updateSubject(editingSubject.id, payload);
        setFeedback(`Updated subject "${payload.name}".`);
      } else {
        await api.createSubject(payload);
        setFeedback(`Created subject "${payload.name}".`);
      }
      setModalOpen(false);
      await loadSubjects();
    } catch (err) {
      setFormError(err.message || 'Failed to save subject.');
    } finally {
      setSaving(false);
    }
  };

  const handleToggleActive = async (subj) => {
    const actionLabel = subj.is_active ? 'deactivate' : 'activate';
    if (!window.confirm(`Are you sure you want to ${actionLabel} "${subj.name}"?`)) {
      return;
    }
    setError('');
    try {
      await api.updateSubject(subj.id, { is_active: !subj.is_active });
      setFeedback(
        subj.is_active
          ? `Deactivated subject "${subj.name}".`
          : `Activated subject "${subj.name}".`
      );
      await loadSubjects();
    } catch (err) {
      setError(err.message || `Failed to ${actionLabel} subject.`);
    }
  };

  const openDeleteModal = (subj) => {
    setDeleteModalSubject(subj);
  };

  const confirmDeleteSubject = async () => {
    if (!deleteModalSubject) return;
    setDeletingSubject(true);
    setError('');
    try {
      const res = await api.deleteSubject(deleteModalSubject.id);
      setFeedback(res?.message || `Deleted subject "${deleteModalSubject.name}".`);
      setDeleteModalSubject(null);
      await loadSubjects();
    } catch (err) {
      setError(err.message || 'Failed to delete subject.');
    } finally {
      setDeletingSubject(false);
    }
  };

  const openEnrolledModal = async (subj) => {
    setEnrolledModalSubject(subj);
    setEnrolledStudents([]);
    setLoadingEnrolled(true);
    try {
      const res = await api.listStudents({ subject_id: subj.id, is_active: true });
      setEnrolledStudents(res?.items || []);
    } catch (err) {
      setError(err.message || 'Failed to load enrolled students.');
    } finally {
      setLoadingEnrolled(false);
    }
  };

  // Normalize rows for teacher vs admin
  const filtered = subjects.filter((s) => {
    const name = (isTeacher ? s.subject_name : s.name) || '';
    const code = s.subject_code || '';
    const dept = s.department || '';
    const q = search.trim().toLowerCase();
    const matchesSearch =
      !q ||
      name.toLowerCase().includes(q) ||
      code.toLowerCase().includes(q) ||
      dept.toLowerCase().includes(q);
    if (!matchesSearch) return false;
    if (!isTeacher) {
      if (statusFilter === 'active' && !s.is_active) return false;
      if (statusFilter === 'inactive' && s.is_active) return false;
    }
    return true;
  });

  if (isTeacher) {
    const totalStudents = subjects.reduce((acc, s) => acc + (s.total_students || 0), 0);
    const totalRecords = subjects.reduce((acc, s) => acc + (s.total_records || 0), 0);

    return (
      <div className="space-y-6">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">My Assigned Subjects</h1>
            <p className="text-sm text-slate-500">
              Subjects assigned to you by the Administrator. Subject assignments are managed by Admin.
            </p>
          </div>
          <Link
            to="/teacher/live-attendance"
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-sm font-semibold shadow-sm self-start sm:self-auto"
          >
            Start Live Attendance
          </Link>
        </div>

        {error && (
          <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-sm flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <StatCard
            title="Assigned Subjects"
            value={subjects.length}
            subtitle="Active courses handled"
            icon={BookOpen}
            accent="blue"
          />
          <StatCard
            title="Total Enrolled Seats"
            value={totalStudents}
            subtitle="Across assigned subjects"
            icon={Users}
            accent="emerald"
          />
          <StatCard
            title="Total Attendance Logs"
            value={totalRecords}
            subtitle="Recorded for your subjects"
            icon={GraduationCap}
            accent="amber"
          />
        </div>

        {loading ? (
          <div className="p-10 text-center text-sm text-slate-500 bg-white rounded-2xl border border-slate-200">
            Loading assigned subjects...
          </div>
        ) : filtered.length === 0 ? (
          <div className="p-10 text-center text-sm text-slate-500 bg-white rounded-2xl border border-slate-200">
            No assigned subjects found. Contact Administrator to assign subjects to your account.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {filtered.map((s) => (
              <div
                key={s.subject_id}
                className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-sm flex flex-col justify-between gap-4"
              >
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <div className="p-2.5 rounded-xl bg-blue-50 text-blue-600">
                      <BookOpen className="w-5 h-5" />
                    </div>
                    {s.subject_code && (
                      <span className="text-xs font-mono font-semibold px-2.5 py-1 rounded-full bg-slate-100 text-slate-700">
                        {s.subject_code}
                      </span>
                    )}
                  </div>
                  <h3 className="text-lg font-bold text-slate-900 mt-3">{s.subject_name}</h3>
                  <div className="grid grid-cols-3 gap-2 mt-4 text-center">
                    <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-100">
                      <p className="text-[11px] text-slate-500">Enrolled</p>
                      <p className="text-base font-bold text-slate-900">{s.total_students}</p>
                    </div>
                    <div className="p-2.5 rounded-xl bg-emerald-50/70 border border-emerald-100">
                      <p className="text-[11px] text-emerald-700">Present Today</p>
                      <p className="text-base font-bold text-emerald-700">{s.present_today}</p>
                    </div>
                    <div className="p-2.5 rounded-xl bg-blue-50/70 border border-blue-100">
                      <p className="text-[11px] text-blue-700">Rate Today</p>
                      <p className="text-base font-bold text-blue-700">{s.attendance_rate}%</p>
                    </div>
                  </div>
                </div>

                <div className="flex items-center justify-between pt-3 border-t border-slate-100 text-xs">
                  <span className="text-slate-500">{s.total_records} total records</span>
                  <Link
                    to={`/teacher/students?subjectId=${s.subject_id}`}
                    className="font-semibold text-blue-600 hover:text-blue-700"
                  >
                    Manage Students →
                  </Link>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    );
  }

  const activeCount = subjects.filter((s) => s.is_active).length;
  const totalStudentsLinked = subjects.reduce((acc, s) => acc + (s.student_count || 0), 0);

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Subject Management</h1>
          <p className="text-sm text-slate-500">
            Create, edit, activate/deactivate, or delete academic subjects assigned to teachers and students.
          </p>
        </div>
        <button
          type="button"
          onClick={openCreateModal}
          className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-sm font-semibold shadow-sm self-start sm:self-auto"
        >
          <Plus className="w-4 h-4" />
          Add New Subject
        </button>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <StatCard
          title="Total Subjects"
          value={subjects.length}
          subtitle={`${activeCount} active subjects`}
          icon={BookOpen}
          accent="blue"
        />
        <StatCard
          title="Active Enrollments"
          value={totalStudentsLinked}
          subtitle="Across all subjects"
          icon={Users}
          accent="emerald"
        />
        <StatCard
          title="Inactive Subjects"
          value={subjects.length - activeCount}
          subtitle="Archived / disabled"
          icon={Power}
          accent="amber"
        />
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

      <div className="bg-white rounded-2xl border border-slate-200/80 p-4 flex flex-col sm:flex-row gap-3 shadow-sm">
        <div className="relative flex-1">
          <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search subjects by name, code, or department..."
            className="w-full pl-10 pr-4 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
        </div>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="px-3.5 py-2 rounded-xl border border-slate-300 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-blue-500"
        >
          <option value="all">All Statuses</option>
          <option value="active">Active Only</option>
          <option value="inactive">Inactive Only</option>
        </select>
      </div>

      <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm overflow-hidden">
        {loading ? (
          <div className="p-10 text-center text-sm text-slate-500">Loading subjects...</div>
        ) : filtered.length === 0 ? (
          <div className="p-12 text-center space-y-3">
            <p className="text-sm text-slate-500">No subjects match your criteria.</p>
            <button
              type="button"
              onClick={openCreateModal}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-blue-600 text-white text-sm font-semibold hover:bg-blue-700"
            >
              <Plus className="w-4 h-4" />
              Create First Subject
            </button>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-5 py-3.5">Subject Name</th>
                  <th className="px-5 py-3.5">Code</th>
                  <th className="px-5 py-3.5">Semester</th>
                  <th className="px-5 py-3.5">Associated Sections</th>
                  <th className="px-5 py-3.5">Assigned Teachers</th>
                  <th className="px-5 py-3.5">Enrolled</th>
                  <th className="px-5 py-3.5">Status</th>
                  <th className="px-5 py-3.5 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filtered.map((s) => {
                  const displaySections =
                    s.associated_sections && s.associated_sections.length > 0
                      ? s.associated_sections
                      : s.sections || [];
                  const displaySem = s.semester || (s.semesters && s.semesters.length > 0 ? s.semesters.join(', ') : '');
                  return (
                  <tr key={s.id} className="hover:bg-slate-50/70">
                    <td className="px-5 py-3.5">
                      <div className="font-semibold text-slate-900">{s.name}</div>
                      {s.department && (
                        <div className="text-xs text-slate-500">{s.department}</div>
                      )}
                    </td>
                    <td className="px-5 py-3.5 font-mono text-xs text-slate-600">
                      {s.subject_code || '—'}
                    </td>
                    <td className="px-5 py-3.5 text-xs text-slate-700">
                      {displaySem ? `Sem ${displaySem}` : '—'}
                    </td>
                    <td className="px-5 py-3.5">
                      {displaySections.length > 0 ? (
                        <div className="flex flex-wrap gap-1">
                          {displaySections.map((sec) => (
                            <StatusBadge key={sec} variant="info">
                              {sec.toLowerCase() === 'other' ? 'Other' : `Sec ${sec}`}
                            </StatusBadge>
                          ))}
                        </div>
                      ) : (
                        <span className="text-xs text-slate-400">—</span>
                      )}
                    </td>
                    <td className="px-5 py-3.5">
                      {(s.assigned_teachers || []).length > 0 ? (
                        <div className="flex flex-wrap gap-1">
                          {s.assigned_teachers.map((t) => (
                            <span
                              key={t.teacher_pk}
                              className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium bg-blue-50 text-blue-800 border border-blue-200"
                            >
                              {t.full_name}
                              <button
                                type="button"
                                onClick={() => handleRemoveTeacherAssignment(s, t)}
                                title={`Remove ${t.full_name} from ${s.name}`}
                                className="p-0.5 rounded-full hover:bg-blue-200 text-blue-700"
                              >
                                <X className="w-3 h-3" />
                              </button>
                            </span>
                          ))}
                        </div>
                      ) : (
                        <span className="text-xs text-slate-400">Unassigned</span>
                      )}
                    </td>
                    <td className="px-5 py-3.5">
                      <button
                        type="button"
                        onClick={() => openEnrolledModal(s)}
                        className="inline-flex items-center gap-1 font-mono text-xs font-semibold text-blue-700 hover:text-blue-900 hover:underline"
                        title="View Enrolled Students"
                      >
                        <Users className="w-3.5 h-3.5" />
                        {s.student_count ?? 0}
                      </button>
                    </td>
                    <td className="px-5 py-3.5">
                      <StatusBadge variant={s.is_active ? 'success' : 'danger'}>
                        {s.is_active ? 'Active' : 'Inactive'}
                      </StatusBadge>
                    </td>
                    <td className="px-5 py-3.5">
                      <div className="flex items-center justify-end gap-1.5">
                        <button
                          type="button"
                          onClick={() => openEnrolledModal(s)}
                          title="View Enrolled Students"
                          className="p-1.5 rounded-lg text-slate-500 hover:text-blue-600 hover:bg-blue-50"
                        >
                          <Eye className="w-4 h-4" />
                        </button>
                        <button
                          type="button"
                          onClick={() => openTeacherModal(s)}
                          title="Assign / Remove Teachers"
                          className="p-1.5 rounded-lg text-slate-500 hover:text-blue-600 hover:bg-blue-50"
                        >
                          <UserPlus className="w-4 h-4" />
                        </button>
                        <button
                          type="button"
                          onClick={() => openEditModal(s)}
                          title="Edit Subject"
                          className="p-1.5 rounded-lg text-slate-500 hover:text-blue-600 hover:bg-slate-100"
                        >
                          <Edit3 className="w-4 h-4" />
                        </button>
                        <button
                          type="button"
                          onClick={() => handleToggleActive(s)}
                          title={s.is_active ? 'Deactivate Subject' : 'Activate Subject'}
                          className={`inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-semibold ${
                            s.is_active
                              ? 'bg-amber-50 text-amber-700 hover:bg-amber-100'
                              : 'bg-emerald-50 text-emerald-700 hover:bg-emerald-100'
                          }`}
                        >
                          <Power className="w-3.5 h-3.5" />
                          {s.is_active ? 'Deactivate' : 'Activate'}
                        </button>
                        <button
                          type="button"
                          onClick={() => openDeleteModal(s)}
                          title="Delete Subject"
                          className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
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

      {/* Add / Edit Subject Modal */}
      <Modal
        isOpen={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editingSubject ? 'Edit Subject' : 'Add New Subject'}
      >
        <form onSubmit={handleSave} className="space-y-4">
          {formError && (
            <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{formError}</span>
            </div>
          )}

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Subject Name *
            </label>
            <input
              type="text"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              placeholder="e.g., Data Structures"
              className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Subject Code (Optional)
              </label>
              <input
                type="text"
                value={form.subject_code}
                onChange={(e) => setForm({ ...form, subject_code: e.target.value })}
                placeholder="e.g., CS201"
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Semester (Optional)
              </label>
              <input
                type="text"
                maxLength={32}
                value={form.semester}
                onChange={(e) => setForm({ ...form, semester: e.target.value })}
                placeholder="e.g., 3"
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Department (Optional)
              </label>
              <input
                type="text"
                value={form.department}
                onChange={(e) => setForm({ ...form, department: e.target.value })}
                placeholder="e.g., Computer Science"
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1.5">
              Associated Sections (Optional)
            </label>
            {availableSections.length > 0 ? (
              <div className="flex flex-wrap gap-2 p-2.5 rounded-xl bg-slate-50 border border-slate-200">
                {availableSections.map((sec) => {
                  const checked = form.associated_sections.some(
                    (x) => x.toUpperCase() === sec.name.toUpperCase()
                  );
                  return (
                    <label
                      key={sec.id}
                      className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border text-xs cursor-pointer transition-colors ${
                        checked
                          ? 'bg-blue-50 border-blue-400 text-blue-800 font-semibold'
                          : 'bg-white border-slate-300 text-slate-700 hover:bg-slate-100'
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => toggleAssociatedSection(sec.name)}
                        className="rounded border-slate-300 text-blue-600 focus:ring-blue-500"
                      />
                      <span>
                        {sec.name.toLowerCase() === 'other' ? 'Other' : `Section ${sec.name}`}
                      </span>
                    </label>
                  );
                })}
              </div>
            ) : (
              <p className="text-xs text-slate-400">
                No active sections configured yet.
              </p>
            )}
          </div>

          <div className="flex justify-end gap-2.5 pt-2">
            <button
              type="button"
              onClick={() => setModalOpen(false)}
              className="px-4 py-2 rounded-xl border border-slate-300 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={saving}
              className="px-5 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 disabled:opacity-60 text-white text-sm font-semibold"
            >
              {saving ? 'Saving...' : editingSubject ? 'Update Subject' : 'Create Subject'}
            </button>
          </div>
        </form>
      </Modal>

      {/* Assign / Remove Teachers Modal */}
      <Modal
        isOpen={Boolean(teacherModalSubject)}
        onClose={() => setTeacherModalSubject(null)}
        title={
          teacherModalSubject
            ? `Manage Teachers — ${teacherModalSubject.name}`
            : 'Manage Teachers'
        }
      >
        {teacherModalSubject && (
          <form onSubmit={handleSaveSubjectTeachers} className="space-y-4">
            <p className="text-xs text-slate-600">
              Select one or more teachers to assign to{' '}
              <strong>{teacherModalSubject.name}</strong>. Unchecking a teacher removes the
              assignment while preserving all historical attendance records.
            </p>
            {teachers.length === 0 ? (
              <p className="text-xs text-slate-500 py-4 text-center">
                No teachers registered yet.
              </p>
            ) : (
              <div className="space-y-2 max-h-64 overflow-y-auto p-1">
                {teachers.map((t) => {
                  const checked = selectedTeacherPks.includes(t.id);
                  return (
                    <label
                      key={t.id}
                      className={`flex items-center justify-between gap-2 p-2.5 rounded-xl border text-xs cursor-pointer ${
                        checked
                          ? 'bg-blue-50 border-blue-300 text-blue-900 font-semibold'
                          : 'bg-white border-slate-200 text-slate-700 hover:bg-slate-50'
                      }`}
                    >
                      <div className="flex items-center gap-2.5">
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() => toggleTeacherPk(t.id)}
                          className="rounded border-slate-300 text-blue-600 focus:ring-blue-500"
                        />
                        <div>
                          <div>{t.full_name}</div>
                          <div className="text-[11px] font-mono text-slate-500">{t.teacher_id}</div>
                        </div>
                      </div>
                      <StatusBadge variant={t.is_active ? 'success' : 'danger'}>
                        {t.is_active ? 'Active' : 'Inactive'}
                      </StatusBadge>
                    </label>
                  );
                })}
              </div>
            )}

            <div className="flex justify-end gap-2.5 pt-2">
              <button
                type="button"
                onClick={() => setTeacherModalSubject(null)}
                className="px-4 py-2 rounded-xl border border-slate-300 text-sm font-medium text-slate-700 hover:bg-slate-50"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={savingTeachers}
                className="px-5 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 disabled:opacity-60 text-white text-sm font-semibold"
              >
                {savingTeachers ? 'Saving...' : 'Save Assignments'}
              </button>
            </div>
          </form>
        )}
      </Modal>

      {/* Delete Subject Confirmation Modal */}
      <Modal
        isOpen={Boolean(deleteModalSubject)}
        onClose={() => !deletingSubject && setDeleteModalSubject(null)}
        title="Confirm Subject Deletion"
      >
        {deleteModalSubject && (
          <div className="space-y-4">
            <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 flex items-start gap-2.5">
              <AlertTriangle className="w-5 h-5 text-rose-600 shrink-0 mt-0.5" />
              <div className="text-xs text-rose-900 space-y-1">
                <p className="font-bold text-sm">
                  Delete {deleteModalSubject.name}
                  {deleteModalSubject.subject_code ? ` (${deleteModalSubject.subject_code})` : ''}?
                </p>
                <p>
                  This will permanently remove the subject from the active Subjects list and block
                  any new attendance sessions for it.
                </p>
              </div>
            </div>

            <div className="space-y-2 text-xs">
              {(deleteModalSubject.teacher_count ?? 0) > 0 && (
                <div className="p-2.5 rounded-xl bg-amber-50 border border-amber-200 text-amber-900">
                  <strong>Assigned Teachers Warning:</strong> {deleteModalSubject.teacher_count}{' '}
                  teacher(s) are currently assigned. Their subject assignment will be removed, while
                  teacher accounts remain intact.
                </div>
              )}
              {(deleteModalSubject.student_count ?? 0) > 0 && (
                <div className="p-2.5 rounded-xl bg-amber-50 border border-amber-200 text-amber-900">
                  <strong>Enrolled Students Warning:</strong> {deleteModalSubject.student_count}{' '}
                  student(s) are currently enrolled. Subject enrollments will be removed, while
                  student accounts remain intact.
                </div>
              )}
              {(deleteModalSubject.attendance_count ?? 0) > 0 && (
                <div className="p-2.5 rounded-xl bg-blue-50 border border-blue-200 text-blue-900">
                  <strong>Historical Attendance Protected:</strong>{' '}
                  {deleteModalSubject.attendance_count} attendance record(s) exist. All historical
                  attendance records and reports will be safely preserved with archived subject
                  information.
                </div>
              )}
            </div>

            <div className="flex justify-end gap-2.5 pt-2">
              <button
                type="button"
                disabled={deletingSubject}
                onClick={() => setDeleteModalSubject(null)}
                className="px-4 py-2 rounded-xl border border-slate-300 text-sm font-medium text-slate-700 hover:bg-slate-50"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={deletingSubject}
                onClick={confirmDeleteSubject}
                className="inline-flex items-center gap-1.5 px-5 py-2 rounded-xl bg-rose-600 hover:bg-rose-700 disabled:opacity-60 text-white text-sm font-semibold"
              >
                <Trash2 className="w-4 h-4" />
                {deletingSubject ? 'Deleting...' : 'Delete Subject'}
              </button>
            </div>
          </div>
        )}
      </Modal>

      {/* View Enrolled Students Modal */}
      <Modal
        isOpen={Boolean(enrolledModalSubject)}
        onClose={() => setEnrolledModalSubject(null)}
        title={
          enrolledModalSubject
            ? `Enrolled Students — ${enrolledModalSubject.name}${
                enrolledModalSubject.subject_code
                  ? ` (${enrolledModalSubject.subject_code})`
                  : ''
              }`
            : 'Enrolled Students'
        }
      >
        {enrolledModalSubject && (
          <div className="space-y-4">
            {loadingEnrolled ? (
              <p className="text-sm text-slate-500 text-center py-6">
                Loading enrolled students...
              </p>
            ) : enrolledStudents.length === 0 ? (
              <p className="text-sm text-slate-500 text-center py-6">
                No active students enrolled in this subject yet.
              </p>
            ) : (
              <div className="max-h-72 overflow-y-auto divide-y divide-slate-100 border border-slate-200 rounded-xl">
                {enrolledStudents.map((st) => (
                  <div
                    key={st.id}
                    className="p-3 flex items-center justify-between gap-3 text-xs hover:bg-slate-50"
                  >
                    <div>
                      <p className="font-semibold text-slate-900">
                        {st.full_name}{' '}
                        <span className="font-mono text-slate-500">({st.student_id})</span>
                      </p>
                      <p className="text-slate-500 mt-0.5">
                        {st.department} • Sem {st.semester} •{' '}
                        {(st.section || 'A').toLowerCase() === 'other'
                          ? 'Other'
                          : `Sec ${st.section || 'A'}`}
                      </p>
                    </div>
                    <StatusBadge variant={st.face_samples_count > 0 ? 'success' : 'warning'}>
                      {st.face_samples_count} sample(s)
                    </StatusBadge>
                  </div>
                ))}
              </div>
            )}

            <div className="flex justify-end pt-1">
              <button
                type="button"
                onClick={() => setEnrolledModalSubject(null)}
                className="px-4 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-sm font-semibold"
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
