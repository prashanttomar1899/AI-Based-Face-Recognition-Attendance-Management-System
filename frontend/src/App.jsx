import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext';
import ProtectedRoute from './components/ProtectedRoute';
import Layout from './components/Layout';
import LoginPage from './pages/LoginPage';
import AdminSetupPage from './pages/AdminSetupPage';
import ForgotPasswordPage from './pages/ForgotPasswordPage';
import ResetPasswordPage from './pages/ResetPasswordPage';
import TeacherLoginPage from './pages/TeacherLoginPage';
import TeacherChangePasswordPage from './pages/TeacherChangePasswordPage';
import DashboardPage from './pages/DashboardPage';
import TeachersPage from './pages/TeachersPage';
import StudentsPage from './pages/StudentsPage';
import FaceRegistrationPage from './pages/FaceRegistrationPage';
import LiveAttendancePage from './pages/LiveAttendancePage';
import AttendanceHistoryPage from './pages/AttendanceHistoryPage';
import ReportsPage from './pages/ReportsPage';
import SettingsPage from './pages/SettingsPage';
import TeacherDashboardPage from './pages/TeacherDashboardPage';
import SubjectsPage from './pages/SubjectsPage';
import SectionsPage from './pages/SectionsPage';
import RecognitionLogsPage from './pages/RecognitionLogsPage';
import TeacherProfilePage from './pages/TeacherProfilePage';

function HomeRedirect() {
  const { isAuthenticated, isTeacher, mustChangePassword, setupRequired, setupLoading } = useAuth();
  if (!isAuthenticated) {
    if (!setupLoading && setupRequired) return <Navigate to="/setup" replace />;
    return <Navigate to="/login" replace />;
  }
  if (isTeacher) {
    return (
      <Navigate
        to={mustChangePassword ? '/teacher/change-password' : '/teacher/dashboard'}
        replace
      />
    );
  }
  return <Navigate to="/dashboard" replace />;
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/setup" element={<AdminSetupPage />} />
          <Route path="/login" element={<LoginPage />} />
          <Route path="/forgot-password" element={<ForgotPasswordPage />} />
          <Route path="/reset-password" element={<ResetPasswordPage />} />
          <Route path="/teacher/login" element={<TeacherLoginPage />} />

          {/* Admin Console Routes */}
          <Route
            path="/"
            element={
              <ProtectedRoute allowedRoles={['admin']}>
                <Layout />
              </ProtectedRoute>
            }
          >
            <Route index element={<Navigate to="/dashboard" replace />} />
            <Route path="dashboard" element={<DashboardPage />} />
            <Route path="teachers" element={<TeachersPage />} />
            <Route path="students" element={<StudentsPage />} />
            <Route path="subjects" element={<SubjectsPage />} />
            <Route path="sections" element={<SectionsPage />} />
            <Route path="face-registration" element={<FaceRegistrationPage />} />
            <Route path="live-attendance" element={<LiveAttendancePage />} />
            <Route path="attendance-history" element={<AttendanceHistoryPage />} />
            <Route path="recognition-logs" element={<RecognitionLogsPage />} />
            <Route path="reports" element={<ReportsPage />} />
            <Route path="settings" element={<SettingsPage />} />
          </Route>

          {/* Teacher Portal Routes (Strict Role & Data Isolation) */}
          <Route
            path="/teacher"
            element={
              <ProtectedRoute allowedRoles={['teacher']} allowPasswordChange>
                <Layout />
              </ProtectedRoute>
            }
          >
            <Route index element={<Navigate to="/teacher/dashboard" replace />} />
            <Route
              path="change-password"
              element={
                <ProtectedRoute allowedRoles={['teacher']} allowPasswordChange>
                  <TeacherChangePasswordPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="dashboard"
              element={
                <ProtectedRoute allowedRoles={['teacher']}>
                  <TeacherDashboardPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="subjects"
              element={
                <ProtectedRoute allowedRoles={['teacher']}>
                  <SubjectsPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="sections"
              element={
                <ProtectedRoute allowedRoles={['teacher']}>
                  <SectionsPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="students"
              element={
                <ProtectedRoute allowedRoles={['teacher']}>
                  <StudentsPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="face-registration"
              element={
                <ProtectedRoute allowedRoles={['teacher']}>
                  <FaceRegistrationPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="live-attendance"
              element={
                <ProtectedRoute allowedRoles={['teacher']}>
                  <LiveAttendancePage />
                </ProtectedRoute>
              }
            />
            <Route
              path="attendance-history"
              element={
                <ProtectedRoute allowedRoles={['teacher']}>
                  <AttendanceHistoryPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="reports"
              element={
                <ProtectedRoute allowedRoles={['teacher']}>
                  <ReportsPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="profile"
              element={
                <ProtectedRoute allowedRoles={['teacher']}>
                  <TeacherProfilePage />
                </ProtectedRoute>
              }
            />
          </Route>

          <Route path="*" element={<HomeRedirect />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
