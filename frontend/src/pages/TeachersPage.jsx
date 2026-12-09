import React, { useEffect, useState } from 'react';
import {
  AlertCircle,
  BookOpen,
  Check,
  CheckCircle2,
  ClipboardCheck,
  Copy,
  Edit3,
  Eye,
  GraduationCap,
  KeyRound,
  Plus,
  Power,
  RefreshCw,
  Search,
  ShieldAlert,
  Trash2,
  UserCheck,
  UserPlus,
  UserX,
  X,
} from 'lucide-react';
import { api } from '../api/client';
import Modal from '../components/Modal';
import StatCard from '../components/StatCard';
import StatusBadge from '../components/StatusBadge';

const EMPTY_FORM = {
  teacher_id: '',
  full_name: '',
  email: '',
  temporary_password: '',
  subject_ids: [],
  new_subject_name: '',
  new_subject_code: '',
};

export default function TeachersPage() {
  const [activeTab, setActiveTab] = useState('directory'); // 'directory' | 'audit'
  const [teachers, setTeachers] = useState([]);
  const [subjects, setSubjects] = useState([]);
  const [auditLogs, setAuditLogs] = useState([]);
  const [auditLoading, setAuditLoading] = useState(false);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all'); // 'all' | 'active' | 'inactive'
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [feedback, setFeedback] = useState('');

  // Create / Edit modal
  const [modalOpen, setModalOpen] = useState(false);
  const [editingTeacher, setEditingTeacher] = useState(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [formError, setFormError] = useState('');
  const [saving, setSaving] = useState(false);

  // View modal
  const [viewingTeacher, setViewingTeacher] = useState(null);

  // One-time Temporary Credentials modal
  const [credentialModal, setCredentialModal] = useState(null);
  const [copiedField, setCopiedField] = useState('');

  const loadReferenceData = async () => {
    try {
      const subjRes = await api.listSubjects(false);
      setSubjects(subjRes.items || []);
    } catch {
      // keep defaults
    }
  };

  const loadAuditLogs = async () => {
    setAuditLoading(true);
    try {
      const res = await api.getTeacherAuditLogs({ limit: 100 });
      setAuditLogs(res.items || []);
    } catch {
      // ignore
    } finally {
      setAuditLoading(false);
    }
  };

  const loadTeachers = async () => {
    setLoading(true);
    setError('');
    try {
      const params = { search };
      if (statusFilter === 'active') params.is_active = 'true';
      if (statusFilter === 'inactive') params.is_active = 'false';
      const res = await api.listTeachers(params);
      setTeachers(res.items || []);
    } catch (err) {
      setError(err.message || 'Failed to load teachers.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadReferenceData();
    loadAuditLogs();
  }, []);

  useEffect(() => {
    loadTeachers();
  }, [search, statusFilter]);

  const openCreateModal = async () => {
    setEditingTeacher(null);
    setFormError('');
    let nextId = 'TCH-0001';
    let tempPass = '';
    try {
      const res = await api.getNextTeacherId();
      if (res?.next_teacher_id) nextId = res.next_teacher_id;
      if (res?.suggested_temporary_password) tempPass = res.suggested_temporary_password;
    } catch {
      // fallback preview
    }
    setForm({
      ...EMPTY_FORM,
      teacher_id: nextId,
      temporary_password: tempPass,
      subject_ids: [],
    });
    setModalOpen(true);
  };

  const regenerateTempPassword = async () => {
    try {
      const res = await api.getNextTeacherId();
      if (res?.suggested_temporary_password) {
        setForm((prev) => ({ ...prev, temporary_password: res.suggested_temporary_password }));
      }
    } catch {
      // ignore
    }
  };

  const openEditModal = (teacher) => {
    setEditingTeacher(teacher);
    setFormError('');
    const assignedIds =
      teacher.assigned_subjects && teacher.assigned_subjects.length > 0
        ? teacher.assigned_subjects.map((a) => a.subject_id)
        : teacher.assignment?.subject_id
        ? [teacher.assignment.subject_id]
        : [];
    setForm({
      teacher_id: teacher.teacher_id,
      full_name: teacher.full_name,
      email: teacher.email,
      temporary_password: '',
      subject_ids: assignedIds,
      new_subject_name: '',
      new_subject_code: '',
    });
    setModalOpen(true);
  };

  const toggleSubjectId = (subjectId) => {
    setForm((prev) => {
      const exists = prev.subject_ids.includes(subjectId);
      return {
        ...prev,
        subject_ids: exists
          ? prev.subject_ids.filter((id) => id !== subjectId)
          : [...prev.subject_ids, subjectId],
      };
    });
  };

  const handleQuickAddSubject = async () => {
    const cleanName = form.new_subject_name.trim();
    if (cleanName.length < 2) {
      setFormError('New subject name must be at least 2 characters.');
      return;
    }
    setFormError('');
    try {
      const created = await api.createSubject({
        name: cleanName,
        subject_code: form.new_subject_code.trim() || null,
      });
      await loadReferenceData();
      setForm((prev) => ({
        ...prev,
        subject_ids: prev.subject_ids.includes(created.id)
          ? prev.subject_ids
          : [...prev.subject_ids, created.id],
        new_subject_name: '',
        new_subject_code: '',
      }));
    } catch (err) {
      setFormError(err.message || 'Failed to add subject.');
    }
  };

  const validateForm = () => {
    if (form.full_name.trim().length < 2) return 'Teacher full name must be at least 2 characters.';
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.email.trim())) {
      return 'Please enter a valid email address.';
    }
    if (!editingTeacher && form.temporary_password.trim().length < 8) {
      return 'Temporary password must be at least 8 characters.';
    }
    return '';
  };

  const handleSave = async (e) => {
    e.preventDefault();
    const validationErr = validateForm();
    if (validationErr) {
      setFormError(validationErr);
      return;
    }

    setSaving(true);
    setFormError('');
    const subjectPayload = {
      subject_ids: form.subject_ids,
    };

    try {
      if (editingTeacher) {
        await api.updateTeacher(editingTeacher.id, {
          full_name: form.full_name.trim(),
          email: form.email.trim(),
          ...subjectPayload,
        });
        setFeedback(`Updated teacher ${form.full_name} (${editingTeacher.teacher_id}).`);
        setModalOpen(false);
      } else {
        const res = await api.createTeacher({
          full_name: form.full_name.trim(),
          email: form.email.trim(),
          temporary_password: form.temporary_password.trim() || undefined,
          ...subjectPayload,
        });
        setModalOpen(false);
        const subjNames = (res.teacher.assigned_subjects || []).map((s) => s.subject_name).join(', ');
        setCredentialModal({
          title: 'Teacher Account Created',
          teacher_id: res.teacher.teacher_id,
          full_name: res.teacher.full_name,
          email: res.teacher.email,
          subject_name: subjNames || res.teacher.assignment?.subject_name,
          temporary_password: res.temporary_password,
        });
        setFeedback(res.message);
      }
      await Promise.all([loadTeachers(), loadReferenceData(), loadAuditLogs()]);
    } catch (err) {
      setFormError(err.message || 'Failed to save teacher account.');
    } finally {
      setSaving(false);
    }
  };

  const handleRemoveSubjectFromTeacher = async (teacher, sub) => {
    if (
      !window.confirm(
        `Remove subject "${sub.subject_name}" from ${teacher.full_name} (${teacher.teacher_id})? Historical attendance records will remain intact.`
      )
    ) {
      return;
    }
    setError('');
    try {
      await api.removeTeacherFromSubject(sub.subject_id, teacher.id);
      setFeedback(`Removed "${sub.subject_name}" from ${teacher.full_name}.`);
      await Promise.all([loadTeachers(), loadReferenceData(), loadAuditLogs()]);
    } catch (err) {
      setError(err.message || 'Failed to remove subject assignment.');
    }
  };

  const handleToggleActive = async (teacher) => {
    const actionLabel = teacher.is_active ? 'deactivate' : 'reactivate';
    if (
      !window.confirm(
        `Are you sure you want to ${actionLabel} ${teacher.full_name} (${teacher.teacher_id})?${
          teacher.is_active ? ' Deactivated teachers cannot log in.' : ''
        }`
      )
    ) {
      return;
    }
    setError('');
    try {
      if (teacher.is_active) {
        await api.deactivateTeacher(teacher.id);
        setFeedback(`Deactivated teacher ${teacher.full_name}. Login access is now blocked.`);
      } else {
        await api.activateTeacher(teacher.id);
        setFeedback(`Reactivated teacher ${teacher.full_name}.`);
      }
      await Promise.all([loadTeachers(), loadAuditLogs()]);
    } catch (err) {
      setError(err.message || `Failed to ${actionLabel} teacher.`);
    }
  };

  const handleResetPassword = async (teacher) => {
    if (
      !window.confirm(
        `Reset password for ${teacher.full_name} (${teacher.teacher_id})? A new temporary password will be generated and required to change on next login.`
      )
    ) {
      return;
    }
    setError('');
    try {
      const res = await api.resetTeacherPassword(teacher.id);
      const subjNames = (teacher.assigned_subjects || []).map((s) => s.subject_name).join(', ');
      setCredentialModal({
        title: 'Teacher Password Reset',
        teacher_id: res.teacher_id,
        full_name: res.full_name,
        email: res.email,
        subject_name: subjNames || teacher.assignment?.subject_name,
        temporary_password: res.temporary_password,
      });
      setFeedback(res.message);
      await Promise.all([loadTeachers(), loadAuditLogs()]);
    } catch (err) {
      setError(err.message || 'Failed to reset teacher password.');
    }
  };

  const handleDeleteTeacher = async (teacher) => {
    if (
      !window.confirm(
        `Permanently delete teacher ${teacher.full_name} (${teacher.teacher_id})? Past attendance records will be preserved safely without teacher linkage.`
      )
    ) {
      return;
    }
    setError('');
    try {
      const res = await api.deleteTeacher(teacher.id);
      setFeedback(res?.message || `Deleted teacher ${teacher.full_name}.`);
      await Promise.all([loadTeachers(), loadAuditLogs()]);
    } catch (err) {
      setError(err.message || 'Failed to delete teacher.');
    }
  };

  const copyText = (key, text) => {
    navigator.clipboard?.writeText(text);
    setCopiedField(key);
    setTimeout(() => setCopiedField(''), 1800);
  };

  const activeCount = teachers.filter((t) => t.is_active).length;
  const inactiveCount = teachers.filter((t) => !t.is_active).length;
  const activeSubjectsList = subjects.filter((s) => s.is_active);

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Teacher Management</h1>
          <p className="text-sm text-slate-500">
            Admin-controlled teacher registration, multi-subject assignment, and account lifecycle.
          </p>
        </div>
        <button
          type="button"
          onClick={openCreateModal}
          className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-sm font-semibold shadow-sm self-start sm:self-auto"
        >
          <UserPlus className="w-4 h-4" />
          Add New Teacher
        </button>
      </div>

      {/* KPI Strip */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          title="Total Teachers"
          value={teachers.length}
          subtitle="Admin-registered faculty"
          icon={GraduationCap}
          accent="blue"
        />
        <StatCard
          title="Active Accounts"
          value={activeCount}
          subtitle="Authorized to sign in"
          icon={UserCheck}
          accent="emerald"
        />
        <StatCard
          title="Deactivated"
          value={inactiveCount}
          subtitle="Login access blocked"
          icon={UserX}
          accent="rose"
        />
        <StatCard
          title="Active Subjects"
          value={activeSubjectsList.length}
          subtitle="Multi-subject assignment supported"
          icon={BookOpen}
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

      {/* Tabs: Directory vs Teacher Activity Audit Logs */}
      <div className="flex items-center justify-between gap-2 border-b border-slate-200 pb-2.5">
        <div className="flex items-center gap-2">
        <button
          type="button"
          onClick={() => setActiveTab('directory')}
          className={`inline-flex items-center gap-2 px-4 py-2 rounded-xl text-sm font-semibold transition-colors ${
            activeTab === 'directory'
              ? 'bg-blue-600 text-white shadow-sm'
              : 'text-slate-600 hover:bg-slate-100'
          }`}
        >
          <GraduationCap className="w-4 h-4" />
          Teachers Directory ({teachers.length})
        </button>
        <button
          type="button"
          onClick={() => {
            setActiveTab('audit');
            loadAuditLogs();
          }}
          className={`inline-flex items-center gap-2 px-4 py-2 rounded-xl text-sm font-semibold transition-colors ${
            activeTab === 'audit'
              ? 'bg-blue-600 text-white shadow-sm'
              : 'text-slate-600 hover:bg-slate-100'
          }`}
        >
          <ClipboardCheck className="w-4 h-4" />
          Audit Logs ({auditLogs.length})
        </button>
        </div>
      </div>

      {activeTab === 'audit' ? (
        <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm overflow-hidden">
          <div className="px-5 py-4 border-b border-slate-100 flex items-center justify-between">
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                Teacher &amp; Admin Action Audit Trail
              </h2>
              <p className="text-xs text-slate-500">
                Track student additions, edits, removals, biometric enrollments, and sessions.
              </p>
            </div>
            <button
              type="button"
              onClick={loadAuditLogs}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-slate-300 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${auditLoading ? 'animate-spin' : ''}`} />
              Refresh
            </button>
          </div>
          {auditLoading && auditLogs.length === 0 ? (
            <div className="p-10 text-center text-sm text-slate-500">Loading audit logs...</div>
          ) : auditLogs.length === 0 ? (
            <div className="p-10 text-center text-sm text-slate-500">
              No teacher or administrative actions recorded yet.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm text-left">
                <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                  <tr>
                    <th className="px-5 py-3">Timestamp</th>
                    <th className="px-5 py-3">Actor</th>
                    <th className="px-5 py-3">Action</th>
                    <th className="px-5 py-3">Target</th>
                    <th className="px-5 py-3">Details</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {auditLogs.map((log) => (
                    <tr key={log.id} className="hover:bg-slate-50/70">
                      <td className="px-5 py-3 text-xs text-slate-500 whitespace-nowrap">
                        {new Date(log.timestamp).toLocaleString()}
                      </td>
                      <td className="px-5 py-3">
                        <StatusBadge variant={log.actor_role === 'admin' ? 'info' : 'neutral'}>
                          {log.actor_role.toUpperCase()} • {log.actor_id}
                        </StatusBadge>
                      </td>
                      <td className="px-5 py-3 font-mono text-xs font-semibold text-slate-800">
                        {log.action}
                      </td>
                      <td className="px-5 py-3 text-xs text-slate-700">
                        {log.target_type}: <span className="font-mono">{log.target_id || '—'}</span>
                      </td>
                      <td className="px-5 py-3 text-xs text-slate-600">{log.details || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      ) : (
        <>
          {/* Search & Filter */}
          <div className="bg-white rounded-2xl border border-slate-200/80 p-4 flex flex-col sm:flex-row gap-3 shadow-sm">
            <div className="relative flex-1">
              <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search by Teacher ID, name, or email..."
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
              <option value="inactive">Deactivated Only</option>
            </select>
          </div>

          {/* Teachers Table */}
          <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm overflow-hidden">
            {loading ? (
              <div className="p-10 text-center text-sm text-slate-500">Loading teachers...</div>
            ) : teachers.length === 0 ? (
              <div className="p-12 text-center space-y-3">
                <p className="text-sm text-slate-500">No teacher accounts found.</p>
                <button
                  type="button"
                  onClick={openCreateModal}
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-blue-600 text-white text-sm font-semibold hover:bg-blue-700"
                >
                  <Plus className="w-4 h-4" />
                  Register First Teacher
                </button>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm text-left">
                  <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                    <tr>
                      <th className="px-5 py-3.5">Teacher ID</th>
                      <th className="px-5 py-3.5">Teacher &amp; Email</th>
                      <th className="px-5 py-3.5">Assigned Subjects</th>
                      <th className="px-5 py-3.5">Account Status</th>
                      <th className="px-5 py-3.5 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {teachers.map((t) => (
                      <tr key={t.id} className="hover:bg-slate-50/70">
                        <td className="px-5 py-3.5 font-mono font-semibold text-slate-800">
                          {t.teacher_id}
                        </td>
                        <td className="px-5 py-3.5">
                          <div className="font-medium text-slate-900">{t.full_name}</div>
                          <div className="text-xs text-slate-500">{t.email}</div>
                        </td>
                        <td className="px-5 py-3.5">
                          {(t.assigned_subjects && t.assigned_subjects.length > 0) ? (
                            <div className="flex flex-wrap gap-1">
                              {t.assigned_subjects.map((sub) => (
                                <span
                                  key={sub.subject_id}
                                  className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium bg-blue-50 text-blue-700 border border-blue-200"
                                >
                                  <BookOpen className="w-3 h-3" />
                                  {sub.subject_name}
                                  <button
                                    type="button"
                                    onClick={() => handleRemoveSubjectFromTeacher(t, sub)}
                                    title={`Remove ${sub.subject_name} from ${t.full_name}`}
                                    className="p-0.5 rounded-full hover:bg-blue-200 text-blue-700"
                                  >
                                    <X className="w-3 h-3" />
                                  </button>
                                </span>
                              ))}
                            </div>
                          ) : t.assignment ? (
                            <StatusBadge variant="info">
                              <BookOpen className="w-3 h-3" />
                              {t.assignment.subject_name}
                            </StatusBadge>
                          ) : (
                            <StatusBadge variant="warning">Unassigned</StatusBadge>
                          )}
                        </td>
                        <td className="px-5 py-3.5">
                          <div className="flex flex-col gap-1 items-start">
                            <StatusBadge variant={t.is_active ? 'success' : 'danger'}>
                              {t.is_active ? 'Active' : 'Deactivated'}
                            </StatusBadge>
                            {t.must_change_password && (
                              <span className="text-[11px] text-amber-700 font-medium">
                                Temp password pending
                              </span>
                            )}
                          </div>
                        </td>
                        <td className="px-5 py-3.5">
                          <div className="flex items-center justify-end gap-1.5">
                            <button
                              type="button"
                              onClick={() => setViewingTeacher(t)}
                              title="View Teacher"
                              className="p-1.5 rounded-lg text-slate-500 hover:text-blue-600 hover:bg-slate-100"
                            >
                              <Eye className="w-4 h-4" />
                            </button>
                            <button
                              type="button"
                              onClick={() => openEditModal(t)}
                              title="Edit Teacher & Subject"
                              className="p-1.5 rounded-lg text-slate-500 hover:text-blue-600 hover:bg-slate-100"
                            >
                              <Edit3 className="w-4 h-4" />
                            </button>
                            <button
                              type="button"
                              onClick={() => handleResetPassword(t)}
                              title="Reset Temporary Password"
                              className="p-1.5 rounded-lg text-slate-500 hover:text-amber-600 hover:bg-amber-50"
                            >
                              <KeyRound className="w-4 h-4" />
                            </button>
                            <button
                              type="button"
                              onClick={() => handleToggleActive(t)}
                              title={t.is_active ? 'Deactivate Teacher' : 'Reactivate Teacher'}
                              className={`inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-semibold ${
                                t.is_active
                                  ? 'bg-rose-50 text-rose-700 hover:bg-rose-100'
                                  : 'bg-emerald-50 text-emerald-700 hover:bg-emerald-100'
                              }`}
                            >
                              <Power className="w-3.5 h-3.5" />
                              {t.is_active ? 'Deactivate' : 'Activate'}
                            </button>
                            <button
                              type="button"
                              onClick={() => handleDeleteTeacher(t)}
                              title="Delete Teacher Account"
                              className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50"
                            >
                              <Trash2 className="w-4 h-4" />
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      )}

      {/* Add / Edit Teacher Modal */}
      <Modal
        isOpen={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editingTeacher ? 'Edit Teacher & Assignment' : 'Register New Teacher'}
      >
        <form onSubmit={handleSave} className="space-y-4">
          {formError && (
            <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{formError}</span>
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Unique Teacher ID (Auto-Generated)
              </label>
              <input
                type="text"
                value={form.teacher_id}
                disabled
                className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-slate-100 font-mono text-sm text-slate-700"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Teacher Name *
              </label>
              <input
                type="text"
                value={form.full_name}
                onChange={(e) => setForm({ ...form, full_name: e.target.value })}
                placeholder="e.g., Dr. Priya Nair"
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            </div>

            <div className="sm:col-span-2">
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Email Address *
              </label>
              <input
                type="email"
                value={form.email}
                onChange={(e) => setForm({ ...form, email: e.target.value })}
                placeholder="priya.nair@university.edu"
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            </div>

            {!editingTeacher && (
              <div className="sm:col-span-2">
                <div className="flex items-center justify-between mb-1">
                  <label className="block text-xs font-semibold text-slate-700">
                    Temporary Password (Required Change on First Login) *
                  </label>
                  <button
                    type="button"
                    onClick={regenerateTempPassword}
                    className="inline-flex items-center gap-1 text-[11px] font-semibold text-blue-600 hover:underline"
                  >
                    <RefreshCw className="w-3 h-3" />
                    Regenerate
                  </button>
                </div>
                <input
                  type="text"
                  value={form.temporary_password}
                  onChange={(e) => setForm({ ...form, temporary_password: e.target.value })}
                  placeholder="Auto-generated secure temporary password"
                  className="w-full px-3 py-2 rounded-xl border border-slate-300 font-mono text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                />
              </div>
            )}

            <div className="sm:col-span-2 p-3.5 rounded-xl bg-slate-50 border border-slate-200 space-y-3">
              <div className="flex items-center justify-between">
                <label className="text-xs font-semibold text-slate-800">
                  Assigned Subjects (Select one or more — Admin controlled)
                </label>
                <span className="text-[11px] font-mono text-slate-500">
                  {form.subject_ids.length} selected
                </span>
              </div>

              {activeSubjectsList.length > 0 ? (
                <div className="flex flex-wrap gap-2 max-h-40 overflow-y-auto p-1">
                  {activeSubjectsList.map((s) => {
                    const checked = form.subject_ids.includes(s.id);
                    return (
                      <label
                        key={s.id}
                        className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border text-xs cursor-pointer transition-colors ${
                          checked
                            ? 'bg-blue-50 border-blue-400 text-blue-800 font-semibold'
                            : 'bg-white border-slate-300 text-slate-700 hover:bg-slate-100'
                        }`}
                      >
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() => toggleSubjectId(s.id)}
                          className="rounded border-slate-300 text-blue-600 focus:ring-blue-500"
                        />
                        <span>
                          {s.name}
                          {s.subject_code ? ` (${s.subject_code})` : ''}
                        </span>
                      </label>
                    );
                  })}
                </div>
              ) : (
                <p className="text-xs text-slate-500">
                  No active subjects yet. Create a subject below to assign it.
                </p>
              )}

              <div className="pt-2 border-t border-slate-200">
                <p className="text-[11px] font-semibold text-slate-600 mb-1.5">
                  Need another subject? Quick-create &amp; select:
                </p>
                <div className="grid grid-cols-1 sm:grid-cols-4 gap-2">
                  <input
                    type="text"
                    value={form.new_subject_name}
                    onChange={(e) => setForm({ ...form, new_subject_name: e.target.value })}
                    placeholder="Subject name (e.g. C++)"
                    className="sm:col-span-2 px-3 py-1.5 rounded-xl border border-slate-300 text-xs bg-white focus:outline-none focus:ring-2 focus:ring-blue-500"
                  />
                  <input
                    type="text"
                    value={form.new_subject_code}
                    onChange={(e) => setForm({ ...form, new_subject_code: e.target.value })}
                    placeholder="Code (CS102)"
                    className="px-3 py-1.5 rounded-xl border border-slate-300 text-xs bg-white focus:outline-none focus:ring-2 focus:ring-blue-500"
                  />
                  <button
                    type="button"
                    onClick={handleQuickAddSubject}
                    className="inline-flex items-center justify-center gap-1 px-3 py-1.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold"
                  >
                    <Plus className="w-3.5 h-3.5" />
                    Add
                  </button>
                </div>
              </div>
            </div>
          </div>

          {!editingTeacher && (
            <div className="p-3 rounded-xl bg-blue-50 border border-blue-200 text-xs text-blue-900">
              A secure temporary password will be automatically generated and hashed before saving.
              The teacher will be required to change it on first login.
            </div>
          )}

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
              {saving ? 'Saving...' : editingTeacher ? 'Update Teacher' : 'Register Teacher'}
            </button>
          </div>
        </form>
      </Modal>

      {/* View Teacher Modal */}
      <Modal
        isOpen={Boolean(viewingTeacher)}
        onClose={() => setViewingTeacher(null)}
        title="Teacher Account Details"
      >
        {viewingTeacher && (
          <div className="space-y-4">
            <div className="flex items-center justify-between p-4 rounded-2xl bg-slate-50 border border-slate-200">
              <div>
                <h3 className="text-lg font-bold text-slate-900">{viewingTeacher.full_name}</h3>
                <p className="text-xs font-mono text-slate-500">{viewingTeacher.teacher_id}</p>
              </div>
              <StatusBadge variant={viewingTeacher.is_active ? 'success' : 'danger'}>
                {viewingTeacher.is_active ? 'Active' : 'Deactivated'}
              </StatusBadge>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-sm">
              <div className="p-3 rounded-xl border border-slate-200">
                <p className="text-xs text-slate-500">Email</p>
                <p className="font-medium text-slate-900 mt-0.5 break-all">
                  {viewingTeacher.email}
                </p>
              </div>
              <div className="p-3 rounded-xl border border-slate-200">
                <p className="text-xs text-slate-500">Assigned Subjects</p>
                <div className="flex flex-wrap gap-1 mt-1">
                  {viewingTeacher.assigned_subjects && viewingTeacher.assigned_subjects.length > 0 ? (
                    viewingTeacher.assigned_subjects.map((sub) => (
                      <StatusBadge key={sub.subject_id} variant="info">
                        {sub.subject_name}
                      </StatusBadge>
                    ))
                  ) : (
                    <span className="font-semibold text-blue-700">
                      {viewingTeacher.assignment?.subject_name || 'Unassigned'}
                    </span>
                  )}
                </div>
              </div>
              <div className="p-3 rounded-xl border border-slate-200 sm:col-span-2">
                <p className="text-xs text-slate-500">Password Status</p>
                <p className="font-medium text-slate-900 mt-0.5">
                  {viewingTeacher.must_change_password
                    ? 'Temporary password active (must change on first login)'
                    : 'Personal password set by teacher'}
                </p>
              </div>
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => {
                  const target = viewingTeacher;
                  setViewingTeacher(null);
                  openEditModal(target);
                }}
                className="px-4 py-2 rounded-xl border border-slate-300 text-sm font-medium text-slate-700 hover:bg-slate-50"
              >
                Edit Teacher
              </button>
              <button
                type="button"
                onClick={() => setViewingTeacher(null)}
                className="px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-sm font-semibold"
              >
                Close
              </button>
            </div>
          </div>
        )}
      </Modal>

      {/* One-Time Temporary Password Credential Modal */}
      <Modal
        isOpen={Boolean(credentialModal)}
        onClose={() => setCredentialModal(null)}
        title={credentialModal?.title || 'Temporary Login Credentials'}
      >
        {credentialModal && (
          <div className="space-y-4">
            <div className="p-3.5 rounded-xl bg-amber-50 border border-amber-200 text-amber-900 text-xs flex items-start gap-2.5">
              <ShieldAlert className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
              <span>
                Copy and share these credentials securely with{' '}
                <strong>{credentialModal.full_name}</strong>. For security, the temporary password
                cannot be viewed again after closing this window, and must be changed on first
                login.
              </span>
            </div>

            <div className="space-y-2.5 text-sm">
              <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 flex items-center justify-between gap-2">
                <div>
                  <p className="text-xs text-slate-500">Teacher ID</p>
                  <p className="font-mono font-bold text-slate-900">{credentialModal.teacher_id}</p>
                </div>
                <button
                  type="button"
                  onClick={() => copyText('tid', credentialModal.teacher_id)}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-white border border-slate-300 text-xs font-semibold text-slate-700 hover:bg-slate-100"
                >
                  {copiedField === 'tid' ? (
                    <Check className="w-3.5 h-3.5 text-emerald-600" />
                  ) : (
                    <Copy className="w-3.5 h-3.5" />
                  )}
                  {copiedField === 'tid' ? 'Copied' : 'Copy'}
                </button>
              </div>

              <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 flex items-center justify-between gap-2">
                <div>
                  <p className="text-xs text-slate-500">Email</p>
                  <p className="font-medium text-slate-900">{credentialModal.email}</p>
                </div>
                <button
                  type="button"
                  onClick={() => copyText('email', credentialModal.email)}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-white border border-slate-300 text-xs font-semibold text-slate-700 hover:bg-slate-100"
                >
                  {copiedField === 'email' ? (
                    <Check className="w-3.5 h-3.5 text-emerald-600" />
                  ) : (
                    <Copy className="w-3.5 h-3.5" />
                  )}
                  {copiedField === 'email' ? 'Copied' : 'Copy'}
                </button>
              </div>

              <div className="p-3 rounded-xl bg-blue-50 border border-blue-200 flex items-center justify-between gap-2">
                <div>
                  <p className="text-xs text-blue-700 font-semibold">Temporary Password</p>
                  <p className="font-mono font-bold text-blue-950 text-base">
                    {credentialModal.temporary_password}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => copyText('pw', credentialModal.temporary_password)}
                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-blue-600 text-white text-xs font-semibold hover:bg-blue-700"
                >
                  {copiedField === 'pw' ? (
                    <Check className="w-3.5 h-3.5" />
                  ) : (
                    <Copy className="w-3.5 h-3.5" />
                  )}
                  {copiedField === 'pw' ? 'Copied' : 'Copy Password'}
                </button>
              </div>

              {credentialModal.subject_name && (
                <p className="text-xs text-slate-600 px-1">
                  Assigned Subject: <strong>{credentialModal.subject_name}</strong>
                </p>
              )}
            </div>

            <div className="flex justify-end pt-2">
              <button
                type="button"
                onClick={() => setCredentialModal(null)}
                className="px-5 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-sm font-semibold"
              >
                Done
              </button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
