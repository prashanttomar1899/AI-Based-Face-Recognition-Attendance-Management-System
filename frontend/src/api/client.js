const TOKEN_KEY = 'smart_attendance_token';
const ADMIN_KEY = 'smart_attendance_admin';

export function getStoredToken() {
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredAuth(token, admin) {
  localStorage.setItem(TOKEN_KEY, token);
  localStorage.setItem(ADMIN_KEY, JSON.stringify(admin));
}

export function clearStoredAuth() {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(ADMIN_KEY);
}

export function getStoredAdmin() {
  try {
    const raw = localStorage.getItem(ADMIN_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export class ApiError extends Error {
  constructor(message, status, data = null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.data = data;
  }
}

async function request(path, options = {}) {
  const token = getStoredToken();
  const headers = {
    ...(options.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
    ...(options.headers || {}),
  };

  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const response = await fetch(path, {
    ...options,
    credentials: 'include',
    headers,
  });

  if (response.status === 204) {
    return null;
  }

  const contentType = response.headers.get('content-type') || '';
  const isJson = contentType.includes('application/json');
  const payload = isJson ? await response.json() : await response.text();

  if (!response.ok) {
    if (
      response.status === 401 &&
      !path.includes('/api/auth/login') &&
      !path.includes('/api/auth/teacher/login') &&
      !path.includes('/api/auth/setup') &&
      !path.includes('/api/auth/forgot-password') &&
      !path.includes('/api/auth/reset-password')
    ) {
      clearStoredAuth();
      window.dispatchEvent(new CustomEvent('auth:unauthorized'));
    }
    const detail =
      (isJson && (payload.detail || payload.message)) ||
      (typeof payload === 'string' && payload) ||
      `Request failed (${response.status})`;
    const formattedDetail = Array.isArray(detail)
      ? detail.map((e) => `${e.loc?.slice(-1)[0] || 'field'}: ${e.msg}`).join('; ')
      : detail;
    throw new ApiError(formattedDetail, response.status, payload);
  }

  return payload;
}

export const api = {
  // Auth & First-Time Setup & Recovery
  getSetupStatus: () => request('/api/auth/setup-status'),
  setupAdmin: (data) =>
    request('/api/auth/setup', {
      method: 'POST',
      body: JSON.stringify(data),
    }),
  forgotPassword: (email) =>
    request('/api/auth/forgot-password', {
      method: 'POST',
      body: JSON.stringify({ email }),
    }),
  verifyResetToken: (token) =>
    request(`/api/auth/reset-password/verify?token=${encodeURIComponent(token)}`),
  resetPassword: (data) =>
    request('/api/auth/reset-password', {
      method: 'POST',
      body: JSON.stringify(data),
    }),
  login: (username, password, remember_me = false) =>
    request('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ username, password, remember_me }),
    }),
  teacherLogin: (identifier, password, remember_me = false) =>
    request('/api/auth/teacher/login', {
      method: 'POST',
      body: JSON.stringify({ identifier, password, remember_me }),
    }),
  teacherChangePassword: (data) =>
    request('/api/auth/teacher/change-password', {
      method: 'POST',
      body: JSON.stringify(data),
    }),
  logout: () => request('/api/auth/logout', { method: 'POST' }),
  getProfile: () => request('/api/auth/me'),
  updateProfile: (data) =>
    request('/api/auth/profile', { method: 'PUT', body: JSON.stringify(data) }),
  changePassword: (data) =>
    request('/api/auth/change-password', { method: 'POST', body: JSON.stringify(data) }),

  // Dashboard
  getDashboardSummary: (days = 1) => request(`/api/dashboard/summary?days=${days}`),
  getTeacherDashboard: (days = 1, params = {}) => {
    const qs = new URLSearchParams({ days: String(days) });
    if (params.subject_id) qs.append('subject_id', String(params.subject_id));
    return request(`/api/teacher/dashboard?${qs.toString()}`);
  },
  getTeacherSubjects: () => request('/api/teacher/subjects'),

  // Teachers & Subjects (Admin only)
  getNextTeacherId: () => request('/api/teachers/next-id'),
  getTeacherAuditLogs: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') qs.append(k, v);
    });
    return request(`/api/teachers/audit-logs?${qs.toString()}`);
  },
  listTeachers: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') qs.append(k, v);
    });
    return request(`/api/teachers?${qs.toString()}`);
  },
  getTeacher: (id) => request(`/api/teachers/${id}`),
  createTeacher: (data) =>
    request('/api/teachers', { method: 'POST', body: JSON.stringify(data) }),
  updateTeacher: (id, data) =>
    request(`/api/teachers/${id}`, { method: 'PUT', body: JSON.stringify(data) }),
  deactivateTeacher: (id) =>
    request(`/api/teachers/${id}/deactivate`, { method: 'POST' }),
  activateTeacher: (id) =>
    request(`/api/teachers/${id}/activate`, { method: 'POST' }),
  resetTeacherPassword: (id) =>
    request(`/api/teachers/${id}/reset-password`, { method: 'POST' }),
  deleteTeacher: (id) =>
    request(`/api/teachers/${id}`, { method: 'DELETE' }),

  listSubjects: (activeOnly = false) =>
    request(`/api/subjects?active_only=${activeOnly ? 'true' : 'false'}`),
  createSubject: (data) =>
    request('/api/subjects', { method: 'POST', body: JSON.stringify(data) }),
  updateSubject: (id, data) =>
    request(`/api/subjects/${id}`, { method: 'PUT', body: JSON.stringify(data) }),
  updateSubjectTeachers: (subjectId, teacherPks) =>
    request(`/api/subjects/${subjectId}/teachers`, {
      method: 'PUT',
      body: JSON.stringify({ teacher_pks: teacherPks }),
    }),
  removeTeacherFromSubject: (subjectId, teacherPk) =>
    request(`/api/subjects/${subjectId}/teachers/${teacherPk}`, {
      method: 'DELETE',
    }),
  deleteSubject: (id) =>
    request(`/api/subjects/${id}`, { method: 'DELETE' }),

  // Sections
  listSections: (activeOnly = false, assignedOnly = false) =>
    request(
      `/api/sections?active_only=${activeOnly ? 'true' : 'false'}&assigned_only=${
        assignedOnly ? 'true' : 'false'
      }`
    ),
  createSection: (data) =>
    request('/api/sections', { method: 'POST', body: JSON.stringify(data) }),
  updateSection: (id, data) =>
    request(`/api/sections/${id}`, { method: 'PUT', body: JSON.stringify(data) }),
  deleteSection: (id) =>
    request(`/api/sections/${id}`, { method: 'DELETE' }),
  assignStudentSection: (data) =>
    request('/api/sections/assign-student', { method: 'PUT', body: JSON.stringify(data) }),

  // Students
  listStudents: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') qs.append(k, v);
    });
    return request(`/api/students?${qs.toString()}`);
  },
  getAvailableSemesters: () => request('/api/students/semesters'),
  getSectionsBySemester: (semester) =>
    request(`/api/students/sections-by-semester?semester=${encodeURIComponent(semester)}`),
  listCentralStudents: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') qs.append(k, v);
    });
    return request(`/api/students/central?${qs.toString()}`);
  },
  addStudentToMyStudents: (studentPk, subjectId = null) =>
    request(`/api/students/${studentPk}/add-to-my-students`, {
      method: 'POST',
      body: JSON.stringify(subjectId ? { subject_id: Number(subjectId) } : {}),
    }),
  getStudent: (id) => request(`/api/students/${id}`),
  getSectionOptions: () => request('/api/students/sections'),
  updateSectionOptions: (options) =>
    request('/api/students/sections', {
      method: 'PUT',
      body: JSON.stringify({ options }),
    }),
  createStudent: (data) =>
    request('/api/students', { method: 'POST', body: JSON.stringify(data) }),
  enrollExistingStudent: (data) =>
    request('/api/students/enroll-existing', { method: 'POST', body: JSON.stringify(data) }),
  updateStudent: (id, data) =>
    request(`/api/students/${id}`, { method: 'PUT', body: JSON.stringify(data) }),
  deleteStudent: (id, subjectId = null) =>
    request(
      `/api/students/${id}${subjectId ? `?subject_id=${encodeURIComponent(subjectId)}` : ''}`,
      { method: 'DELETE' }
    ),
  removeStudentEnrollment: (studentPk, subjectId) =>
    request(`/api/students/${studentPk}/enrollments/${subjectId}`, { method: 'DELETE' }),
  enrollStudentFaces: (id, data) =>
    request(`/api/students/${id}/enroll-faces`, {
      method: 'POST',
      body: JSON.stringify(data),
    }),
  checkStudentPose: (data) =>
    request('/api/students/check-pose', {
      method: 'POST',
      body: JSON.stringify(data),
    }),
  deleteStudentBiometrics: (id) =>
    request(`/api/students/${id}/biometrics`, { method: 'DELETE' }),

  // Recognition & AI settings
  recognizeFrame: (data, signal = undefined) =>
    request('/api/recognition/recognize', {
      method: 'POST',
      body: JSON.stringify(data),
      signal,
    }),
  startAttendanceSession: (data) =>
    request('/api/recognition/sessions/start', {
      method: 'POST',
      body: JSON.stringify(data),
    }),
  finishAttendanceSession: (data) =>
    request('/api/recognition/sessions/finish', {
      method: 'POST',
      body: JSON.stringify(data),
    }),
  getRecognitionLogs: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') qs.append(k, v);
    });
    return request(`/api/recognition/logs?${qs.toString()}`);
  },
  deleteRecognitionLog: (id) =>
    request(`/api/recognition/logs/${id}`, { method: 'DELETE' }),
  clearRecognitionLogs: () =>
    request('/api/recognition/logs', { method: 'DELETE' }),
  getRecognitionPerformance: () => request('/api/recognition/performance'),
  getAiSettings: () => request('/api/recognition/settings'),
  updateAiSettings: (data) =>
    request('/api/recognition/settings', {
      method: 'PUT',
      body: JSON.stringify(data),
    }),

  // Attendance & Reports
  listAttendance: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') qs.append(k, v);
    });
    return request(`/api/attendance?${qs.toString()}`);
  },
  getAttendanceFilters: () => request('/api/attendance/filters'),
  getAttendanceSummary: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') qs.append(k, v);
    });
    return request(`/api/attendance/summary?${qs.toString()}`);
  },
  updateAttendanceRecord: (id, data) =>
    request(`/api/attendance/${id}`, { method: 'PUT', body: JSON.stringify(data) }),
  deleteAttendanceRecord: (id) =>
    request(`/api/attendance/${id}`, { method: 'DELETE' }),

  downloadAttendanceExport: async (format, params = {}) => {
    const token = getStoredToken();
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') qs.append(k, v);
    });
    const endpoint =
      format === 'excel'
        ? `/api/attendance/export/excel?${qs.toString()}`
        : `/api/attendance/export/csv?${qs.toString()}`;

    const res = await fetch(endpoint, {
      credentials: 'include',
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) {
      throw new ApiError('Failed to export attendance report.', res.status);
    }
    const blob = await res.blob();
    const disposition = res.headers.get('content-disposition') || '';
    const match = disposition.match(/filename="?([^"]+)"?/);
    const filename =
      match?.[1] || `attendance_report.${format === 'excel' ? 'xlsx' : 'csv'}`;

    const url = window.URL.createObjectURL(blob);
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = filename;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    window.URL.revokeObjectURL(url);
  },
};
