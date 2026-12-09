import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Activity,
  AlertCircle,
  CheckCircle2,
  Cpu,
  KeyRound,
  Layers,
  Plus,
  RefreshCw,
  Sliders,
  Trash2,
  UserCog,
  X,
} from 'lucide-react';
import { api } from '../api/client';
import { useAuth } from '../context/AuthContext';
import StatusBadge from '../components/StatusBadge';

export default function SettingsPage() {
  const { admin, refreshProfile } = useAuth();

  // Profile form
  const [fullName, setFullName] = useState(admin?.full_name || '');
  const [email, setEmail] = useState(admin?.email || '');
  const [profileSaving, setProfileSaving] = useState(false);

  // Password form
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [passwordSaving, setPasswordSaving] = useState(false);

  // AI settings
  const [threshold, setThreshold] = useState(0.62);
  const [livenessEnabled, setLivenessEnabled] = useState(false);
  const [minFaceSize, setMinFaceSize] = useState(50);
  const [consecutiveFrames, setConsecutiveFrames] = useState(3);
  const [aiSaving, setAiSaving] = useState(false);

  // Configurable student section options
  const [sectionOptions, setSectionOptions] = useState(['A', 'B', 'C', 'D', 'E', 'F', 'Other']);
  const [newSectionName, setNewSectionName] = useState('');
  const [sectionsSaving, setSectionsSaving] = useState(false);

  // Recognition performance & logs
  const [perf, setPerf] = useState(null);
  const [logs, setLogs] = useState([]);
  const [logFilter, setLogFilter] = useState('all');

  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  const loadSettingsAndTelemetry = async (filterVal = logFilter) => {
    try {
      const logParams = { limit: 20 };
      if (filterVal === 'known') logParams.is_unknown = 'false';
      if (filterVal === 'unknown') logParams.is_unknown = 'true';

      const [aiSettings, perfData, logData, secData] = await Promise.all([
        api.getAiSettings(),
        api.getRecognitionPerformance(),
        api.getRecognitionLogs(logParams),
        api.getSectionOptions(),
      ]);
      setThreshold(aiSettings.similarity_threshold);
      setLivenessEnabled(Boolean(aiSettings.liveness_enabled));
      setMinFaceSize(aiSettings.min_face_size_px);
      setConsecutiveFrames(aiSettings.consecutive_frames_required ?? 3);
      setPerf(perfData);
      setLogs(logData.items);
      if (Array.isArray(secData?.options) && secData.options.length > 0) {
        setSectionOptions(secData.options);
      }
    } catch (err) {
      setError(err.message || 'Failed to load AI configuration.');
    }
  };

  useEffect(() => {
    if (admin) {
      setFullName(admin.full_name);
      setEmail(admin.email);
    }
    loadSettingsAndTelemetry(logFilter);
  }, [admin, logFilter]);

  const handleProfileSubmit = async (e) => {
    e.preventDefault();
    setMessage('');
    setError('');
    if (fullName.trim().length < 2) {
      setError('Full name must be at least 2 characters.');
      return;
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
      setError('Please enter a valid admin email address.');
      return;
    }
    setProfileSaving(true);
    try {
      await api.updateProfile({ full_name: fullName.trim(), email: email.trim() });
      await refreshProfile();
      setMessage('Admin profile updated successfully.');
    } catch (err) {
      setError(err.message || 'Failed to update profile.');
    } finally {
      setProfileSaving(false);
    }
  };

  const handlePasswordSubmit = async (e) => {
    e.preventDefault();
    setMessage('');
    setError('');
    if (newPassword.length < 8) {
      setError('New password must be at least 8 characters long.');
      return;
    }
    if (newPassword !== confirmPassword) {
      setError('New password and confirmation do not match.');
      return;
    }
    setPasswordSaving(true);
    try {
      await api.changePassword({
        current_password: currentPassword,
        new_password: newPassword,
      });
      setCurrentPassword('');
      setNewPassword('');
      setConfirmPassword('');
      setMessage('Admin password updated successfully.');
    } catch (err) {
      setError(err.message || 'Failed to change password.');
    } finally {
      setPasswordSaving(false);
    }
  };

  const handleAiSettingsSubmit = async (e) => {
    e.preventDefault();
    setMessage('');
    setError('');
    setAiSaving(true);
    try {
      await api.updateAiSettings({
        similarity_threshold: Number(threshold),
        liveness_enabled: Boolean(livenessEnabled),
        min_face_size_px: Number(minFaceSize),
        consecutive_frames_required: Number(consecutiveFrames),
      });
      setMessage('AI recognition settings saved.');
      await loadSettingsAndTelemetry();
    } catch (err) {
      setError(err.message || 'Failed to update AI settings.');
    } finally {
      setAiSaving(false);
    }
  };

  const handleAddSectionOption = () => {
    const clean = newSectionName.trim();
    if (!clean) return;
    if (sectionOptions.some((s) => s.toUpperCase() === clean.toUpperCase())) {
      setError(`Section "${clean}" is already in the list.`);
      return;
    }
    setError('');
    setSectionOptions([...sectionOptions, clean]);
    setNewSectionName('');
  };

  const handleSaveSectionOptions = async (e) => {
    e.preventDefault();
    setMessage('');
    setError('');
    const cleaned = sectionOptions.map((s) => s.trim()).filter(Boolean);
    if (cleaned.length === 0) {
      setError('At least one section option is required.');
      return;
    }
    setSectionsSaving(true);
    try {
      const res = await api.updateSectionOptions(cleaned);
      setSectionOptions(res.options);
      setMessage('Student section options updated successfully.');
    } catch (err) {
      setError(err.message || 'Failed to update section options.');
    } finally {
      setSectionsSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Admin Settings & AI Telemetry</h1>
        <p className="text-sm text-slate-500">
          Manage administrator profile, password security, recognition thresholds, and system logs.
        </p>
      </div>

      {message && (
        <div className="p-3.5 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-700 text-sm flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{message}</span>
        </div>
      )}

      {error && (
        <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-sm flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Profile Card */}
        <form
          onSubmit={handleProfileSubmit}
          className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-sm space-y-4"
        >
          <div className="flex items-center gap-2">
            <UserCog className="w-5 h-5 text-blue-600" />
            <h2 className="text-base font-semibold text-slate-900">Admin Profile</h2>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">Username</label>
            <input
              type="text"
              value={admin?.username || ''}
              disabled
              className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-slate-100 text-sm text-slate-500"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">Full Name</label>
            <input
              type="text"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">Email</label>
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>

          <button
            type="submit"
            disabled={profileSaving}
            className="w-full py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-sm font-semibold"
          >
            {profileSaving ? 'Saving...' : 'Update Profile'}
          </button>
        </form>

        {/* Password Card */}
        <form
          onSubmit={handlePasswordSubmit}
          className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-sm space-y-4"
        >
          <div className="flex items-center gap-2">
            <KeyRound className="w-5 h-5 text-blue-600" />
            <h2 className="text-base font-semibold text-slate-900">Change Password</h2>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">
              Current Password
            </label>
            <input
              type="password"
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              required
              className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">
              New Password (min 8 chars)
            </label>
            <input
              type="password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              required
              className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">
              Confirm New Password
            </label>
            <input
              type="password"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              required
              className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>

          <button
            type="submit"
            disabled={passwordSaving}
            className="w-full py-2.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-sm font-semibold"
          >
            {passwordSaving ? 'Updating...' : 'Change Password'}
          </button>
        </form>

        {/* AI Engine Tuning Card */}
        <form
          onSubmit={handleAiSettingsSubmit}
          className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-sm space-y-4"
        >
          <div className="flex items-center gap-2">
            <Sliders className="w-5 h-5 text-blue-600" />
            <h2 className="text-base font-semibold text-slate-900">AI Recognition Tuning</h2>
          </div>

          <div>
            <div className="flex justify-between text-xs font-semibold text-slate-700 mb-1">
              <span>Cosine Similarity Threshold</span>
              <span className="font-mono text-blue-600">{threshold}</span>
            </div>
            <input
              type="range"
              min="0.40"
              max="0.90"
              step="0.01"
              value={threshold}
              onChange={(e) => setThreshold(parseFloat(e.target.value))}
              className="w-full accent-blue-600"
            />
            <p className="text-[11px] text-slate-500 mt-1">
              Higher threshold = stricter matching (fewer false positives). Recommended: 0.60–0.68.
            </p>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">
              Minimum Face Size (px)
            </label>
            <input
              type="number"
              min="30"
              max="300"
              value={minFaceSize}
              onChange={(e) => setMinFaceSize(Number(e.target.value))}
              className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">
              Consecutive Frames Required (Live Attendance)
            </label>
            <input
              type="number"
              min="1"
              max="10"
              value={consecutiveFrames}
              onChange={(e) => setConsecutiveFrames(Number(e.target.value))}
              className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
            <p className="text-[11px] text-slate-500 mt-1">
              Student must match across this many consecutive frames before auto-marking attendance.
            </p>
          </div>

          <label className="flex items-start gap-2.5 p-3 rounded-xl bg-slate-50 border border-slate-200 cursor-pointer">
            <input
              type="checkbox"
              checked={livenessEnabled}
              onChange={(e) => setLivenessEnabled(e.target.checked)}
              className="mt-0.5 rounded border-slate-300 text-blue-600"
            />
            <span className="text-xs text-slate-700">
              Enable MediaPipe liveness detection by default on Live Attendance sessions.
            </span>
          </label>

          <button
            type="submit"
            disabled={aiSaving}
            className="w-full py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-sm font-semibold"
          >
            {aiSaving ? 'Saving...' : 'Save AI Settings'}
          </button>
        </form>
      </div>

      {/* Configurable Student Section Options */}
      <form
        onSubmit={handleSaveSectionOptions}
        className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-sm space-y-4"
      >
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Layers className="w-5 h-5 text-blue-600" />
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                Configurable Student Section (SEC) Options
              </h2>
              <p className="text-xs text-slate-500">
                Manage the dropdown options available when registering, editing, or filtering
                students.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setSectionOptions(['A', 'B', 'C', 'D', 'E', 'F', 'Other'])}
            className="text-xs font-semibold text-slate-500 hover:text-slate-800 self-start sm:self-auto"
          >
            Reset Defaults
          </button>
        </div>

        <div className="flex flex-wrap gap-2">
          {sectionOptions.map((sec, idx) => (
            <div
              key={`${sec}-${idx}`}
              className="inline-flex items-center gap-1.5 pl-3 pr-1.5 py-1.5 rounded-xl bg-slate-50 border border-slate-200 text-xs font-semibold text-slate-800"
            >
              <span>{sec === 'Other' ? 'Other' : `Section ${sec}`}</span>
              <button
                type="button"
                disabled={sectionOptions.length <= 1}
                onClick={() => setSectionOptions(sectionOptions.filter((_, i) => i !== idx))}
                className="p-0.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 disabled:opacity-40"
                title={`Remove ${sec}`}
              >
                <X className="w-3.5 h-3.5" />
              </button>
            </div>
          ))}
        </div>

        <div className="flex flex-col sm:flex-row gap-2.5">
          <div className="flex flex-1 gap-2">
            <input
              type="text"
              value={newSectionName}
              onChange={(e) => setNewSectionName(e.target.value)}
              placeholder="Add new section (e.g., G, Evening)"
              maxLength={32}
              className="flex-1 px-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
            <button
              type="button"
              onClick={handleAddSectionOption}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700"
            >
              <Plus className="w-4 h-4" />
              Add Option
            </button>
          </div>
          <button
            type="submit"
            disabled={sectionsSaving}
            className="px-5 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 disabled:opacity-60 text-white text-sm font-semibold"
          >
            {sectionsSaving ? 'Saving...' : 'Save Section Options'}
          </button>
        </div>
      </form>

      {/* Recognition Performance Info */}
      {perf && (
        <div className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-sm">
          <div className="flex items-center gap-2 mb-4">
            <Cpu className="w-5 h-5 text-blue-600" />
            <h2 className="text-base font-semibold text-slate-900">
              Recognition Engine Performance
            </h2>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-4 text-sm">
            <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
              <p className="text-xs text-slate-500">Model</p>
              <p className="font-semibold text-slate-900 mt-0.5">{perf.recognition_model}</p>
            </div>
            <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
              <p className="text-xs text-slate-500">Embedding Dim</p>
              <p className="font-semibold text-slate-900 mt-0.5">{perf.embedding_dimension}-D</p>
            </div>
            <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
              <p className="text-xs text-slate-500">Avg Latency</p>
              <p className="font-semibold text-slate-900 mt-0.5">{perf.avg_processing_time_ms} ms</p>
            </div>
            <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
              <p className="text-xs text-slate-500">Total Logs</p>
              <p className="font-semibold text-slate-900 mt-0.5">{perf.total_recognitions_logged}</p>
            </div>
            <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
              <p className="text-xs text-slate-500">Known / Unknown</p>
              <p className="font-semibold text-slate-900 mt-0.5">
                {perf.known_match_count} / {perf.unknown_detection_count}
              </p>
            </div>
            <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
              <p className="text-xs text-slate-500">Stored Embeddings</p>
              <p className="font-semibold text-slate-900 mt-0.5">
                {perf.enrolled_embeddings_count} ({perf.enrolled_students_count} students)
              </p>
            </div>
          </div>
        </div>
      )}

      {/* Recognition Logs */}
      <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-100 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Activity className="w-4 h-4 text-blue-600" />
            <h2 className="text-base font-semibold text-slate-900">Recent AI Recognition Logs</h2>
          </div>
          <div className="flex items-center gap-2">
            <select
              value={logFilter}
              onChange={(e) => setLogFilter(e.target.value)}
              className="px-3 py-1.5 rounded-xl border border-slate-300 text-xs bg-white focus:outline-none focus:ring-2 focus:ring-blue-500"
            >
              <option value="all">All Outcomes</option>
              <option value="known">Recognized Only</option>
              <option value="unknown">Unknown / Liveness Failed</option>
            </select>
            <button
              type="button"
              onClick={() => loadSettingsAndTelemetry(logFilter)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-slate-300 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              Refresh
            </button>
            <Link
              to="/recognition-logs"
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl bg-blue-50 text-blue-700 hover:bg-blue-100 text-xs font-semibold"
            >
              Full Logs →
            </Link>
            {logs.length > 0 && (
              <button
                type="button"
                onClick={async () => {
                  if (!window.confirm('Clear all AI recognition logs? Attendance records remain untouched.')) return;
                  try {
                    const res = await api.clearRecognitionLogs();
                    setMessage(res?.message || 'Recognition logs cleared.');
                    await loadSettingsAndTelemetry(logFilter);
                  } catch (err) {
                    setError(err.message || 'Failed to clear logs.');
                  }
                }}
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl bg-rose-50 text-rose-700 hover:bg-rose-100 text-xs font-semibold"
              >
                <Trash2 className="w-3.5 h-3.5" />
                Clear
              </button>
            )}
          </div>
        </div>
        {logs.length === 0 ? (
          <div className="p-8 text-center text-sm text-slate-400">
            No recognition events logged yet.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-5 py-3">Timestamp</th>
                  <th className="px-5 py-3">Subject</th>
                  <th className="px-5 py-3">Outcome</th>
                  <th className="px-5 py-3">Matched Student</th>
                  <th className="px-5 py-3">Similarity</th>
                  <th className="px-5 py-3">Latency</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {logs.map((log) => (
                  <tr key={log.id} className="hover:bg-slate-50/70">
                    <td className="px-5 py-3 text-xs text-slate-500">
                      {new Date(log.timestamp).toLocaleString()}
                    </td>
                    <td className="px-5 py-3 font-medium text-slate-800">{log.subject || '—'}</td>
                    <td className="px-5 py-3">
                      <StatusBadge variant={log.is_unknown ? 'danger' : 'success'}>
                        {log.outcome}
                      </StatusBadge>
                    </td>
                    <td className="px-5 py-3 text-slate-700">
                      {log.matched_student_name
                        ? `${log.matched_student_name} (${log.matched_student_id})`
                        : 'Unknown Person'}
                    </td>
                    <td className="px-5 py-3 font-mono text-xs">
                      {(log.similarity_score * 100).toFixed(1)}%
                    </td>
                    <td className="px-5 py-3 font-mono text-xs text-slate-500">
                      {log.processing_time_ms.toFixed(1)} ms
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
