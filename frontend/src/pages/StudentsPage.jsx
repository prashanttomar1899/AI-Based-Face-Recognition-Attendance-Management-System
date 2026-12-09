import React, { useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import {
  AlertCircle,
  BookOpen,
  CheckCircle2,
  Edit3,
  Eye,
  Layers,
  Plus,
  Power,
  ScanFace,
  Search,
  SlidersHorizontal,
  Trash2,
  UserCheck,
  UserMinus,
  UserPlus,
  UserX,
  Users,
  X,
} from 'lucide-react';
import { api } from '../api/client';
import { useAuth } from '../context/AuthContext';
import Modal from '../components/Modal';
import StatCard from '../components/StatCard';
import StatusBadge from '../components/StatusBadge';

const DEFAULT_SECTION_OPTIONS = ['A', 'B', 'C', 'D', 'E', 'F', 'Other'];

const formatSectionDisplay = (sec) => {
  if (!sec) return '—';
  return sec.toLowerCase() === 'other' ? 'Other' : `Section ${sec}`;
};

const formatSectionBadge = (sec) => {
  if (!sec) return '—';
  return sec.toLowerCase() === 'other' ? 'Other' : `Sec ${sec}`;
};

const EMPTY_FORM = {
  student_id: '',
  full_name: '',
  department: '',
  course: '',
  semester: '',
  section: '',
  email: '',
  registration_date: new Date().toISOString().slice(0, 10),
  biometric_consent: false,
  is_active: true,
  subject_ids: [],
};

export default function StudentsPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const initialSubjectParam = searchParams.get('subjectId') || '';
  const { user, isTeacher } = useAuth();
  const teacherSubjects = isTeacher
    ? user?.assigned_subjects && user.assigned_subjects.length > 0
      ? user.assigned_subjects
      : user?.assignment
      ? [user.assignment]
      : []
    : [];

  const [students, setStudents] = useState([]);
  const [subjects, setSubjects] = useState([]);
  const [allDepartments, setAllDepartments] = useState([]);
  const [allSemesters, setAllSemesters] = useState([]);
  const [configuredSections, setConfiguredSections] = useState(DEFAULT_SECTION_OPTIONS);
  const [discoveredSections, setDiscoveredSections] = useState([]);
  const [total, setTotal] = useState(0);
  const [search, setSearch] = useState('');
  const [departmentFilter, setDepartmentFilter] = useState('');
  const [semesterFilter, setSemesterFilter] = useState('');
  const [sectionFilter, setSectionFilter] = useState('');
  const [subjectFilter, setSubjectFilter] = useState(initialSubjectParam);
  const [statusFilter, setStatusFilter] = useState('all'); // 'all' | 'active' | 'inactive'
  const [directoryStats, setDirectoryStats] = useState({ total: 0, active: 0, inactive: 0 });
  const [sectionsCount, setSectionsCount] = useState(0);
  const [managedSections, setManagedSections] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [feedback, setFeedback] = useState('');

  const [modalOpen, setModalOpen] = useState(false);
  const [editingStudent, setEditingStudent] = useState(null);
  const [viewingStudent, setViewingStudent] = useState(null);
  const [quickSection, setQuickSection] = useState('');
  const [assigningSection, setAssigningSection] = useState(false);
  const [form, setForm] = useState(EMPTY_FORM);
  const [formError, setFormError] = useState('');
  const [saving, setSaving] = useState(false);

  // Teacher central database workflow state (Step 1: Semester -> Step 2: Section -> Step 3: Students)
  const [teacherSemesters, setTeacherSemesters] = useState([]);
  const [teacherSections, setTeacherSections] = useState([]);
  const [loadingTeacherSemesters, setLoadingTeacherSemesters] = useState(false);
  const [loadingTeacherSectionsBySem, setLoadingTeacherSectionsBySem] = useState(false);
  const [selectedSubjectForAssign, setSelectedSubjectForAssign] = useState('');
  const [assigningStudentPk, setAssigningStudentPk] = useState(null);

  // Configurable section options modal state
  const [sectionModalOpen, setSectionModalOpen] = useState(false);
  const [draftSections, setDraftSections] = useState(DEFAULT_SECTION_OPTIONS);
  const [newSectionInput, setNewSectionInput] = useState('');
  const [sectionModalError, setSectionModalError] = useState('');
  const [savingSections, setSavingSections] = useState(false);

  const loadSectionOptions = async () => {
    try {
      const [optRes, secListRes] = await Promise.all([
        api.getSectionOptions(),
        api.listSections(isTeacher).catch(() => null),
      ]);
      if (Array.isArray(optRes?.options) && optRes.options.length > 0) {
        setConfiguredSections(optRes.options);
      }
      if (secListRes && Array.isArray(secListRes.items)) {
        setSectionsCount(secListRes.items.length);
        setManagedSections(secListRes.items.map((s) => s.name).filter(Boolean));
      } else {
        setSectionsCount(0);
        setManagedSections([]);
      }
    } catch {
      // keep default fallback options
    }
  };

  const refreshDirectoryStats = async () => {
    try {
      const allRes = await api.listStudents();
      const allItems = allRes.items || [];
      setDirectoryStats({
        total: allItems.length,
        active: allItems.filter((s) => s.is_active !== false).length,
        inactive: allItems.filter((s) => s.is_active === false).length,
      });
    } catch {
      // ignore summary stat errors
    }
  };

  const loadTeacherSemesters = async () => {
    if (!isTeacher) return;
    setLoadingTeacherSemesters(true);
    try {
      const res = await api.getAvailableSemesters();
      setTeacherSemesters(Array.isArray(res?.semesters) ? res.semesters : []);
    } catch {
      setTeacherSemesters([]);
    } finally {
      setLoadingTeacherSemesters(false);
    }
  };

  const loadTeacherSectionsForSemester = async (sem) => {
    if (!isTeacher || !sem) {
      setTeacherSections([]);
      return;
    }
    setLoadingTeacherSectionsBySem(true);
    try {
      const res = await api.getSectionsBySemester(sem);
      setTeacherSections(Array.isArray(res?.sections) ? res.sections : []);
    } catch {
      setTeacherSections([]);
    } finally {
      setLoadingTeacherSectionsBySem(false);
    }
  };

  useEffect(() => {
    loadSectionOptions();
    if (!isTeacher) {
      api
        .listSubjects(true)
        .then((res) => setSubjects(res.items || []))
        .catch(() => {});
    } else {
      setSubjects(
        teacherSubjects.map((s) => ({
          id: s.subject_id,
          name: s.subject_name,
          subject_code: s.subject_code,
        }))
      );
      if (teacherSubjects.length > 0 && !selectedSubjectForAssign) {
        setSelectedSubjectForAssign(String(teacherSubjects[0].subject_id));
      }
      loadTeacherSemesters();
    }
  }, [isTeacher, user?.assigned_subjects, user?.assignment]);

  const mergeUniqueSections = (primary, secondary) => {
    const merged = [];
    const seen = new Set();
    [...primary, ...secondary].forEach((item) => {
      const clean = String(item || '').trim();
      if (!clean) return;
      const key = clean.toUpperCase();
      if (!seen.has(key)) {
        seen.add(key);
        merged.push(clean);
      }
    });
    return merged;
  };

  const filterSectionsList = isTeacher
    ? managedSections
    : mergeUniqueSections(managedSections, discoveredSections);

  const loadStudents = async (overrideSem = null, overrideSec = null) => {
    const activeSem = overrideSem !== null ? overrideSem : semesterFilter;
    const activeSec = overrideSec !== null ? overrideSec : sectionFilter;

    if (isTeacher) {
      if (!activeSem || !activeSec) {
        setStudents([]);
        setTotal(0);
        setLoading(false);
        return;
      }
      setLoading(true);
      setError('');
      try {
        const res = await api.listCentralStudents({
          semester: activeSem,
          section: activeSec,
          search,
        });
        const items = res.items || [];
        setStudents(items);
        setTotal(res.total ?? items.length);
      } catch (err) {
        setError(err.message || 'Failed to fetch students from central database.');
        setStudents([]);
        setTotal(0);
      } finally {
        setLoading(false);
      }
      return;
    }

    setLoading(true);
    setError('');
    try {
      const params = {
        search,
        department: departmentFilter,
        semester: activeSem,
        section: activeSec,
        ...(subjectFilter ? { subject_id: subjectFilter } : {}),
      };
      if (statusFilter !== 'all') {
        params.is_active = statusFilter === 'active' ? 'true' : 'false';
      }
      const res = await api.listStudents(params);
      const filteredItems = res.items || [];
      setStudents(filteredItems);
      setTotal(filteredItems.length);
      if (
        !search &&
        !departmentFilter &&
        !activeSem &&
        !activeSec &&
        !subjectFilter &&
        statusFilter === 'all'
      ) {
        setDirectoryStats({
          total: filteredItems.length,
          active: filteredItems.filter((s) => s.is_active !== false).length,
          inactive: filteredItems.filter((s) => s.is_active === false).length,
        });
        setAllDepartments([...new Set(filteredItems.map((s) => s.department))].sort());
        setAllSemesters([...new Set(filteredItems.map((s) => s.semester).filter(Boolean))].sort());
        setDiscoveredSections(filteredItems.map((s) => s.section).filter(Boolean));
      } else {
        setAllDepartments((prev) =>
          [...new Set([...prev, ...filteredItems.map((s) => s.department)])].sort()
        );
        setAllSemesters((prev) =>
          [...new Set([...prev, ...filteredItems.map((s) => s.semester).filter(Boolean)])].sort()
        );
        setDiscoveredSections((prev) =>
          mergeUniqueSections(prev, filteredItems.map((s) => s.section).filter(Boolean))
        );
      }
    } catch (err) {
      setError(err.message || 'Failed to fetch students.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    refreshDirectoryStats();
  }, [isTeacher]);

  useEffect(() => {
    if (isTeacher) {
      setSectionFilter('');
      loadTeacherSectionsForSemester(semesterFilter);
    }
  }, [isTeacher, semesterFilter]);

  useEffect(() => {
    loadStudents();
  }, [search, departmentFilter, semesterFilter, sectionFilter, subjectFilter, statusFilter, isTeacher]);

  const openCreateModal = () => {
    setEditingStudent(null);
    setForm({
      ...EMPTY_FORM,
      semester: isTeacher && semesterFilter ? semesterFilter : '',
      section: isTeacher && sectionFilter ? sectionFilter : '',
      registration_date: new Date().toISOString().slice(0, 10),
      subject_ids: isTeacher
        ? teacherSubjects[0]?.subject_id
          ? [teacherSubjects[0].subject_id]
          : []
        : [],
    });
    setFormError('');
    setModalOpen(true);
  };

  const openEditModal = (student) => {
    setEditingStudent(student);
    setForm({
      student_id: student.student_id,
      full_name: student.full_name,
      department: student.department,
      course: student.course,
      semester: student.semester,
      section: student.section || 'A',
      email: student.email,
      registration_date: student.registration_date,
      biometric_consent: student.biometric_consent,
      is_active: student.is_active !== false,
      subject_ids: (student.enrolled_subjects || []).map((s) => s.subject_id),
    });
    setFormError('');
    setModalOpen(true);
  };

  const toggleSubjectSelection = (subjectId) => {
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

  const validateForm = () => {
    if (!editingStudent && !/^[A-Za-z0-9_-]{2,50}$/.test(form.student_id.trim())) {
      return 'Student ID must be 2–50 characters (letters, numbers, underscores, or hyphens).';
    }
    if (!editingStudent && isTeacher) {
      const cleanSidUpper = form.student_id.trim().toUpperCase();
      if (students.some((s) => String(s.student_id || '').trim().toUpperCase() === cleanSidUpper)) {
        return `Student ID '${form.student_id.trim()}' already exists.`;
      }
    }
    if (form.full_name.trim().length < 2) return 'Full name must be at least 2 characters.';
    if (form.department.trim().length < 2) return 'Department is required.';
    if ((!isTeacher || editingStudent) && form.course.trim().length < 2) return 'Course is required.';
    if (!form.semester.trim()) return 'Semester is required.';
    if (!form.section.trim()) return 'Section (SEC) is required.';
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.email.trim())) {
      return 'Please enter a valid email address.';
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
    if (!editingStudent && isTeacher && form.subject_ids.length === 0) {
      setFormError('Select at least one assigned subject for enrollment.');
      return;
    }

    setSaving(true);
    setFormError('');
    try {
      if (editingStudent) {
        await api.updateStudent(editingStudent.id, {
          full_name: form.full_name.trim(),
          department: form.department.trim(),
          course: form.course.trim(),
          semester: form.semester.trim(),
          section: form.section.trim(),
          email: form.email.trim(),
          registration_date: form.registration_date,
          biometric_consent: form.biometric_consent,
          ...(!isTeacher ? { is_active: form.is_active, subject_ids: form.subject_ids } : {}),
        });
        setFeedback(`Updated student ${form.full_name}.`);
        setModalOpen(false);
        await Promise.all([loadStudents(), refreshDirectoryStats(), loadSectionOptions()]);
      } else {
        const effectiveCourse =
          isTeacher && !form.course.trim() ? form.department.trim() : form.course.trim();
        const effectiveSemester = form.semester.trim();
        const effectiveSection = form.section.trim();
        const created = await api.createStudent({
          student_id: form.student_id.trim(),
          full_name: form.full_name.trim(),
          department: form.department.trim(),
          course: effectiveCourse,
          semester: effectiveSemester,
          section: effectiveSection,
          email: form.email.trim(),
          registration_date: form.registration_date,
          biometric_consent: form.biometric_consent,
          ...(form.subject_ids.length > 0 ? { subject_ids: form.subject_ids } : {}),
        });
        const enrolledNames = subjects
          .filter((s) => form.subject_ids.includes(s.id))
          .map((s) => s.name)
          .join(', ');
        setFeedback(
          isTeacher
            ? `Created student ${form.full_name} in central database and added to ${enrolledNames || 'your records'}.`
            : `Added student ${form.full_name}.`
        );
        setModalOpen(false);
        if (isTeacher) {
          const nextSem = created?.semester || effectiveSemester;
          const nextSec = created?.section || effectiveSection;
          setSemesterFilter(nextSem);
          await loadTeacherSemesters();
          await loadTeacherSectionsForSemester(nextSem);
          setSectionFilter(nextSec);
          await Promise.all([
            loadStudents(nextSem, nextSec),
            refreshDirectoryStats(),
            loadSectionOptions(),
          ]);
        } else {
          await Promise.all([loadStudents(), refreshDirectoryStats(), loadSectionOptions()]);
        }
      }
    } catch (err) {
      setFormError(err.message || 'Failed to save student record.');
    } finally {
      setSaving(false);
    }
  };

  const handleAddToMyStudents = async (student) => {
    const targetSubjectId =
      teacherSubjects.length > 1
        ? Number(selectedSubjectForAssign || teacherSubjects[0]?.subject_id)
        : teacherSubjects[0]?.subject_id;
    setAssigningStudentPk(student.id);
    setError('');
    try {
      await api.addStudentToMyStudents(student.id, targetSubjectId);
      const subjName =
        teacherSubjects.find((s) => String(s.subject_id) === String(targetSubjectId))
          ?.subject_name || 'your records';
      setFeedback(`Added ${student.full_name} (${student.student_id}) to ${subjName}.`);
      await Promise.all([loadStudents(), refreshDirectoryStats()]);
    } catch (err) {
      setError(err.message || 'Failed to add student to your records.');
    } finally {
      setAssigningStudentPk(null);
    }
  };

  const handleRemoveEnrollment = async (student, sub) => {
    if (
      !window.confirm(
        `Remove ${student.full_name} (${student.student_id}) from ${sub.subject_name}? Their student profile and attendance history will be preserved.`
      )
    ) {
      return;
    }
    setError('');
    try {
      await api.removeStudentEnrollment(student.id, sub.subject_id);
      setFeedback(
        `Removed ${student.full_name} from ${sub.subject_name}. Attendance history preserved.`
      );
      if (viewingStudent && viewingStudent.id === student.id) {
        setViewingStudent(null);
      }
      await Promise.all([loadStudents(), refreshDirectoryStats()]);
    } catch (err) {
      setError(err.message || 'Failed to remove subject enrollment.');
    }
  };

  const handleQuickAssignSection = async () => {
    if (!viewingStudent || !quickSection) return;
    setAssigningSection(true);
    setError('');
    try {
      const res = await api.assignStudentSection({
        student_pk: viewingStudent.id,
        section: quickSection,
      });
      setFeedback(res?.message || `Updated section to ${quickSection}.`);
      setViewingStudent((prev) => (prev ? { ...prev, section: quickSection } : null));
      await loadStudents();
    } catch (err) {
      setError(err.message || 'Failed to change student section.');
    } finally {
      setAssigningSection(false);
    }
  };

  const handleToggleStudentActive = async (student) => {
    if (isTeacher) return;
    const nextActive = !student.is_active;
    const actionLabel = nextActive ? 'activate' : 'deactivate';
    if (
      !window.confirm(
        `Are you sure you want to ${actionLabel} ${student.full_name} (${student.student_id})?`
      )
    ) {
      return;
    }
    setError('');
    try {
      await api.updateStudent(student.id, { is_active: nextActive });
      setFeedback(
        nextActive
          ? `Activated student ${student.full_name}.`
          : `Deactivated student ${student.full_name}.`
      );
      await Promise.all([loadStudents(), refreshDirectoryStats()]);
    } catch (err) {
      setError(err.message || `Failed to ${actionLabel} student.`);
    }
  };

  const handleDelete = async (student) => {
    if (isTeacher) {
      const scopedEnrollments = student.enrolled_subjects || [];
      let targetSubjectId = subjectFilter ? Number(subjectFilter) : null;
      if (!targetSubjectId && scopedEnrollments.length === 1) {
        targetSubjectId = scopedEnrollments[0].subject_id;
      }
      if (!targetSubjectId && scopedEnrollments.length > 1) {
        setViewingStudent(student);
        setQuickSection(student.section || 'A');
        setError(
          `${student.full_name} is enrolled in multiple subjects (${scopedEnrollments
            .map((s) => s.subject_name)
            .join(', ')}). Click the "×" icon next to the specific subject in Student Details or filter by subject first.`
        );
        return;
      }
      const targetSubjName =
        scopedEnrollments.find((s) => s.subject_id === targetSubjectId)?.subject_name ||
        'your subject';
      if (
        !window.confirm(
          `Remove ${student.full_name} (${student.student_id}) from ${targetSubjName}? Their student profile and past attendance history will be preserved.`
        )
      ) {
        return;
      }
      try {
        await api.deleteStudent(student.id, targetSubjectId);
        setFeedback(
          `Removed ${student.full_name} from ${targetSubjName}. Attendance history preserved.`
        );
        await Promise.all([loadStudents(), refreshDirectoryStats()]);
      } catch (err) {
        setError(err.message || 'Failed to remove student from subject.');
      }
      return;
    }

    if (
      !window.confirm(
        `Delete student ${student.full_name} (${student.student_id}) along with their attendance and biometric records?`
      )
    ) {
      return;
    }
    try {
      await api.deleteStudent(student.id);
      setFeedback(`Deleted student ${student.full_name} and purged biometric records.`);
      await Promise.all([loadStudents(), refreshDirectoryStats(), loadSectionOptions()]);
    } catch (err) {
      setError(err.message || 'Failed to remove student.');
    }
  };

  const handleDeleteBiometrics = async (student) => {
    if (
      !window.confirm(
        `Remove all stored facial embeddings and images for ${student.full_name}? The student record will remain.`
      )
    ) {
      return;
    }
    try {
      await api.deleteStudentBiometrics(student.id);
      setFeedback(`Cleared biometric embeddings for ${student.full_name}.`);
      await loadStudents();
    } catch (err) {
      setError(err.message || 'Failed to delete biometric data.');
    }
  };

  const openSectionConfigModal = () => {
    setDraftSections([...configuredSections]);
    setNewSectionInput('');
    setSectionModalError('');
    setSectionModalOpen(true);
  };

  const handleAddDraftSection = () => {
    const clean = newSectionInput.trim();
    if (!clean) return;
    if (clean.length > 32) {
      setSectionModalError('Section name must be 32 characters or less.');
      return;
    }
    if (draftSections.some((s) => s.toUpperCase() === clean.toUpperCase())) {
      setSectionModalError(`Section "${clean}" already exists.`);
      return;
    }
    setSectionModalError('');
    setDraftSections([...draftSections, clean]);
    setNewSectionInput('');
  };

  const handleEditDraftSection = (index, value) => {
    const updated = [...draftSections];
    updated[index] = value;
    setDraftSections(updated);
  };

  const handleRemoveDraftSection = (index) => {
    if (draftSections.length <= 1) {
      setSectionModalError('At least one section option is required.');
      return;
    }
    setSectionModalError('');
    setDraftSections(draftSections.filter((_, i) => i !== index));
  };

  const handleSaveSectionOptions = async (e) => {
    e.preventDefault();
    const cleaned = mergeUniqueSections(draftSections, []);
    if (cleaned.length === 0) {
      setSectionModalError('At least one valid section option is required.');
      return;
    }
    setSavingSections(true);
    setSectionModalError('');
    try {
      const res = await api.updateSectionOptions(cleaned);
      setConfiguredSections(res.options);
      setSectionModalOpen(false);
      setFeedback('Updated configurable section options.');
      await loadSectionOptions();
    } catch (err) {
      setSectionModalError(err.message || 'Failed to save section options.');
    } finally {
      setSavingSections(false);
    }
  };

  const uniqueDepartments = allDepartments;

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">
            {isTeacher ? 'My Subject Students' : 'Student Management'}
          </h1>
          <p className="text-sm text-slate-500">
            {isTeacher
              ? `Manage students enrolled in your assigned subject(s) (${total} enrolled), details, and 5-direction face registration.`
              : 'Admin-controlled student profiles, subject enrollments, section assignment, and biometrics.'}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          {isTeacher &&
            teacherSubjects.map((sub) => (
              <StatusBadge key={sub.subject_id} variant="info">
                <BookOpen className="w-3.5 h-3.5" />
                {sub.subject_name}
              </StatusBadge>
            ))}
          {!isTeacher && (
            <button
              type="button"
              onClick={openSectionConfigModal}
              className="inline-flex items-center gap-2 px-3.5 py-2.5 rounded-xl border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-sm font-semibold shadow-sm"
            >
              <SlidersHorizontal className="w-4 h-4 text-blue-600" />
              Configure Sections
            </button>
          )}
          <button
            type="button"
            onClick={openCreateModal}
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-sm font-semibold shadow-sm"
          >
            <UserPlus className="w-4 h-4" />
            {isTeacher ? '+ Create New Student' : 'Add New Student'}
          </button>
        </div>
      </div>

      {/* KPI Strip (4 Statistics matching Teacher Management) */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          title="Total Students"
          value={directoryStats.total}
          subtitle={isTeacher ? 'Enrolled in your subjects' : 'Registered student profiles'}
          icon={Users}
          accent="blue"
        />
        <StatCard
          title="Active Students"
          value={directoryStats.active}
          subtitle="Active attendance status"
          icon={UserCheck}
          accent="emerald"
        />
        <StatCard
          title="Inactive Students"
          value={directoryStats.inactive}
          subtitle="Deactivated profiles"
          icon={UserX}
          accent="rose"
        />
        <StatCard
          title="Total Sections"
          value={sectionsCount}
          subtitle="Created or used by students"
          icon={Layers}
          accent="amber"
        />
      </div>

      {feedback && (
        <div className="p-3.5 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-700 text-sm flex items-center justify-between">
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

      {/* Directory Heading (matching Teacher Management style) */}
      <div className="flex items-center justify-between border-b border-slate-200 pb-2.5">
        <div className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-blue-600 text-white text-sm font-semibold shadow-sm">
          <Users className="w-4 h-4" />
          Students Directory ({total})
        </div>
        {(search ||
          departmentFilter ||
          semesterFilter ||
          sectionFilter ||
          (!isTeacher && (subjectFilter || statusFilter !== 'all'))) && (
          <button
            type="button"
            onClick={() => {
              setSearch('');
              setDepartmentFilter('');
              setSemesterFilter('');
              setSectionFilter('');
              if (!isTeacher) {
                setSubjectFilter('');
                setStatusFilter('all');
              }
            }}
            className="text-xs font-semibold text-blue-600 hover:underline"
          >
            Reset Filters
          </button>
        )}
      </div>

      {/* Search & Filters */}
      {isTeacher ? (
        <div className="bg-white rounded-2xl border border-slate-200/80 p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 shadow-sm">
          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">
              Choose Semester
            </label>
            <select
              aria-label="Choose Semester"
              value={semesterFilter}
              onChange={(e) => setSemesterFilter(e.target.value)}
              disabled={loadingTeacherSemesters}
              className="w-full px-3.5 py-2 rounded-xl border border-slate-300 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-blue-500 disabled:bg-slate-100"
            >
              <option value="">-- Choose Semester --</option>
              {teacherSemesters.map((sem) => (
                <option key={sem} value={sem}>
                  Semester {sem}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">
              Choose Section
            </label>
            <select
              aria-label="Choose Section"
              value={sectionFilter}
              onChange={(e) => setSectionFilter(e.target.value)}
              disabled={!semesterFilter || loadingTeacherSectionsBySem}
              className="w-full px-3.5 py-2 rounded-xl border border-slate-300 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-blue-500 disabled:bg-slate-100 disabled:text-slate-400"
            >
              <option value="">-- Choose Section --</option>
              {teacherSections.map((sec) => (
                <option key={sec} value={sec}>
                  {formatSectionDisplay(sec)}
                </option>
              ))}
            </select>
          </div>
          <div className={teacherSubjects.length > 1 ? '' : 'lg:col-span-2'}>
            <label className="block text-xs font-semibold text-slate-600 mb-1">
              Search Students
            </label>
            <div className="relative">
              <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={search}
                disabled={!semesterFilter || !sectionFilter}
                onChange={(e) => setSearch(e.target.value)}
                placeholder={
                  semesterFilter && sectionFilter
                    ? 'Search fetched students by ID, name, or email...'
                    : 'Select semester and section first...'
                }
                className="w-full pl-10 pr-4 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 disabled:bg-slate-100"
              />
            </div>
          </div>
          {teacherSubjects.length > 1 && (
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">
                Target Subject
              </label>
              <select
                aria-label="Target Subject"
                value={selectedSubjectForAssign}
                onChange={(e) => setSelectedSubjectForAssign(e.target.value)}
                className="w-full px-3.5 py-2 rounded-xl border border-slate-300 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-blue-500"
              >
                {teacherSubjects.map((sub) => (
                  <option key={sub.subject_id} value={sub.subject_id}>
                    {sub.subject_name}
                  </option>
                ))}
              </select>
            </div>
          )}
        </div>
      ) : (
        <div className="bg-white rounded-2xl border border-slate-200/80 p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3 shadow-sm">
          <div className="relative sm:col-span-2">
            <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search by Student ID, name, or email..."
              className="w-full pl-10 pr-4 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>
          <select
            value={semesterFilter}
            onChange={(e) => setSemesterFilter(e.target.value)}
            className="px-3.5 py-2 rounded-xl border border-slate-300 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            <option value="">All Semesters</option>
            {allSemesters.map((sem) => (
              <option key={sem} value={sem}>
                Semester {sem}
              </option>
            ))}
          </select>
          <select
            value={sectionFilter}
            onChange={(e) => setSectionFilter(e.target.value)}
            className="px-3.5 py-2 rounded-xl border border-slate-300 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            <option value="">All Sections</option>
            {filterSectionsList.map((sec) => (
              <option key={sec} value={sec}>
                {formatSectionDisplay(sec)}
              </option>
            ))}
          </select>
          <select
            value={subjectFilter}
            onChange={(e) => setSubjectFilter(e.target.value)}
            className="px-3.5 py-2 rounded-xl border border-slate-300 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            <option value="">All Subjects</option>
            {subjects.map((sub) => (
              <option key={sub.id} value={sub.id}>
                {sub.name}
              </option>
            ))}
          </select>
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
      )}

      {/* Students Table */}
      <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm overflow-hidden">
        {isTeacher && (!semesterFilter || !sectionFilter) ? (
          <div className="p-12 text-center space-y-3">
            <p className="text-sm text-slate-600 font-medium">
              {!semesterFilter
                ? 'Step 1: Choose a Semester, then Step 2: Choose a Section to view students from the central database.'
                : 'Step 2: Choose a Section to display matching students.'}
            </p>
            <button
              type="button"
              onClick={openCreateModal}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-blue-600 text-white text-sm font-semibold hover:bg-blue-700"
            >
              <Plus className="w-4 h-4" />
              Create New Student
            </button>
          </div>
        ) : loading ? (
          <div className="p-10 text-center text-sm text-slate-500">Loading students...</div>
        ) : students.length === 0 ? (
          <div className="p-12 text-center space-y-3">
            <p className="text-sm text-slate-500">
              No student records match your current filter.
            </p>
            <button
              type="button"
              onClick={openCreateModal}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-blue-600 text-white text-sm font-semibold hover:bg-blue-700"
            >
              <Plus className="w-4 h-4" />
              Create New Student
            </button>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-5 py-3.5">Student ID</th>
                  <th className="px-5 py-3.5">Student Name</th>
                  <th className="px-5 py-3.5">Department</th>
                  <th className="px-5 py-3.5">Semester</th>
                  <th className="px-5 py-3.5">Section</th>
                  <th className="px-5 py-3.5">Enrolled Subjects</th>
                  <th className="px-5 py-3.5">Face Registration Status</th>
                  <th className="px-5 py-3.5">Account Status</th>
                  <th className="px-5 py-3.5 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {students.map((student) => (
                  <tr key={student.id} className="hover:bg-slate-50/70">
                    <td className="px-5 py-3.5 font-mono font-semibold text-slate-800 whitespace-nowrap">
                      {student.student_id}
                    </td>
                    <td className="px-5 py-3.5">
                      <div className="font-medium text-slate-900">{student.full_name}</div>
                      <div className="text-xs text-slate-500">{student.email}</div>
                    </td>
                    <td className="px-5 py-3.5">
                      <div className="text-slate-800 font-medium">{student.department}</div>
                      <div className="text-xs text-slate-500">{student.course}</div>
                    </td>
                    <td className="px-5 py-3.5 text-slate-700 font-medium whitespace-nowrap">
                      Sem {student.semester}
                    </td>
                    <td className="px-5 py-3.5 whitespace-nowrap">
                      <StatusBadge variant="info">
                        {formatSectionBadge(student.section || 'A')}
                      </StatusBadge>
                    </td>
                    <td className="px-5 py-3.5">
                      {(student.enrolled_subjects || []).length > 0 ? (
                        <div className="flex flex-wrap gap-1 items-center">
                          {isTeacher && (
                            <StatusBadge variant="success">In My Students</StatusBadge>
                          )}
                          {student.enrolled_subjects.map((sub) => (
                            <span
                              key={sub.subject_id}
                              className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium bg-slate-100 text-slate-700"
                            >
                              {sub.subject_name}
                              <button
                                type="button"
                                onClick={() => handleRemoveEnrollment(student, sub)}
                                title={`Remove from ${sub.subject_name}`}
                                className="text-slate-400 hover:text-rose-600"
                              >
                                <X className="w-3 h-3" />
                              </button>
                            </span>
                          ))}
                        </div>
                      ) : (
                        <span className="text-xs text-slate-400">
                          {isTeacher ? 'Central DB (Not Added)' : 'Unlinked'}
                        </span>
                      )}
                    </td>
                    <td className="px-5 py-3.5">
                      <div className="flex flex-col gap-1 items-start">
                        {student.face_samples_count > 0 ? (
                          <StatusBadge variant="success">
                            {student.face_samples_count} sample
                            {student.face_samples_count > 1 ? 's' : ''} enrolled
                          </StatusBadge>
                        ) : (
                          <StatusBadge variant="warning">Not enrolled</StatusBadge>
                        )}
                        <span className="text-[11px] text-slate-400">
                          Consent: {student.biometric_consent ? 'Granted' : 'Pending'}
                        </span>
                      </div>
                    </td>
                    <td className="px-5 py-3.5 whitespace-nowrap">
                      <StatusBadge variant={student.is_active !== false ? 'success' : 'danger'}>
                        {student.is_active !== false ? 'Active' : 'Inactive'}
                      </StatusBadge>
                    </td>
                    <td className="px-5 py-3.5">
                      <div className="flex items-center justify-end gap-1.5">
                        {isTeacher && (student.enrolled_subjects || []).length === 0 ? (
                          <>
                            <button
                              type="button"
                              disabled={assigningStudentPk === student.id}
                              onClick={() => handleAddToMyStudents(student)}
                              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 disabled:opacity-60 text-white text-xs font-semibold"
                            >
                              <UserPlus className="w-3.5 h-3.5" />
                              {assigningStudentPk === student.id ? 'Adding...' : 'Add to My Students'}
                            </button>
                            <button
                              type="button"
                              onClick={() => {
                                setViewingStudent(student);
                                setQuickSection(student.section || 'A');
                              }}
                              title="View Student Details"
                              className="p-1.5 rounded-lg text-slate-500 hover:text-blue-600 hover:bg-slate-100"
                            >
                              <Eye className="w-4 h-4" />
                            </button>
                          </>
                        ) : (
                          <>
                            <button
                              type="button"
                              onClick={() =>
                                navigate(
                                  `${
                                    isTeacher ? '/teacher/face-registration' : '/face-registration'
                                  }?studentId=${student.id}`
                                )
                              }
                              title="Enroll Face Samples"
                              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-blue-50 text-blue-700 hover:bg-blue-100 text-xs font-semibold"
                            >
                              <ScanFace className="w-3.5 h-3.5" />
                              Face
                            </button>
                            {student.face_samples_count > 0 && (
                              <button
                                type="button"
                                onClick={() => handleDeleteBiometrics(student)}
                                title="Delete Biometric Embeddings"
                                className="px-2.5 py-1.5 rounded-lg bg-amber-50 text-amber-700 hover:bg-amber-100 text-xs font-semibold"
                              >
                                Clear Bio
                              </button>
                            )}
                            <button
                              type="button"
                              onClick={() => {
                                setViewingStudent(student);
                                setQuickSection(student.section || 'A');
                              }}
                              title="View Student Details"
                              className="p-1.5 rounded-lg text-slate-500 hover:text-blue-600 hover:bg-slate-100"
                            >
                              <Eye className="w-4 h-4" />
                            </button>
                            <button
                              type="button"
                              onClick={() => openEditModal(student)}
                              title="Edit Student"
                              className="p-1.5 rounded-lg text-slate-500 hover:text-blue-600 hover:bg-slate-100"
                            >
                              <Edit3 className="w-4 h-4" />
                            </button>
                            {!isTeacher && (
                              <button
                                type="button"
                                onClick={() => handleToggleStudentActive(student)}
                                title={student.is_active !== false ? 'Deactivate Student' : 'Activate Student'}
                                className={`p-1.5 rounded-lg ${
                                  student.is_active !== false
                                    ? 'text-slate-500 hover:text-amber-600 hover:bg-amber-50'
                                    : 'text-emerald-600 hover:bg-emerald-50'
                                }`}
                              >
                                <Power className="w-4 h-4" />
                              </button>
                            )}
                            {isTeacher ? (
                              <button
                                type="button"
                                onClick={() => handleDelete(student)}
                                title="Remove from My Students"
                                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-rose-50 text-rose-700 hover:bg-rose-100 text-xs font-semibold"
                              >
                                <UserMinus className="w-3.5 h-3.5" />
                                Remove
                              </button>
                            ) : (
                              <button
                                type="button"
                                onClick={() => handleDelete(student)}
                                title="Delete Student"
                                className="p-1.5 rounded-lg text-slate-500 hover:text-rose-600 hover:bg-rose-50"
                              >
                                <Trash2 className="w-4 h-4" />
                              </button>
                            )}
                          </>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Add / Edit Student Modal */}
      <Modal
        isOpen={modalOpen}
        onClose={() => setModalOpen(false)}
        title={
          editingStudent
            ? 'Edit Student Record'
            : isTeacher
            ? 'Create New Student'
            : 'Register New Student'
        }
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
                Student ID *
              </label>
              <input
                type="text"
                value={form.student_id}
                disabled={Boolean(editingStudent)}
                onChange={(e) => setForm({ ...form, student_id: e.target.value })}
                placeholder="e.g., CS2026001"
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm disabled:bg-slate-100 focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Full Name *
              </label>
              <input
                type="text"
                value={form.full_name}
                onChange={(e) => setForm({ ...form, full_name: e.target.value })}
                placeholder="e.g., Aarav Sharma"
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Department *
              </label>
              <input
                type="text"
                value={form.department}
                onChange={(e) => setForm({ ...form, department: e.target.value })}
                placeholder="e.g., Computer Science"
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                {isTeacher && !editingStudent ? 'Course (Optional)' : 'Course *'}
              </label>
              <input
                type="text"
                value={form.course}
                onChange={(e) => setForm({ ...form, course: e.target.value })}
                placeholder={
                  isTeacher && !editingStudent
                    ? 'Defaults to Department if blank'
                    : 'e.g., B.Tech CSE'
                }
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Semester *</label>
              <input
                type="text"
                value={form.semester}
                onChange={(e) => setForm({ ...form, semester: e.target.value })}
                placeholder="e.g., 6"
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            </div>

            <div>
              <div className="flex items-center justify-between mb-1">
                <label className="block text-xs font-semibold text-slate-700">
                  Section (SEC) *
                </label>
                {!isTeacher && (
                  <button
                    type="button"
                    onClick={() => {
                      setModalOpen(false);
                      openSectionConfigModal();
                    }}
                    className="text-[11px] font-semibold text-blue-600 hover:underline"
                  >
                    Manage options
                  </button>
                )}
              </div>
              <select
                required
                value={form.section}
                onChange={(e) => setForm({ ...form, section: e.target.value })}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-blue-500"
              >
                <option value="">-- Select Section --</option>
                {mergeUniqueSections(
                  isTeacher ? managedSections : configuredSections,
                  form.section ? [form.section] : []
                ).map((sec) => (
                  <option key={sec} value={sec}>
                    {formatSectionDisplay(sec)}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Email Address *
              </label>
              <input
                type="email"
                value={form.email}
                onChange={(e) => setForm({ ...form, email: e.target.value })}
                placeholder="student@university.edu"
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            </div>

            <div className="sm:col-span-2">
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Registration Date *
              </label>
              <input
                type="date"
                value={form.registration_date}
                onChange={(e) => setForm({ ...form, registration_date: e.target.value })}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            </div>

            {editingStudent && !isTeacher && (
              <div className="sm:col-span-2">
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Account Status
                </label>
                <select
                  value={form.is_active ? 'active' : 'inactive'}
                  onChange={(e) => setForm({ ...form, is_active: e.target.value === 'active' })}
                  className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-blue-500"
                >
                  <option value="active">Active</option>
                  <option value="inactive">Inactive</option>
                </select>
              </div>
            )}
          </div>

          {(!editingStudent || !isTeacher) && subjects.length > 0 && (
            <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 space-y-2">
              <label className="block text-xs font-semibold text-slate-700">
                {isTeacher
                  ? 'Enroll in Assigned Subject(s) *'
                  : 'Enrolled Subjects (Optional multi-subject association)'}
              </label>
              <div className="flex flex-wrap gap-2">
                {subjects.map((subj) => {
                  const checked = form.subject_ids.includes(subj.id);
                  return (
                    <label
                      key={subj.id}
                      className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg border text-xs cursor-pointer transition-colors ${
                        checked
                          ? 'bg-blue-50 border-blue-400 text-blue-800 font-semibold'
                          : 'bg-white border-slate-300 text-slate-600'
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => toggleSubjectSelection(subj.id)}
                        className="rounded border-slate-300 text-blue-600 focus:ring-blue-500"
                      />
                      <span>{subj.name}</span>
                    </label>
                  );
                })}
              </div>
            </div>
          )}

          <label className="flex items-start gap-2.5 p-3 rounded-xl bg-slate-50 border border-slate-200 cursor-pointer">
            <input
              type="checkbox"
              checked={form.biometric_consent}
              onChange={(e) => setForm({ ...form, biometric_consent: e.target.checked })}
              className="mt-0.5 rounded border-slate-300 text-blue-600 focus:ring-blue-500"
            />
            <span className="text-xs text-slate-600">
              Student has given informed consent to capture and process facial biometric embeddings
              for attendance verification.
            </span>
          </label>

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
              {saving
                ? 'Saving...'
                : editingStudent
                ? 'Update Student'
                : 'Create Student'}
            </button>
          </div>
        </form>
      </Modal>

      {/* Student Details Modal */}
      <Modal
        isOpen={Boolean(viewingStudent)}
        onClose={() => setViewingStudent(null)}
        title="Student Details"
      >
        {viewingStudent && (
          <div className="space-y-4">
            <div className="flex items-center justify-between p-4 rounded-2xl bg-slate-50 border border-slate-200">
              <div>
                <h3 className="text-lg font-bold text-slate-900">{viewingStudent.full_name}</h3>
                <p className="text-xs font-mono text-slate-500">{viewingStudent.student_id}</p>
              </div>
              <StatusBadge
                variant={viewingStudent.face_samples_count > 0 ? 'success' : 'warning'}
              >
                {viewingStudent.face_samples_count} face sample(s)
              </StatusBadge>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-sm">
              <div className="p-3 rounded-xl border border-slate-200">
                <p className="text-xs text-slate-500">Student ID / Roll Number</p>
                <p className="font-mono font-semibold text-slate-900 mt-0.5">
                  {viewingStudent.student_id}
                </p>
              </div>
              <div className="p-3 rounded-xl border border-slate-200">
                <p className="text-xs text-slate-500">Full Name</p>
                <p className="font-semibold text-slate-900 mt-0.5">{viewingStudent.full_name}</p>
              </div>
              <div className="p-3 rounded-xl border border-slate-200">
                <p className="text-xs text-slate-500">Department</p>
                <p className="font-semibold text-slate-900 mt-0.5">{viewingStudent.department}</p>
              </div>
              <div className="p-3 rounded-xl border border-slate-200">
                <p className="text-xs text-slate-500">Course</p>
                <p className="font-semibold text-slate-900 mt-0.5">{viewingStudent.course}</p>
              </div>
              <div className="p-3 rounded-xl border border-slate-200">
                <p className="text-xs text-slate-500">Semester</p>
                <p className="font-semibold text-slate-900 mt-0.5">{viewingStudent.semester}</p>
              </div>
              <div className="p-3 rounded-xl border border-slate-200">
                <p className="text-xs text-slate-500">Section (SEC)</p>
                <div className="flex items-center gap-2 mt-1">
                  <select
                    value={quickSection || viewingStudent.section || 'A'}
                    onChange={(e) => setQuickSection(e.target.value)}
                    className="flex-1 px-2.5 py-1 rounded-lg border border-slate-300 text-xs font-semibold text-blue-700 bg-white"
                  >
                    {mergeUniqueSections(
                      isTeacher ? managedSections : configuredSections,
                      viewingStudent.section ? [viewingStudent.section] : []
                    ).map((sec) => (
                      <option key={sec} value={sec}>
                        {formatSectionDisplay(sec)}
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    disabled={
                      assigningSection ||
                      (quickSection || viewingStudent.section || '').trim().toUpperCase() ===
                        (viewingStudent.section || '').trim().toUpperCase()
                    }
                    onClick={handleQuickAssignSection}
                    className="px-2.5 py-1 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-[11px] font-semibold disabled:opacity-50"
                  >
                    {assigningSection ? 'Saving...' : 'Apply'}
                  </button>
                </div>
              </div>
              <div className="p-3 rounded-xl border border-slate-200">
                <p className="text-xs text-slate-500">Email</p>
                <p className="font-medium text-slate-900 mt-0.5 break-all">
                  {viewingStudent.email}
                </p>
              </div>
              <div className="p-3 rounded-xl border border-slate-200">
                <p className="text-xs text-slate-500">Registration Date</p>
                <p className="font-medium text-slate-900 mt-0.5">
                  {viewingStudent.registration_date}
                </p>
              </div>
              <div className="p-3 rounded-xl border border-slate-200 sm:col-span-2">
                <p className="text-xs text-slate-500">
                  {isTeacher ? 'Assigned Subject Enrollment' : 'Enrolled Subjects'}
                </p>
                {(viewingStudent.enrolled_subjects || []).length > 0 ? (
                  <div className="flex flex-wrap gap-1.5 mt-1.5">
                    {viewingStudent.enrolled_subjects.map((sub) => (
                      <span
                        key={sub.subject_id}
                        className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium bg-blue-50 text-blue-700 border border-blue-200"
                      >
                        {sub.subject_name}
                        {sub.subject_code ? ` (${sub.subject_code})` : ''}
                        <button
                          type="button"
                          onClick={() => handleRemoveEnrollment(viewingStudent, sub)}
                          title={`Remove from ${sub.subject_name}`}
                          className="text-blue-400 hover:text-rose-600"
                        >
                          <X className="w-3 h-3" />
                        </button>
                      </span>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-slate-400 mt-1">No active subject enrollment</p>
                )}
              </div>
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => {
                  const target = viewingStudent;
                  setViewingStudent(null);
                  openEditModal(target);
                }}
                className="px-4 py-2 rounded-xl border border-slate-300 text-sm font-medium text-slate-700 hover:bg-slate-50"
              >
                Edit Student
              </button>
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

      {/* Configure Section Options Modal */}
      <Modal
        isOpen={sectionModalOpen}
        onClose={() => setSectionModalOpen(false)}
        title="Configure Section Options"
      >
        <form onSubmit={handleSaveSectionOptions} className="space-y-4">
          <p className="text-xs text-slate-500">
            Add, rename, or remove Section (SEC) dropdown options used during student registration,
            editing, and attendance filtering.
          </p>

          {sectionModalError && (
            <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{sectionModalError}</span>
            </div>
          )}

          <div className="flex gap-2">
            <input
              type="text"
              value={newSectionInput}
              onChange={(e) => setNewSectionInput(e.target.value)}
              placeholder="Add new section (e.g., G, Honors)"
              maxLength={32}
              className="flex-1 px-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
            <button
              type="button"
              onClick={handleAddDraftSection}
              className="inline-flex items-center gap-1 px-3.5 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold"
            >
              <Plus className="w-4 h-4" />
              Add
            </button>
          </div>

          <div className="space-y-2 max-h-60 overflow-y-auto pr-1">
            {draftSections.map((sec, idx) => (
              <div key={idx} className="flex items-center gap-2">
                <input
                  type="text"
                  value={sec}
                  onChange={(e) => handleEditDraftSection(idx, e.target.value)}
                  maxLength={32}
                  className="flex-1 px-3 py-1.5 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                />
                <button
                  type="button"
                  onClick={() => handleRemoveDraftSection(idx)}
                  disabled={draftSections.length <= 1}
                  title="Remove section"
                  className="p-2 rounded-xl text-slate-400 hover:text-rose-600 hover:bg-rose-50 disabled:opacity-40"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
            ))}
          </div>

          <div className="flex items-center justify-between pt-2">
            <button
              type="button"
              onClick={() => {
                setDraftSections([...DEFAULT_SECTION_OPTIONS]);
                setSectionModalError('');
              }}
              className="text-xs font-semibold text-slate-500 hover:text-slate-800"
            >
              Reset Defaults
            </button>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => setSectionModalOpen(false)}
                className="px-4 py-2 rounded-xl border border-slate-300 text-sm font-medium text-slate-700 hover:bg-slate-50"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={savingSections}
                className="px-5 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 disabled:opacity-60 text-white text-sm font-semibold"
              >
                {savingSections ? 'Saving...' : 'Save Sections'}
              </button>
            </div>
          </div>
        </form>
      </Modal>
    </div>
  );
}
