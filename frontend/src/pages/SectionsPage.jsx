import React, { useEffect, useState } from 'react';
import {
  AlertCircle,
  ArrowRightLeft,
  CheckCircle2,
  Edit3,
  Layers,
  Plus,
  Power,
  Trash2,
  Users,
} from 'lucide-react';
import { api } from '../api/client';
import { useAuth } from '../context/AuthContext';
import Modal from '../components/Modal';
import StatCard from '../components/StatCard';
import StatusBadge from '../components/StatusBadge';

export default function SectionsPage() {
  const { isTeacher } = useAuth();
  const [sections, setSections] = useState([]);
  const [students, setStudents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [feedback, setFeedback] = useState('');

  // Admin Create/Edit Modal
  const [modalOpen, setModalOpen] = useState(false);
  const [editingSection, setEditingSection] = useState(null);
  const [form, setForm] = useState({ name: '', description: '' });
  const [formError, setFormError] = useState('');
  const [saving, setSaving] = useState(false);

  // 4-step Student Section Assignment state:
  // Step 1: Current Section -> Step 2: Student -> Step 3: Target Section -> Step 4: Assign
  const [currentSection, setCurrentSection] = useState('');
  const [sectionStudents, setSectionStudents] = useState([]);
  const [loadingSectionStudents, setLoadingSectionStudents] = useState(false);
  const [assignStudentPk, setAssignStudentPk] = useState('');
  const [targetSection, setTargetSection] = useState('');
  const [assigning, setAssigning] = useState(false);

  const loadData = async () => {
    setLoading(true);
    setError('');
    try {
      const secRes = await api.listSections(isTeacher, false);
      const secItems = secRes.items || [];
      setSections(secItems);
      if (currentSection) {
        const stuRes = await api.listStudents({ section: currentSection, is_active: true });
        setSectionStudents(stuRes.items || []);
      }
    } catch (err) {
      setError(err.message || 'Failed to load sections.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [isTeacher]);

  const handleCurrentSectionChange = async (nextSec) => {
    setCurrentSection(nextSec);
    setAssignStudentPk('');
    setTargetSection('');
    setError('');
    if (!nextSec) {
      setSectionStudents([]);
      return;
    }
    setLoadingSectionStudents(true);
    try {
      const stuRes = await api.listStudents({ section: nextSec, is_active: true });
      setSectionStudents(stuRes.items || []);
    } catch (err) {
      setError(err.message || 'Failed to load students in the selected section.');
      setSectionStudents([]);
    } finally {
      setLoadingSectionStudents(false);
    }
  };

  const handleStudentChange = (nextStudentPk) => {
    setAssignStudentPk(nextStudentPk);
    setTargetSection('');
  };

  const openCreateModal = () => {
    setEditingSection(null);
    setForm({ name: '', description: '' });
    setFormError('');
    setModalOpen(true);
  };

  const openEditModal = (sec) => {
    setEditingSection(sec);
    setForm({ name: sec.name || '', description: sec.description || '' });
    setFormError('');
    setModalOpen(true);
  };

  const handleSave = async (e) => {
    e.preventDefault();
    if (!form.name.trim()) {
      setFormError('Section name is required.');
      return;
    }
    setSaving(true);
    setFormError('');
    try {
      const payload = {
        name: form.name.trim(),
        description: form.description.trim() || null,
      };
      if (editingSection) {
        await api.updateSection(editingSection.id, payload);
        setFeedback(
          `Updated section "${payload.name}" (any existing student and attendance references were synchronized).`
        );
      } else {
        await api.createSection(payload);
        setFeedback(`Created section "${payload.name}".`);
      }
      setModalOpen(false);
      await loadData();
    } catch (err) {
      setFormError(err.message || 'Failed to save section.');
    } finally {
      setSaving(false);
    }
  };

  const handleToggleActive = async (sec) => {
    const actionLabel = sec.is_active ? 'deactivate' : 'activate';
    if (!window.confirm(`Are you sure you want to ${actionLabel} section "${sec.name}"?`)) {
      return;
    }
    setError('');
    try {
      await api.updateSection(sec.id, { is_active: !sec.is_active });
      setFeedback(
        sec.is_active ? `Deactivated section "${sec.name}".` : `Activated section "${sec.name}".`
      );
      await loadData();
    } catch (err) {
      setError(err.message || `Failed to ${actionLabel} section.`);
    }
  };

  const handleDelete = async (sec) => {
    if (
      !window.confirm(
        `Permanently delete unused section "${sec.name}"? Sections referenced by students or attendance records cannot be deleted.`
      )
    ) {
      return;
    }
    setError('');
    try {
      const res = await api.deleteSection(sec.id);
      setFeedback(res?.message || `Deleted section "${sec.name}".`);
      await loadData();
    } catch (err) {
      setError(err.message || 'Failed to delete section.');
    }
  };

  const handleAssignStudent = async (e) => {
    e.preventDefault();
    if (!currentSection || !assignStudentPk || !targetSection) return;
    if (targetSection.trim().toUpperCase() === currentSection.trim().toUpperCase()) {
      setError('Target section cannot be the same as the student’s current section.');
      return;
    }
    setAssigning(true);
    setError('');
    setFeedback('');
    try {
      const res = await api.assignStudentSection({
        student_pk: Number(assignStudentPk),
        section: targetSection,
      });
      setFeedback(res?.message || 'Student section updated.');
      setAssignStudentPk('');
      setTargetSection('');
      const [secRes, stuRes] = await Promise.all([
        api.listSections(isTeacher, false),
        api.listStudents({ section: currentSection, is_active: true }),
      ]);
      setSections(secRes.items || []);
      setSectionStudents(stuRes.items || []);
    } catch (err) {
      setError(err.message || 'Failed to assign student section.');
    } finally {
      setAssigning(false);
    }
  };

  const activeSections = sections.filter((s) => s.is_active);
  const currentSectionOptions = isTeacher
    ? activeSections.filter((s) => (s.student_count || 0) > 0)
    : activeSections;
  const selectedStudentObj = sectionStudents.find(
    (s) => String(s.id) === String(assignStudentPk)
  );
  const effectiveCurrentSec = (selectedStudentObj?.section || currentSection || '').trim().toUpperCase();
  const targetSectionOptions = activeSections.filter(
    (sec) => sec.name.trim().toUpperCase() !== effectiveCurrentSec
  );
  const isAssignValid = Boolean(
    currentSection &&
      assignStudentPk &&
      targetSection &&
      targetSection.trim().toUpperCase() !== effectiveCurrentSec
  );
  const totalStudentsInSections = sections.reduce((acc, s) => acc + (s.student_count || 0), 0);

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Section Management</h1>
          <p className="text-sm text-slate-500">
            {isTeacher
              ? 'View active sections and reassign sections for students enrolled in your subjects.'
              : 'Create, rename, activate/deactivate, or delete academic sections and assign students.'}
          </p>
        </div>
        {!isTeacher && (
          <button
            type="button"
            onClick={openCreateModal}
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-sm font-semibold shadow-sm self-start sm:self-auto"
          >
            <Plus className="w-4 h-4" />
            Add New Section
          </button>
        )}
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <StatCard
          title="Total Sections"
          value={sections.length}
          subtitle={`${activeSections.length} active sections`}
          icon={Layers}
          accent="blue"
        />
        <StatCard
          title="Students Assigned"
          value={totalStudentsInSections}
          subtitle={isTeacher ? 'In your assigned subjects' : 'Across all active students'}
          icon={Users}
          accent="emerald"
        />
        <StatCard
          title="Inactive Sections"
          value={sections.length - activeSections.length}
          subtitle="Hidden from registration dropdown"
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

      {/* 4-Step Assign / Change Student Section Card */}
      <form
        onSubmit={handleAssignStudent}
        className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-sm space-y-3"
      >
        <div className="flex items-center gap-2">
          <ArrowRightLeft className="w-4 h-4 text-blue-600" />
          <h2 className="text-base font-semibold text-slate-900">
            Assign / Change Student Section
          </h2>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-4 gap-3 items-end">
          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">
              Step 1: Current Section
            </label>
            <select
              value={currentSection}
              onChange={(e) => handleCurrentSectionChange(e.target.value)}
              className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-blue-500"
            >
              <option value="">-- Select Current Section --</option>
              {currentSectionOptions.map((sec) => (
                <option key={sec.id} value={sec.name}>
                  {sec.name.toLowerCase() === 'other' ? 'Other' : `Section ${sec.name}`} (
                  {sec.student_count})
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">
              Step 2: Select Student
            </label>
            <select
              value={assignStudentPk}
              disabled={!currentSection || loadingSectionStudents || sectionStudents.length === 0}
              onChange={(e) => handleStudentChange(e.target.value)}
              className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm bg-white disabled:bg-slate-100 disabled:text-slate-400 focus:outline-none focus:ring-2 focus:ring-blue-500"
            >
              <option value="">
                {!currentSection
                  ? '-- Select Current Section First --'
                  : loadingSectionStudents
                  ? 'Loading students...'
                  : sectionStudents.length === 0
                  ? '-- No students in section --'
                  : '-- Select Student --'}
              </option>
              {sectionStudents.map((st) => (
                <option key={st.id} value={st.id}>
                  {st.student_id} — {st.full_name}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">
              Step 3: Target Section
            </label>
            <select
              value={targetSection}
              disabled={!assignStudentPk || targetSectionOptions.length === 0}
              onChange={(e) => setTargetSection(e.target.value)}
              className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm bg-white disabled:bg-slate-100 disabled:text-slate-400 focus:outline-none focus:ring-2 focus:ring-blue-500"
            >
              <option value="">
                {!assignStudentPk
                  ? '-- Select Student First --'
                  : targetSectionOptions.length === 0
                  ? '-- No other sections available --'
                  : '-- Select Target Section --'}
              </option>
              {targetSectionOptions.map((sec) => (
                <option key={sec.id} value={sec.name}>
                  {sec.name.toLowerCase() === 'other' ? 'Other' : `Section ${sec.name}`}
                </option>
              ))}
            </select>
          </div>

          <div>
            <button
              type="submit"
              disabled={assigning || !isAssignValid}
              className="w-full px-4 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 disabled:opacity-50 text-white text-sm font-semibold"
            >
              {assigning ? 'Updating...' : 'Assign Section'}
            </button>
          </div>
        </div>
        {currentSection && !loadingSectionStudents && sectionStudents.length === 0 && (
          <p className="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded-xl px-3 py-2">
            No active students belong to{' '}
            {currentSection.toLowerCase() === 'other' ? 'Other' : `Section ${currentSection}`}.
          </p>
        )}
      </form>

      {/* Sections Table */}
      <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm overflow-hidden">
        {loading ? (
          <div className="p-10 text-center text-sm text-slate-500">Loading sections...</div>
        ) : sections.length === 0 ? (
          <div className="p-12 text-center text-sm text-slate-500">No sections configured yet.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-5 py-3.5">Section Name</th>
                  <th className="px-5 py-3.5">Description</th>
                  <th className="px-5 py-3.5">Students Count</th>
                  <th className="px-5 py-3.5">Status</th>
                  {!isTeacher && <th className="px-5 py-3.5 text-right">Actions</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {sections.map((sec) => (
                  <tr key={sec.id} className="hover:bg-slate-50/70">
                    <td className="px-5 py-3.5">
                      <StatusBadge variant="info">
                        {sec.name.toLowerCase() === 'other' ? 'Other' : `Section ${sec.name}`}
                      </StatusBadge>
                    </td>
                    <td className="px-5 py-3.5 text-slate-600">{sec.description || '—'}</td>
                    <td className="px-5 py-3.5 font-mono font-semibold text-slate-800">
                      {sec.student_count}
                    </td>
                    <td className="px-5 py-3.5">
                      <StatusBadge variant={sec.is_active ? 'success' : 'danger'}>
                        {sec.is_active ? 'Active' : 'Inactive'}
                      </StatusBadge>
                    </td>
                    {!isTeacher && (
                      <td className="px-5 py-3.5">
                        <div className="flex items-center justify-end gap-1.5">
                          <button
                            type="button"
                            onClick={() => openEditModal(sec)}
                            title="Edit / Rename Section"
                            className="p-1.5 rounded-lg text-slate-500 hover:text-blue-600 hover:bg-slate-100"
                          >
                            <Edit3 className="w-4 h-4" />
                          </button>
                          <button
                            type="button"
                            onClick={() => handleToggleActive(sec)}
                            title={sec.is_active ? 'Deactivate Section' : 'Activate Section'}
                            className={`inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-semibold ${
                              sec.is_active
                                ? 'bg-amber-50 text-amber-700 hover:bg-amber-100'
                                : 'bg-emerald-50 text-emerald-700 hover:bg-emerald-100'
                            }`}
                          >
                            <Power className="w-3.5 h-3.5" />
                            {sec.is_active ? 'Deactivate' : 'Activate'}
                          </button>
                          <button
                            type="button"
                            onClick={() => handleDelete(sec)}
                            title="Delete Unused Section"
                            className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50"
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

      {/* Add / Edit Section Modal */}
      <Modal
        isOpen={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editingSection ? `Edit / Rename Section ${editingSection.name}` : 'Add New Section'}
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
              Section Name *
            </label>
            <input
              type="text"
              maxLength={32}
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              placeholder="e.g., G, Honors, Evening"
              className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
            {editingSection && (
              <p className="text-[11px] text-slate-500 mt-1">
                Renaming automatically updates matching students, enrollments, and attendance logs.
              </p>
            )}
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Description (Optional)
            </label>
            <input
              type="text"
              maxLength={200}
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
              placeholder="e.g., Morning Batch CSE"
              className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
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
              {saving ? 'Saving...' : editingSection ? 'Update Section' : 'Create Section'}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
