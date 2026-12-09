import React from 'react';
import { Link } from 'react-router-dom';
import { BookOpen, KeyRound, Mail, ShieldCheck, UserCircle2 } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import StatusBadge from '../components/StatusBadge';

export default function TeacherProfilePage() {
  const { user } = useAuth();
  const assignedSubjects =
    user?.assigned_subjects && user.assigned_subjects.length > 0
      ? user.assigned_subjects
      : user?.assignment
      ? [user.assignment]
      : [];

  return (
    <div className="space-y-6 max-w-3xl">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Faculty Profile</h1>
        <p className="text-sm text-slate-500">
          Your faculty identity, assigned subjects, and account security status.
        </p>
      </div>

      <div className="bg-white rounded-2xl border border-slate-200/80 p-6 shadow-sm space-y-5">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-5 border-b border-slate-100">
          <div className="flex items-center gap-4">
            <div className="w-14 h-14 rounded-2xl bg-blue-600 text-white flex items-center justify-center font-bold text-xl shadow-md shadow-blue-600/20">
              {(user?.full_name || 'T')[0].toUpperCase()}
            </div>
            <div>
              <h2 className="text-xl font-bold text-slate-900">{user?.full_name}</h2>
              <p className="text-xs font-mono text-slate-500 mt-0.5">{user?.teacher_id}</p>
            </div>
          </div>
          <StatusBadge variant={user?.is_active ? 'success' : 'danger'}>
            {user?.is_active ? 'Active Faculty Account' : 'Deactivated'}
          </StatusBadge>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-sm">
          <div className="p-4 rounded-xl bg-slate-50 border border-slate-200">
            <div className="flex items-center gap-1.5 text-xs text-slate-500 font-semibold">
              <UserCircle2 className="w-4 h-4 text-blue-600" />
              Teacher ID
            </div>
            <p className="font-mono font-bold text-slate-900 mt-1">{user?.teacher_id}</p>
          </div>
          <div className="p-4 rounded-xl bg-slate-50 border border-slate-200">
            <div className="flex items-center gap-1.5 text-xs text-slate-500 font-semibold">
              <Mail className="w-4 h-4 text-blue-600" />
              Email Address
            </div>
            <p className="font-medium text-slate-900 mt-1 break-all">{user?.email}</p>
          </div>
        </div>

        <div className="p-4 rounded-xl bg-blue-50/60 border border-blue-200 space-y-2">
          <div className="flex items-center gap-1.5 text-xs font-semibold text-blue-900">
            <BookOpen className="w-4 h-4 text-blue-600" />
            Assigned Subjects ({assignedSubjects.length})
          </div>
          {assignedSubjects.length > 0 ? (
            <div className="flex flex-wrap gap-2 pt-1">
              {assignedSubjects.map((sub) => (
                <StatusBadge key={sub.subject_id} variant="info">
                  {sub.subject_name}
                  {sub.subject_code ? ` (${sub.subject_code})` : ''}
                </StatusBadge>
              ))}
            </div>
          ) : (
            <p className="text-xs text-slate-600">
              No active subjects assigned yet. Contact the Administrator.
            </p>
          )}
          <p className="text-[11px] text-slate-500 pt-1">
            Only the Administrator can add or modify your assigned subjects.
          </p>
        </div>

        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pt-3 border-t border-slate-100">
          <div className="flex items-center gap-2 text-xs text-slate-600">
            <ShieldCheck className="w-4 h-4 text-emerald-600" />
            <span>
              {user?.must_change_password
                ? 'Temporary password active — please change it now.'
                : 'Personal password active and securely hashed.'}
            </span>
          </div>
          <Link
            to="/teacher/change-password"
            className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold self-start sm:self-auto"
          >
            <KeyRound className="w-3.5 h-3.5" />
            Change Password
          </Link>
        </div>
      </div>
    </div>
  );
}
