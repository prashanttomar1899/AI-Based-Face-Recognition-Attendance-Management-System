import React, { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Activity,
  AlertCircle,
  BookOpen,
  Camera,
  CameraOff,
  CheckCircle2,
  Clock,
  Cpu,
  Play,
  ShieldCheck,
  Sparkles,
  Square,
  Upload,
  UserCheck,
  UserX,
  Users,
} from 'lucide-react';
import { api } from '../api/client';
import { useAuth } from '../context/AuthContext';
import StatusBadge from '../components/StatusBadge';

function createSessionId() {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID();
  }
  return `sess-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

function formatDuration(totalSeconds) {
  const secs = Math.max(0, Math.floor(Number(totalSeconds) || 0));
  const hrs = Math.floor(secs / 3600);
  const mins = Math.floor((secs % 3600) / 60);
  const rem = secs % 60;
  if (hrs > 0) return `${hrs}h ${String(mins).padStart(2, '0')}m ${String(rem).padStart(2, '0')}s`;
  if (mins > 0) return `${mins}m ${String(rem).padStart(2, '0')}s`;
  return `${rem}s`;
}

export default function LiveAttendancePage() {
  const { user, isTeacher } = useAuth();
  const initialTeacherSubjects = isTeacher
    ? user?.assigned_subjects && user.assigned_subjects.length > 0
      ? user.assigned_subjects
      : user?.assignment
      ? [user.assignment]
      : []
    : [];

  const [teacherSubjects, setTeacherSubjects] = useState(initialTeacherSubjects);
  const [adminSubjects, setAdminSubjects] = useState([]);
  const [loadingSubjects, setLoadingSubjects] = useState(!isTeacher);
  const [selectedSubjectId, setSelectedSubjectId] = useState(
    initialTeacherSubjects[0]?.subject_id ? String(initialTeacherSubjects[0].subject_id) : ''
  );
  const [subject, setSubject] = useState(
    isTeacher ? initialTeacherSubjects[0]?.subject_name || '' : ''
  );
  const [requireLiveness, setRequireLiveness] = useState(false);
  const [requiredFrames, setRequiredFrames] = useState(3);

  const [cameraActive, setCameraActive] = useState(false);
  const [recognizing, setRecognizing] = useState(false);
  const [finishing, setFinishing] = useState(false);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [completedSummary, setCompletedSummary] = useState(null);

  const [cameraError, setCameraError] = useState('');
  const [apiError, setApiError] = useState('');
  const [statusBanner, setStatusBanner] = useState({
    tone: 'neutral',
    text: 'Ready. Click "Start Attendance" to open the webcam and begin scanning faces.',
  });
  const [successToast, setSuccessToast] = useState('');

  const [totalRegisteredStudents, setTotalRegisteredStudents] = useState(0);
  const [recentActivity, setRecentActivity] = useState([]);
  const [lastResult, setLastResult] = useState(null);
  const [recognizedHistory, setRecognizedHistory] = useState([]);
  const [unknownHistory, setUnknownHistory] = useState([]);
  const [testImagePreview, setTestImagePreview] = useState('');

  const videoRef = useRef(null);
  const previewImgRef = useRef(null);
  const overlayCanvasRef = useRef(null);
  const streamRef = useRef(null);
  const intervalRef = useRef(null);
  const durationTimerRef = useRef(null);
  const previousFrameRef = useRef(null);
  const sessionIdRef = useRef(createSessionId());
  const sessionStartedAtRef = useRef(null);
  const sessionActiveRef = useRef(false);
  const abortControllerRef = useRef(null);
  const inFlightRef = useRef(false);
  const fileInputRef = useRef(null);

  const subjectRef = useRef(subject);
  const selectedSubjectIdRef = useRef(selectedSubjectId);
  const requireLivenessRef = useRef(requireLiveness);

  useEffect(() => {
    if (!isTeacher) return;
    const fallback =
      user?.assigned_subjects && user.assigned_subjects.length > 0
        ? user.assigned_subjects
        : user?.assignment
        ? [user.assignment]
        : [];
    setTeacherSubjects(fallback);
    if (fallback.length > 0) {
      const currentMatch = fallback.find(
        (s) => String(s.subject_id) === String(selectedSubjectIdRef.current)
      );
      const chosen = currentMatch || fallback[0];
      setSelectedSubjectId(String(chosen.subject_id));
      setSubject(chosen.subject_name);
    }
    api
      .getTeacherSubjects()
      .then((items) => {
        if (!Array.isArray(items)) return;
        setTeacherSubjects(items);
        if (items.length > 0) {
          const currentMatch = items.find(
            (s) => String(s.subject_id) === String(selectedSubjectIdRef.current)
          );
          const chosen = currentMatch || items[0];
          setSelectedSubjectId(String(chosen.subject_id));
          setSubject(chosen.subject_name);
        } else {
          setSelectedSubjectId('');
          setSubject('');
        }
      })
      .catch(() => {});
  }, [isTeacher, user?.assigned_subjects, user?.assignment]);

  useEffect(() => {
    if (isTeacher) return;
    setLoadingSubjects(true);
    api
      .listSubjects(true)
      .then((res) => {
        const items = Array.isArray(res?.items) ? res.items : [];
        setAdminSubjects(items);
        if (items.length > 0) {
          const currentMatch = items.find(
            (s) => String(s.id) === String(selectedSubjectIdRef.current)
          );
          const chosen = currentMatch || items[0];
          setSelectedSubjectId(String(chosen.id));
          setSubject(chosen.name);
        } else {
          setSelectedSubjectId('');
          setSubject('');
        }
      })
      .catch(() => {
        setAdminSubjects([]);
      })
      .finally(() => {
        setLoadingSubjects(false);
      });
  }, [isTeacher]);

  useEffect(() => {
    subjectRef.current = subject;
  }, [subject]);

  useEffect(() => {
    selectedSubjectIdRef.current = selectedSubjectId;
  }, [selectedSubjectId]);

  useEffect(() => {
    requireLivenessRef.current = requireLiveness;
  }, [requireLiveness]);

  const refreshDashboardMetrics = async (subjId = selectedSubjectIdRef.current) => {
    try {
      if (isTeacher) {
        const dash = await api.getTeacherDashboard(
          7,
          subjId ? { subject_id: Number(subjId) } : {}
        );
        setTotalRegisteredStudents(dash.total_assigned_students ?? 0);
        setRecentActivity(dash.recent_attendance_records || []);
        return dash;
      }
      const dash = await api.getDashboardSummary(7);
      setTotalRegisteredStudents(dash.total_students ?? 0);
      setRecentActivity(dash.recent_activity || []);
      return dash;
    } catch {
      return null;
    }
  };

  const stopAllCameraResources = () => {
    sessionActiveRef.current = false;

    if (intervalRef.current) {
      clearInterval(intervalRef.current);
      intervalRef.current = null;
    }
    if (durationTimerRef.current) {
      clearInterval(durationTimerRef.current);
      durationTimerRef.current = null;
    }
    if (abortControllerRef.current) {
      try {
        abortControllerRef.current.abort();
      } catch {
        // ignore abort errors
      }
      abortControllerRef.current = null;
    }
    inFlightRef.current = false;

    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => {
        try {
          track.stop();
        } catch {
          // ignore track stop failures
        }
      });
      streamRef.current = null;
    }

    const video = videoRef.current;
    if (video) {
      const srcStream = video.srcObject;
      if (srcStream && typeof srcStream.getTracks === 'function') {
        srcStream.getTracks().forEach((track) => {
          try {
            track.stop();
          } catch {
            // ignore
          }
        });
      }
      try {
        video.pause();
      } catch {
        // ignore
      }
      video.srcObject = null;
    }

    const canvas = overlayCanvasRef.current;
    if (canvas) {
      const ctx = canvas.getContext('2d');
      if (ctx) ctx.clearRect(0, 0, canvas.width, canvas.height);
    }

    previousFrameRef.current = null;
    setCameraActive(false);
    setRecognizing(false);
  };

  useEffect(() => {
    api
      .getAiSettings()
      .then((s) => {
        setRequireLiveness(Boolean(s.liveness_enabled));
        if (s.consecutive_frames_required) {
          setRequiredFrames(s.consecutive_frames_required);
        }
      })
      .catch(() => {});
    refreshDashboardMetrics();

    const handlePageExit = () => {
      stopAllCameraResources();
    };
    window.addEventListener('pagehide', handlePageExit);
    window.addEventListener('beforeunload', handlePageExit);

    return () => {
      window.removeEventListener('pagehide', handlePageExit);
      window.removeEventListener('beforeunload', handlePageExit);
      stopAllCameraResources();
    };
  }, []);

  const drawOverlayBoxes = (faces, frameWidth, frameHeight) => {
    const canvas = overlayCanvasRef.current;
    const video = videoRef.current;
    const previewImg = previewImgRef.current;
    if (!canvas) return;

    const isVideo = Boolean(video && video.clientWidth > 0);
    const targetEl = isVideo
      ? video
      : previewImg && previewImg.clientWidth > 0
      ? previewImg
      : null;

    const displayW = targetEl?.clientWidth || frameWidth || 640;
    const displayH = targetEl?.clientHeight || frameHeight || 480;
    canvas.width = displayW;
    canvas.height = displayH;

    const ctx = canvas.getContext('2d');
    ctx.clearRect(0, 0, displayW, displayH);
    if (!faces || !faces.length || !frameWidth || !frameHeight) return;

    let scaleX = displayW / frameWidth;
    let scaleY = displayH / frameHeight;
    let offsetX = 0;
    let offsetY = 0;

    if (!isVideo && targetEl) {
      const scale = Math.min(displayW / frameWidth, displayH / frameHeight);
      scaleX = scale;
      scaleY = scale;
      offsetX = (displayW - frameWidth * scale) / 2;
      offsetY = (displayH - frameHeight * scale) / 2;
    } else if (isVideo) {
      const scale = Math.max(displayW / frameWidth, displayH / frameHeight);
      scaleX = scale;
      scaleY = scale;
      offsetX = (displayW - frameWidth * scale) / 2;
      offsetY = (displayH - frameHeight * scale) / 2;
    }

    faces.forEach((face) => {
      const [x1, y1, x2, y2] = face.bbox;
      const sx1 = offsetX + x1 * scaleX;
      const sy1 = offsetY + y1 * scaleY;
      const sw = (x2 - x1) * scaleX;
      const sh = (y2 - y1) * scaleY;

      const color =
        face.status === 'Recognized' ||
        face.status === 'Already Marked Today' ||
        face.status === 'Already Marked'
          ? '#10b981'
          : face.status === 'Verifying'
          ? '#2563eb'
          : face.status === 'Liveness Failed'
          ? '#f59e0b'
          : '#ef4444';

      ctx.strokeStyle = color;
      ctx.lineWidth = 3;
      ctx.strokeRect(sx1, sy1, sw, sh);

      let label = `Unknown person detected • ${(face.confidence * 100).toFixed(0)}%`;
      if (face.matched) {
        if (face.status === 'Verifying') {
          label = `${face.full_name} • Verifying (${face.consecutive_hits}/${face.required_frames})`;
        } else if (face.attendance_marked) {
          label = `${face.full_name} (${face.student_id}) • Marked ${(face.confidence * 100).toFixed(0)}%`;
        } else {
          label = `${face.full_name} (${face.student_id}) • ${face.attendance_status || 'Recognized'} ${(face.confidence * 100).toFixed(0)}%`;
        }
      } else if (face.status === 'Liveness Failed') {
        label = `Liveness Failed${face.liveness_details ? ` • ${face.liveness_details}` : ''}`;
      }

      ctx.font = '600 12px Inter, sans-serif';
      const textWidth = ctx.measureText(label).width;
      const labelY = Math.max(sy1 - 24, 4);

      ctx.fillStyle = color;
      ctx.fillRect(sx1, labelY, textWidth + 14, 22);
      ctx.fillStyle = '#ffffff';
      ctx.fillText(label, sx1 + 7, labelY + 15);
    });
  };

  const startCamera = async () => {
    setCameraError('');
    setApiError('');
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setCameraError(
        'Webcam API unavailable. Ensure you are on localhost or HTTPS, or use "Test Photo" below.'
      );
      return false;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: 640 }, height: { ideal: 480 }, facingMode: 'user' },
        audio: false,
      });
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
      }
      setTestImagePreview('');
      setCameraActive(true);
      return true;
    } catch (err) {
      const msg =
        err.name === 'NotAllowedError'
          ? 'Camera permission denied. Enable webcam access in browser settings.'
          : err.name === 'NotFoundError'
          ? 'No webcam detected on this machine.'
          : `Failed to open webcam: ${err.message}`;
      setCameraError(msg);
      return false;
    }
  };

  const captureFrameDataUrl = () => {
    const video = videoRef.current;
    if (!video || !video.videoWidth || !video.videoHeight) return null;
    const canvas = document.createElement('canvas');
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    canvas.getContext('2d').drawImage(video, 0, 0, canvas.width, canvas.height);
    return canvas.toDataURL('image/jpeg', 0.88);
  };

  const processRecognizeResult = (res) => {
    setLastResult(res);
    if (res.required_consecutive_frames) {
      setRequiredFrames(res.required_consecutive_frames);
    }
    drawOverlayBoxes(res.faces, res.frame_width, res.frame_height);

    const nowLabel = new Date().toLocaleTimeString();
    const newRecognized = [];
    const newUnknown = [];
    const newlyMarkedNames = [];

    res.faces.forEach((face) => {
      if (face.matched) {
        if (face.attendance_marked) {
          newlyMarkedNames.push(`${face.full_name} (${face.student_id})`);
        }
        newRecognized.push({
          key: `${face.student_id}-${Date.now()}-${Math.random()}`,
          student_id: face.student_id,
          full_name: face.full_name,
          department: face.department,
          section: face.section,
          confidence: face.confidence,
          status: face.status,
          attendance_marked: face.attendance_marked,
          attendance_status: face.attendance_status,
          consecutive_hits: face.consecutive_hits,
          required_frames: face.required_frames,
          time: nowLabel,
        });
      } else {
        newUnknown.push({
          key: `unk-${Date.now()}-${Math.random()}`,
          status: face.status,
          confidence: face.confidence,
          liveness_details: face.liveness_details,
          time: nowLabel,
        });
      }
    });

    if (res.faces_detected === 0) {
      setStatusBanner({ tone: 'neutral', text: 'Scanning faces...' });
    } else if (newlyMarkedNames.length > 0) {
      setStatusBanner({
        tone: 'success',
        text: `Attendance marked successfully: ${newlyMarkedNames.join(', ')}`,
      });
      setSuccessToast(`Attendance marked successfully for ${newlyMarkedNames.join(', ')}`);
      refreshDashboardMetrics();
    } else if (res.faces.some((f) => f.status === 'Verifying')) {
      const f = res.faces.find((x) => x.status === 'Verifying');
      setStatusBanner({
        tone: 'info',
        text: `Student recognized — Verifying identity (${f.consecutive_hits}/${f.required_frames} frames)...`,
      });
    } else if (
      res.faces.some(
        (f) => f.status === 'Already Marked Today' || f.status === 'Already Marked'
      )
    ) {
      const dupFace = res.faces.find(
        (f) => f.status === 'Already Marked Today' || f.status === 'Already Marked'
      );
      setStatusBanner({
        tone: 'info',
        text: dupFace?.full_name
          ? `${dupFace.full_name} (${dupFace.student_id}) — Already Marked Today`
          : 'Already Marked Today',
      });
    } else if (res.faces.some((f) => f.status === 'Liveness Failed')) {
      const failedFace = res.faces.find((x) => x.status === 'Liveness Failed');
      setStatusBanner({
        tone: 'danger',
        text: `Liveness verification failed: ${
          failedFace?.liveness_details || 'Improve lighting and blink or move slightly.'
        }`,
      });
    } else if (res.unknown_count > 0) {
      setStatusBanner({ tone: 'danger', text: 'Unknown person detected' });
    }

    if (newRecognized.length > 0) {
      setRecognizedHistory((prev) => {
        const existingMap = new Map(prev.map((item) => [item.student_id, item]));
        const updatedList = [...prev];
        newRecognized.forEach((item) => {
          const existing = existingMap.get(item.student_id);
          if (existing) {
            const wasMarkedInSession =
              existing.attendance_status === 'Marked' || existing.attendance_marked;
            const preservedStatus =
              wasMarkedInSession &&
              (item.attendance_status === 'Already Marked Today' ||
                item.attendance_status === 'Already Marked')
                ? 'Marked'
                : item.attendance_status;
            const merged = {
              ...item,
              attendance_marked: wasMarkedInSession || item.attendance_marked,
              attendance_status: preservedStatus,
              seen_count: (existing.seen_count || 1) + 1,
            };
            const idx = updatedList.findIndex((x) => x.student_id === item.student_id);
            if (idx !== -1) updatedList.splice(idx, 1);
            updatedList.unshift(merged);
            existingMap.set(item.student_id, merged);
          } else {
            const fresh = { ...item, seen_count: 1 };
            updatedList.unshift(fresh);
            existingMap.set(item.student_id, fresh);
          }
        });
        return updatedList;
      });
    }

    if (newUnknown.length > 0) {
      setUnknownHistory((prev) => [...newUnknown, ...prev].slice(0, 20));
    }
  };

  const sendFrameForRecognition = async (
    imageDataUrl,
    prevFrameUrl = null,
    sessionId = null,
    isLiveLoop = false
  ) => {
    const activeSubject = subjectRef.current.trim();
    if (!selectedSubjectIdRef.current || !activeSubject) {
      setApiError(
        isTeacher
          ? 'Please select an assigned subject before recognizing.'
          : 'Please select an existing subject from the dropdown before recognizing.'
      );
      return;
    }
    if (isLiveLoop && !sessionActiveRef.current) return;
    if (inFlightRef.current) return;

    inFlightRef.current = true;
    const controller = new AbortController();
    abortControllerRef.current = controller;

    try {
      const res = await api.recognizeFrame(
        {
          image_base64: imageDataUrl,
          previous_image_base64: prevFrameUrl,
          subject: activeSubject,
          subject_id: Number(selectedSubjectIdRef.current),
          ...(isTeacher && user?.teacher_id ? { teacher_id: user.teacher_id } : {}),
          auto_mark: true,
          require_liveness: requireLivenessRef.current,
          session_id: sessionId,
        },
        controller.signal
      );
      if (isLiveLoop && !sessionActiveRef.current) return;
      setApiError('');
      processRecognizeResult(res);
    } catch (err) {
      if (err.name === 'AbortError') return;
      setApiError(err.message || 'Recognition request failed.');
    } finally {
      if (abortControllerRef.current === controller) {
        abortControllerRef.current = null;
      }
      inFlightRef.current = false;
    }
  };

  const startAttendanceSession = async () => {
    if (!selectedSubjectId || !subject.trim()) {
      setApiError(
        isTeacher
          ? 'Select an assigned subject before starting attendance.'
          : 'Select an existing subject from the dropdown before starting attendance.'
      );
      return;
    }

    setCompletedSummary(null);
    setSuccessToast('');
    setApiError('');

    const ready = cameraActive ? true : await startCamera();
    if (!ready) return;

    const newSessionId = createSessionId();
    sessionIdRef.current = newSessionId;
    sessionStartedAtRef.current = Date.now();
    sessionActiveRef.current = true;
    setElapsedSeconds(0);
    setRecognizing(true);
    setStatusBanner({ tone: 'neutral', text: 'Scanning faces...' });
    previousFrameRef.current = captureFrameDataUrl();

    try {
      await api.startAttendanceSession({
        session_id: newSessionId,
        subject: subject.trim(),
        subject_id: Number(selectedSubjectId),
        ...(isTeacher && user?.teacher_id ? { teacher_id: user.teacher_id } : {}),
      });
    } catch (err) {
      // Proceed with local live recognition if session pre-create fails; finish endpoint upserts cleanly
      setApiError(err.message || 'Warning: Could not register session start record.');
    }

    if (durationTimerRef.current) clearInterval(durationTimerRef.current);
    durationTimerRef.current = setInterval(() => {
      if (sessionStartedAtRef.current) {
        setElapsedSeconds(Math.floor((Date.now() - sessionStartedAtRef.current) / 1000));
      }
    }, 1000);

    if (intervalRef.current) clearInterval(intervalRef.current);
    intervalRef.current = setInterval(async () => {
      if (!sessionActiveRef.current || inFlightRef.current) return;
      const currentFrame = captureFrameDataUrl();
      if (!currentFrame) return;
      const prevFrame = previousFrameRef.current;
      // Avoid comparing identical camera buffer frames before the next video frame decodes
      const effectivePrevFrame = prevFrame && prevFrame !== currentFrame ? prevFrame : null;
      previousFrameRef.current = currentFrame;
      await sendFrameForRecognition(
        currentFrame,
        requireLivenessRef.current ? effectivePrevFrame : null,
        sessionIdRef.current,
        true
      );
    }, 750);
  };

  const finishAttendanceSession = async () => {
    const durationSecs = sessionStartedAtRef.current
      ? Math.max(0, Math.round((Date.now() - sessionStartedAtRef.current) / 1000))
      : elapsedSeconds;

    // Immediately shut down AI loop, abort in-flight inference, and stop all webcam tracks
    stopAllCameraResources();
    setFinishing(true);
    setStatusBanner({
      tone: 'success',
      text: 'Attendance Session Completed Successfully — Camera has been turned OFF.',
    });

    try {
      const finalized = await api.finishAttendanceSession({
        session_id: sessionIdRef.current,
        subject: subjectRef.current.trim() || 'General Session',
        ...(selectedSubjectIdRef.current
          ? { subject_id: Number(selectedSubjectIdRef.current) }
          : {}),
        ...(isTeacher && user?.teacher_id ? { teacher_id: user.teacher_id } : {}),
        students_recognized: recognizedHistory.length,
        unknown_count: unknownHistory.length,
        duration_seconds: durationSecs,
      });
      setCompletedSummary(finalized);
      await refreshDashboardMetrics();
    } catch (err) {
      setApiError(err.message || 'Camera stopped, but failed to finalize session summary in DB.');
      const fallbackPresent = recognizedHistory.filter(
        (s) =>
          s.attendance_marked ||
          s.attendance_status === 'Marked' ||
          s.attendance_status === 'Already Marked Today' ||
          s.attendance_status === 'Already Marked'
      ).length;
      setCompletedSummary({
        subject: subjectRef.current.trim(),
        duration_seconds: durationSecs,
        students_recognized: recognizedHistory.length,
        present_count: fallbackPresent,
        absent_count: Math.max(totalRegisteredStudents - fallbackPresent, 0),
        total_registered_students: totalRegisteredStudents,
        unknown_count: unknownHistory.length,
        status: 'Completed',
      });
    } finally {
      setFinishing(false);
    }
  };

  const startNewAttendanceSession = () => {
    stopAllCameraResources();
    sessionIdRef.current = createSessionId();
    sessionStartedAtRef.current = null;
    setElapsedSeconds(0);
    setCompletedSummary(null);
    setRecognizedHistory([]);
    setUnknownHistory([]);
    setLastResult(null);
    setSuccessToast('');
    setApiError('');
    setCameraError('');
    setTestImagePreview('');
    setStatusBanner({
      tone: 'neutral',
      text: 'Ready. Click "Start Attendance" to open the webcam and begin scanning faces.',
    });
  };

  const handleTestImageUpload = (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (recognizing || cameraActive) {
      stopAllCameraResources();
    }
    setCompletedSummary(null);
    const reader = new FileReader();
    reader.onload = async () => {
      if (typeof reader.result === 'string') {
        setTestImagePreview(reader.result);
        setTimeout(() => {
          sendFrameForRecognition(reader.result, null, null, false);
        }, 50);
      }
    };
    reader.readAsDataURL(file);
    e.target.value = '';
  };

  const markedStudentsCount = recognizedHistory.filter(
    (s) => s.attendance_marked || s.attendance_status === 'Marked'
  ).length;

  const selectedAdminSubject = !isTeacher
    ? adminSubjects.find((s) => String(s.id) === String(selectedSubjectId))
    : null;
  const selectedTeacherSubject = isTeacher
    ? teacherSubjects.find((s) => String(s.subject_id) === String(selectedSubjectId))
    : null;
  const activeSubjectMeta = isTeacher ? selectedTeacherSubject : selectedAdminSubject;

  const formatRecognitionLabel = (item) => {
    if (item.attendance_status === 'Marked') return 'Attendance marked successfully';
    if (
      item.attendance_status === 'Already Marked Today' ||
      item.attendance_status === 'Already Marked'
    ) {
      return 'Already Marked Today';
    }
    if (item.status === 'Verifying') {
      return `Verifying identity (${item.consecutive_hits}/${item.required_frames})`;
    }
    return 'Student recognized';
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Automatic Live Attendance</h1>
          <p className="text-sm text-slate-500">
            Continuous multi-face FaceNet recognition with {requiredFrames}-frame consistency check
            and automatic webcam shutdown when finished.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <input
            ref={fileInputRef}
            type="file"
            accept="image/*"
            onChange={handleTestImageUpload}
            className="hidden"
          />
          {!recognizing && (
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              disabled={!selectedSubjectId}
              className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl border border-slate-300 bg-white hover:bg-slate-50 disabled:opacity-50 text-xs font-semibold text-slate-700"
            >
              <Upload className="w-4 h-4" />
              Test Photo
            </button>
          )}
          {!recognizing ? (
            <button
              type="button"
              onClick={startAttendanceSession}
              disabled={finishing || !selectedSubjectId}
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white text-sm font-semibold shadow-sm"
            >
              <Camera className="w-4 h-4" />
              Start Attendance
            </button>
          ) : (
            <button
              type="button"
              onClick={finishAttendanceSession}
              disabled={finishing}
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-rose-600 hover:bg-rose-700 disabled:opacity-50 text-white text-sm font-semibold shadow-sm"
            >
              <Square className="w-4 h-4" />
              {finishing ? 'Finishing...' : 'Finish Attendance'}
            </button>
          )}
        </div>
      </div>

      {/* Final Session Completion Screen */}
      {completedSummary && (
        <div className="p-6 rounded-2xl bg-white border-2 border-emerald-300 shadow-md space-y-5">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div className="flex items-start gap-3">
              <div className="w-11 h-11 rounded-2xl bg-emerald-100 text-emerald-700 flex items-center justify-center shrink-0">
                <CheckCircle2 className="w-6 h-6" />
              </div>
              <div>
                <h2 className="text-lg font-bold text-slate-900">
                  Attendance Completed Successfully
                </h2>
                <p className="text-sm font-medium text-emerald-700 flex items-center gap-1.5 mt-0.5">
                  <CameraOff className="w-4 h-4" />
                  Camera has been turned OFF. All video tracks released.
                </p>
                <p className="text-xs text-slate-500 mt-1">
                  Session finalized in database for{' '}
                  <strong className="text-slate-700">{completedSummary.subject}</strong>.
                </p>
              </div>
            </div>

            <button
              type="button"
              onClick={startNewAttendanceSession}
              className="inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-sm font-semibold shadow-sm shrink-0"
            >
              <Play className="w-4 h-4" />
              Start New Attendance Session
            </button>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
            <div className="p-4 rounded-xl bg-slate-50 border border-slate-200">
              <p className="text-xs text-slate-500 font-medium">Total Students Recognized</p>
              <p className="text-2xl font-bold text-slate-900 mt-1">
                {completedSummary.students_recognized}
              </p>
            </div>
            <div className="p-4 rounded-xl bg-emerald-50 border border-emerald-200">
              <p className="text-xs text-emerald-700 font-medium">Total Present</p>
              <p className="text-2xl font-bold text-emerald-700 mt-1">
                {completedSummary.present_count}
              </p>
            </div>
            <div className="p-4 rounded-xl bg-rose-50 border border-rose-200">
              <p className="text-xs text-rose-700 font-medium">Total Absent</p>
              <p className="text-2xl font-bold text-rose-700 mt-1">
                {completedSummary.absent_count}
              </p>
            </div>
            <div className="p-4 rounded-xl bg-blue-50 border border-blue-200">
              <p className="text-xs text-blue-700 font-medium">Session Duration</p>
              <p className="text-2xl font-bold text-blue-700 mt-1">
                {formatDuration(completedSummary.duration_seconds)}
              </p>
            </div>
          </div>
        </div>
      )}

      {/* Live KPI Summary Strip */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-sm flex items-center justify-between">
          <div>
            <p className="text-xs text-slate-500 font-medium">Registered Students</p>
            <p className="text-2xl font-bold text-slate-900 mt-1">{totalRegisteredStudents}</p>
          </div>
          <div className="p-2.5 rounded-xl bg-blue-50 text-blue-600">
            <Users className="w-5 h-5" />
          </div>
        </div>

        <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-sm flex items-center justify-between">
          <div>
            <p className="text-xs text-slate-500 font-medium">Students Recognized</p>
            <p className="text-2xl font-bold text-slate-900 mt-1">{recognizedHistory.length}</p>
          </div>
          <div className="p-2.5 rounded-xl bg-blue-50 text-blue-600">
            <UserCheck className="w-5 h-5" />
          </div>
        </div>

        <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-sm flex items-center justify-between">
          <div>
            <p className="text-xs text-slate-500 font-medium">Attendance Marked</p>
            <p className="text-2xl font-bold text-emerald-600 mt-1">{markedStudentsCount}</p>
          </div>
          <div className="p-2.5 rounded-xl bg-emerald-50 text-emerald-600">
            <CheckCircle2 className="w-5 h-5" />
          </div>
        </div>

        <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-sm flex items-center justify-between">
          <div>
            <p className="text-xs text-slate-500 font-medium">Unknown Faces</p>
            <p className="text-2xl font-bold text-rose-600 mt-1">{unknownHistory.length}</p>
          </div>
          <div className="p-2.5 rounded-xl bg-rose-50 text-rose-600">
            <UserX className="w-5 h-5" />
          </div>
        </div>
      </div>

      {/* Session Controls */}
      <div className="bg-white rounded-2xl border border-slate-200/80 p-3.5 shadow-sm grid grid-cols-1 md:grid-cols-3 gap-3 items-center">
        <div className="md:col-span-2">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-1">
            <label className="block text-xs font-semibold text-slate-600">
              <BookOpen className="w-3.5 h-3.5 inline mr-1 text-blue-600" />
              {isTeacher ? 'Select Assigned Subject *' : 'Select Subject *'}
            </label>
            {subject && (
              <span className="text-[11px] font-semibold text-blue-700 bg-blue-50 border border-blue-200 px-2 py-0.5 rounded-full">
                {isTeacher ? `Scoped to Assigned Subject: ${subject}` : `Subject: ${subject}`}
                {activeSubjectMeta?.subject_code ? ` (${activeSubjectMeta.subject_code})` : ''}
              </span>
            )}
          </div>
          {isTeacher ? (
            teacherSubjects.length > 0 ? (
              <select
                value={selectedSubjectId}
                disabled={recognizing}
                onChange={(e) => {
                  const chosenId = e.target.value;
                  setSelectedSubjectId(chosenId);
                  const found = teacherSubjects.find(
                    (s) => String(s.subject_id) === String(chosenId)
                  );
                  if (found) setSubject(found.subject_name);
                }}
                className="w-full px-3.5 py-2 rounded-xl border border-slate-300 text-sm bg-white disabled:bg-slate-100 focus:outline-none focus:ring-2 focus:ring-blue-500"
              >
                {teacherSubjects.map((sub) => (
                  <option key={sub.subject_id} value={sub.subject_id}>
                    {sub.subject_name}
                    {sub.subject_code ? ` (${sub.subject_code})` : ''}
                  </option>
                ))}
              </select>
            ) : (
              <div className="px-3.5 py-2 rounded-xl border border-amber-300 bg-amber-50 text-xs font-medium text-amber-800">
                No active subject assigned to your account. Contact Administrator.
              </div>
            )
          ) : loadingSubjects ? (
            <div className="px-3.5 py-2 rounded-xl border border-slate-200 bg-slate-50 text-xs text-slate-500">
              Loading subjects from database...
            </div>
          ) : adminSubjects.length > 0 ? (
            <select
              value={selectedSubjectId}
              disabled={recognizing}
              onChange={(e) => {
                const chosenId = e.target.value;
                setSelectedSubjectId(chosenId);
                const found = adminSubjects.find((s) => String(s.id) === String(chosenId));
                if (found) setSubject(found.name);
              }}
              className="w-full px-3.5 py-2 rounded-xl border border-slate-300 text-sm bg-white disabled:bg-slate-100 focus:outline-none focus:ring-2 focus:ring-blue-500"
            >
              {adminSubjects.map((sub) => (
                <option key={sub.id} value={sub.id}>
                  {sub.name}
                  {sub.subject_code ? ` (${sub.subject_code})` : ''}
                </option>
              ))}
            </select>
          ) : (
            <div className="px-3.5 py-2 rounded-xl border border-amber-300 bg-amber-50 text-xs font-medium text-amber-800 flex items-center justify-between gap-2">
              <span>No active subjects found. Create a subject first before starting Live Attendance.</span>
              <Link to="/subjects" className="font-semibold underline shrink-0">
                Go to Subjects →
              </Link>
            </div>
          )}
        </div>

        <label className="flex items-center gap-2.5 p-3 rounded-xl bg-slate-50 border border-slate-200 cursor-pointer">
          <input
            type="checkbox"
            checked={requireLiveness}
            onChange={(e) => setRequireLiveness(e.target.checked)}
            className="rounded border-slate-300 text-blue-600 focus:ring-blue-500"
          />
          <div>
            <p className="text-xs font-semibold text-slate-800">
              <ShieldCheck className="w-3.5 h-3.5 inline mr-1 text-blue-600" />
              Liveness Check (MediaPipe)
            </p>
            <p className="text-[11px] text-slate-500">
              Anti-spoofing &amp; {requiredFrames}-frame auto-marking active
            </p>
          </div>
        </label>
      </div>

      {(cameraError || apiError) && (
        <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-sm flex items-start gap-2.5">
          <AlertCircle className="w-4 h-4 mt-0.5 shrink-0" />
          <span>{cameraError || apiError}</span>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-5 gap-5 items-start">
        {/* Camera Card: Connected Status Header + Camera Preview + Telemetry */}
        <div className="lg:col-span-3 space-y-3">
          <div className="rounded-2xl overflow-hidden border border-slate-200/90 bg-slate-950 shadow-lg">
            {/* Status Bar Immediately Attached Above Camera Preview */}
            <div
              className={`px-4 py-2.5 border-b text-xs sm:text-sm font-medium flex flex-wrap items-center justify-between gap-2 ${
                statusBanner.tone === 'success'
                  ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                  : statusBanner.tone === 'danger'
                  ? 'bg-rose-50 border-rose-200 text-rose-800'
                  : statusBanner.tone === 'info'
                  ? 'bg-blue-50 border-blue-200 text-blue-800'
                  : 'bg-slate-100 border-slate-200 text-slate-700'
              }`}
            >
              <div className="flex items-center gap-2 min-w-0">
                <span
                  className={`w-2.5 h-2.5 rounded-full shrink-0 ${
                    statusBanner.tone === 'success'
                      ? 'bg-emerald-500'
                      : statusBanner.tone === 'danger'
                      ? 'bg-rose-500'
                      : statusBanner.tone === 'info'
                      ? 'bg-blue-500 animate-pulse'
                      : recognizing
                      ? 'bg-slate-500 animate-pulse'
                      : 'bg-slate-400'
                  }`}
                />
                <span className="truncate">{statusBanner.text}</span>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                {recognizing && (
                  <span className="inline-flex items-center gap-1.5 text-xs font-mono px-2.5 py-0.5 rounded-full bg-white border border-slate-200 text-slate-700">
                    <Clock className="w-3.5 h-3.5 text-blue-600" />
                    {formatDuration(elapsedSeconds)}
                  </span>
                )}
                {successToast && (
                  <span className="text-xs px-2.5 py-0.5 rounded-full bg-emerald-600 text-white font-semibold">
                    {successToast}
                  </span>
                )}
              </div>
            </div>

            {/* Camera Feed + Bounding Boxes */}
            <div className="relative aspect-video bg-slate-950 flex items-center justify-center">
            <video
              ref={videoRef}
              playsInline
              muted
              className={`w-full h-full object-cover ${cameraActive ? 'block' : 'hidden'}`}
            />
            {!cameraActive && testImagePreview && (
              <img
                ref={previewImgRef}
                src={testImagePreview}
                alt="Test recognition preview"
                className="w-full h-full object-contain"
              />
            )}
            <canvas
              ref={overlayCanvasRef}
              className="absolute inset-0 w-full h-full pointer-events-none"
            />
            {!cameraActive && !testImagePreview && (
              <div className="text-center text-slate-400 p-6 space-y-2">
                {completedSummary ? (
                  <>
                    <CameraOff className="w-12 h-12 mx-auto text-emerald-400" />
                    <p className="text-sm font-medium text-emerald-300">
                      Camera has been turned OFF.
                    </p>
                    <p className="text-xs text-slate-400">
                      Attendance Session Completed Successfully. Click &ldquo;Start New Attendance
                      Session&rdquo; to scan again.
                    </p>
                  </>
                ) : (
                  <>
                    <Camera className="w-12 h-12 mx-auto text-slate-600" />
                    <p className="text-sm font-medium text-slate-200">Live Camera Standby</p>
                    <p className="text-xs text-slate-500">
                      Click &ldquo;Start Attendance&rdquo; to turn ON the webcam and automatically
                      mark attendance after {requiredFrames} consistent frames.
                    </p>
                  </>
                )}
              </div>
            )}

            {recognizing && (
              <div className="absolute top-3 left-3 flex items-center gap-2 px-3 py-1.5 rounded-full bg-slate-950/80 border border-slate-700 text-white text-xs font-medium">
                <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
                Scanning faces...
              </div>
            )}
            </div>
          </div>

          {/* Performance Telemetry */}
          <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-sm flex flex-wrap items-center justify-between gap-4 text-xs">
            <div className="flex items-center gap-2 text-slate-700">
              <Cpu className="w-4 h-4 text-blue-600" />
              <span>
                Detector: <strong>{lastResult?.detector_backend || 'MediaPipe'}</strong> • Model:{' '}
                <strong>{lastResult?.model_name || 'FaceNet (VGGFace2)'}</strong>
              </span>
            </div>
            <div className="flex items-center gap-4 text-slate-600 font-mono">
              <span>
                Faces: <strong>{lastResult?.faces_detected ?? 0}</strong>
              </span>
              <span>
                Threshold: <strong>{lastResult?.similarity_threshold ?? 0.62}</strong>
              </span>
              <span>
                Latency: <strong>{lastResult?.processing_time_ms ?? 0} ms</strong>
              </span>
            </div>
          </div>
        </div>

        {/* Recognized vs Unknown Separate Panels */}
        <div className="lg:col-span-2 space-y-4">
          {/* Recognized Students */}
          <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm overflow-hidden">
            <div className="px-4 py-3 border-b border-slate-100 bg-emerald-50/50 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <UserCheck className="w-4 h-4 text-emerald-600" />
                <h3 className="text-sm font-semibold text-slate-900">Recognized Students</h3>
              </div>
              <div className="flex items-center gap-2">
                {!recognizing && (recognizedHistory.length > 0 || unknownHistory.length > 0) && (
                  <button
                    type="button"
                    onClick={() => {
                      setRecognizedHistory([]);
                      setUnknownHistory([]);
                      setSuccessToast('');
                    }}
                    className="text-[11px] font-semibold text-slate-500 hover:text-slate-800"
                  >
                    Clear
                  </button>
                )}
                <StatusBadge variant="success">{recognizedHistory.length}</StatusBadge>
              </div>
            </div>
            <div className="p-3 space-y-2 max-h-64 overflow-y-auto">
              {recognizedHistory.length === 0 ? (
                <p className="text-xs text-slate-400 text-center py-6">
                  No registered students recognized in this session yet.
                </p>
              ) : (
                recognizedHistory.map((item) => (
                  <div
                    key={item.key}
                    className="p-3 rounded-xl bg-slate-50 border border-slate-200/80 flex items-center justify-between gap-2"
                  >
                    <div className="min-w-0">
                      <p className="text-sm font-semibold text-slate-900 truncate">
                        {item.full_name}
                      </p>
                      <p className="text-xs text-slate-500">
                        {item.student_id} • {item.department}
                        {item.section
                          ? ` • ${
                              item.section.toLowerCase() === 'other'
                                ? 'Other'
                                : `Sec ${item.section}`
                            }`
                          : ''}{' '}
                        • {item.time}
                      </p>
                    </div>
                    <div className="text-right shrink-0 space-y-1">
                      <StatusBadge
                        variant={
                          item.attendance_status === 'Marked'
                            ? 'success'
                            : item.attendance_status === 'Already Marked Today' ||
                              item.attendance_status === 'Already Marked'
                            ? 'info'
                            : 'neutral'
                        }
                      >
                        <CheckCircle2 className="w-3 h-3" />
                        {formatRecognitionLabel(item)}
                      </StatusBadge>
                      <p className="text-[11px] font-mono text-slate-600">
                        Score: {(item.confidence * 100).toFixed(1)}%
                      </p>
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>

          {/* Unknown Faces */}
          <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm overflow-hidden">
            <div className="px-4 py-3 border-b border-slate-100 bg-rose-50/50 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <UserX className="w-4 h-4 text-rose-600" />
                <h3 className="text-sm font-semibold text-slate-900">
                  Unknown / Unverified Faces
                </h3>
              </div>
              <StatusBadge variant="danger">{unknownHistory.length}</StatusBadge>
            </div>
            <div className="p-3 space-y-2 max-h-48 overflow-y-auto">
              {unknownHistory.length === 0 ? (
                <p className="text-xs text-slate-400 text-center py-5">
                  No unknown faces detected.
                </p>
              ) : (
                unknownHistory.map((item) => (
                  <div
                    key={item.key}
                    className="p-3 rounded-xl bg-rose-50/40 border border-rose-200/70 flex items-center justify-between gap-2"
                  >
                    <div>
                      <p className="text-xs font-semibold text-rose-800">
                        {item.status === 'Liveness Failed'
                          ? 'Liveness Check Failed'
                          : 'Unknown person detected'}
                      </p>
                      <p className="text-[11px] text-slate-500">
                        {item.time}
                        {item.liveness_details ? ` • ${item.liveness_details}` : ''}
                      </p>
                    </div>
                    <span className="text-xs font-mono text-rose-700">
                      Max Sim: {(item.confidence * 100).toFixed(1)}%
                    </span>
                  </div>
                ))
              )}
            </div>
          </div>

          <div className="p-3.5 rounded-2xl bg-blue-50/70 border border-blue-200 text-xs text-blue-900 flex items-start gap-2">
            <Sparkles className="w-4 h-4 text-blue-600 shrink-0 mt-0.5" />
            <span>
              Webcam stays active until you click &ldquo;Finish Attendance&rdquo;, allowing
              multiple students to check in sequentially or together.
            </span>
          </div>
        </div>
      </div>

      {/* Persisted Recent Attendance Activity */}
      <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Activity className="w-4 h-4 text-blue-600" />
            <h2 className="text-base font-semibold text-slate-900">Recent Attendance Activity</h2>
          </div>
          <span className="text-xs text-slate-500">Persisted in SQLite</span>
        </div>
        {recentActivity.length === 0 ? (
          <div className="p-8 text-center text-sm text-slate-400">
            No attendance records saved yet.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-6 py-3">Student</th>
                  <th className="px-6 py-3">Subject</th>
                  <th className="px-6 py-3">Date &amp; Time</th>
                  <th className="px-6 py-3">Confidence</th>
                  <th className="px-6 py-3">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {recentActivity.map((rec) => (
                  <tr key={rec.id} className="hover:bg-slate-50/80">
                    <td className="px-6 py-3">
                      <div className="font-medium text-slate-900">{rec.full_name}</div>
                      <div className="text-xs font-mono text-slate-500">{rec.student_id}</div>
                    </td>
                    <td className="px-6 py-3 text-slate-700 font-medium">{rec.subject}</td>
                    <td className="px-6 py-3 text-slate-600 text-xs">
                      {new Date(rec.attendance_time).toLocaleString('en-IN', {
                        timeZone: 'Asia/Kolkata',
                      })}
                    </td>
                    <td className="px-6 py-3 font-mono text-xs text-slate-700">
                      {(rec.confidence_score * 100).toFixed(1)}%
                    </td>
                    <td className="px-6 py-3">
                      <StatusBadge variant="success">{rec.status}</StatusBadge>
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
