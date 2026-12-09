import React, { useEffect, useState } from 'react';
import {
  Activity,
  AlertCircle,
  Calendar,
  CheckCircle2,
  Cpu,
  Filter,
  RefreshCw,
  ShieldAlert,
  Trash2,
} from 'lucide-react';
import { api } from '../api/client';
import { useAuth } from '../context/AuthContext';
import StatCard from '../components/StatCard';
import StatusBadge from '../components/StatusBadge';

export default function RecognitionLogsPage() {
  const { isTeacher } = useAuth();
  const [logs, setLogs] = useState([]);
  const [total, setTotal] = useState(0);
  const [perf, setPerf] = useState(null);
  const [subjects, setSubjects] = useState([]);
  const [teachers, setTeachers] = useState([]);

  const [logDate, setLogDate] = useState('');
  const [subjectId, setSubjectId] = useState('');
  const [teacherId, setTeacherId] = useState('');
  const [outcomeFilter, setOutcomeFilter] = useState('all'); // 'all' | 'known' | 'unknown'
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [feedback, setFeedback] = useState('');

  useEffect(() => {
    if (!isTeacher) {
      api.listSubjects(false).then((res) => setSubjects(res.items || [])).catch(() => {});
      api.listTeachers({}).then((res) => setTeachers(res.items || [])).catch(() => {});
    }
  }, [isTeacher]);

  const loadData = async () => {
    setLoading(true);
    setError('');
    try {
      const params = { limit: 200 };
      if (logDate) params.log_date = logDate;
      if (subjectId) params.subject_id = subjectId;
      if (teacherId) params.teacher_id = teacherId;
      if (outcomeFilter === 'known') params.is_unknown = 'false';
      if (outcomeFilter === 'unknown') params.is_unknown = 'true';

      const [logRes, perfRes] = await Promise.all([
        api.getRecognitionLogs(params),
        api.getRecognitionPerformance(),
      ]);
      setLogs(logRes.items || []);
      setTotal(logRes.total || 0);
      setPerf(perfRes);
    } catch (err) {
      setError(err.message || 'Failed to load recognition logs.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [logDate, subjectId, teacherId, outcomeFilter]);

  const handleDeleteLog = async (log) => {
    if (!window.confirm(`Delete recognition log #${log.id}?`)) {
      return;
    }
    setError('');
    try {
      await api.deleteRecognitionLog(log.id);
      setFeedback(`Deleted recognition log #${log.id}.`);
      await loadData();
    } catch (err) {
      setError(err.message || 'Failed to delete recognition log.');
    }
  };

  const handleClearAll = async () => {
    if (
      !window.confirm(
        'Clear ALL AI recognition logs? Marked attendance records will NOT be affected.'
      )
    ) {
      return;
    }
    setError('');
    try {
      const res = await api.clearRecognitionLogs();
      setFeedback(res?.message || 'Cleared all recognition logs.');
      await loadData();
    } catch (err) {
      setError(err.message || 'Failed to clear recognition logs.');
    }
  };

  const resetFilters = () => {
    setLogDate('');
    setSubjectId('');
    setTeacherId('');
    setOutcomeFilter('all');
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">AI Recognition Logs</h1>
          <p className="text-sm text-slate-500">
            Real-time telemetry, cosine similarity scores, liveness outcomes, and security audit trail.
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          <button
            type="button"
            onClick={loadData}
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            Refresh
          </button>
          {!isTeacher && total > 0 && (
            <button
              type="button"
              onClick={handleClearAll}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold shadow-sm"
            >
              <Trash2 className="w-3.5 h-3.5" />
              Clear All Logs
            </button>
          )}
        </div>
      </div>

      {perf && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <StatCard
            title="Total Logs"
            value={perf.total_recognitions_logged}
            subtitle={`Avg latency ${perf.avg_processing_time_ms} ms`}
            icon={Activity}
            accent="blue"
          />
          <StatCard
            title="Known Matches"
            value={perf.known_match_count}
            subtitle={`${perf.recognition_model} (${perf.embedding_dimension}-D)`}
            icon={CheckCircle2}
            accent="emerald"
          />
          <StatCard
            title="Unknown / Liveness Alerts"
            value={perf.unknown_detection_count}
            subtitle={`Threshold ${perf.similarity_threshold}`}
            icon={ShieldAlert}
            accent="rose"
          />
          <StatCard
            title="Stored Embeddings"
            value={perf.enrolled_embeddings_count}
            subtitle={`${perf.enrolled_students_count} face-enrolled students`}
            icon={Cpu}
            accent="amber"
          />
        </div>
      )}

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

      {/* Filters */}
      <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-sm grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
        <div className="relative">
          <Calendar className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="date"
            value={logDate}
            onChange={(e) => setLogDate(e.target.value)}
            className="w-full pl-9 pr-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
        </div>

        {!isTeacher && (
          <>
            <select
              value={subjectId}
              onChange={(e) => setSubjectId(e.target.value)}
              className="px-3 py-2 rounded-xl border border-slate-300 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-blue-500"
            >
              <option value="">All Subjects</option>
              {subjects.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>

            <select
              value={teacherId}
              onChange={(e) => setTeacherId(e.target.value)}
              className="px-3 py-2 rounded-xl border border-slate-300 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-blue-500"
            >
              <option value="">All Teachers</option>
              {teachers.map((t) => (
                <option key={t.id} value={t.teacher_id}>
                  {t.full_name} ({t.teacher_id})
                </option>
              ))}
            </select>
          </>
        )}

        <select
          value={outcomeFilter}
          onChange={(e) => setOutcomeFilter(e.target.value)}
          className="px-3 py-2 rounded-xl border border-slate-300 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-blue-500"
        >
          <option value="all">All Outcomes ({total})</option>
          <option value="known">Recognized Only</option>
          <option value="unknown">Unknown / Liveness Failed</option>
        </select>

        <button
          type="button"
          onClick={resetFilters}
          className="inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-xl border border-slate-300 text-xs font-semibold text-slate-600 hover:bg-slate-50"
        >
          <Filter className="w-4 h-4" />
          Reset Filters
        </button>
      </div>

      {/* Logs Table */}
      <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm overflow-hidden">
        {loading ? (
          <div className="p-10 text-center text-sm text-slate-500">Loading recognition logs...</div>
        ) : logs.length === 0 ? (
          <div className="p-12 text-center text-sm text-slate-400">
            No recognition events found matching your filters.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-5 py-3">Timestamp</th>
                  <th className="px-5 py-3">Subject</th>
                  <th className="px-5 py-3">Teacher</th>
                  <th className="px-5 py-3">Outcome</th>
                  <th className="px-5 py-3">Matched Student</th>
                  <th className="px-5 py-3">Similarity</th>
                  <th className="px-5 py-3">Latency</th>
                  {!isTeacher && <th className="px-5 py-3 text-right">Action</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {logs.map((log) => (
                  <tr key={log.id} className="hover:bg-slate-50/70">
                    <td className="px-5 py-3 text-xs text-slate-500 whitespace-nowrap">
                      {new Date(log.timestamp).toLocaleString()}
                    </td>
                    <td className="px-5 py-3 font-medium text-slate-800">{log.subject || '—'}</td>
                    <td className="px-5 py-3 text-xs text-slate-600">
                      {log.teacher_name
                        ? `${log.teacher_name} (${log.teacher_id})`
                        : 'Admin / System'}
                    </td>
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
                    {!isTeacher && (
                      <td className="px-5 py-3 text-right">
                        <button
                          type="button"
                          onClick={() => handleDeleteLog(log)}
                          title="Delete log"
                          className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </td>
                    )}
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
