import React, { useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  AlertCircle,
  ArrowDown,
  ArrowLeft,
  ArrowRight,
  ArrowUp,
  CheckCircle2,
  Compass,
  Play,
  RotateCcw,
  ScanFace,
  ShieldAlert,
  Square,
  Trash2,
  Upload,
} from 'lucide-react';
import { api } from '../api/client';
import { useAuth } from '../context/AuthContext';
import StatusBadge from '../components/StatusBadge';

const GUIDED_DIRECTIONS = [
  {
    key: 'FRONT',
    label: 'FRONT',
    instruction: 'Look straight at the camera.',
    hint: 'Keep your head centered and eyes level with the lens.',
  },
  {
    key: 'UP',
    label: 'UP',
    instruction: 'Move your face slightly upward.',
    hint: 'Tilt your chin up gently while keeping your face visible.',
  },
  {
    key: 'DOWN',
    label: 'DOWN',
    instruction: 'Move your face slightly downward.',
    hint: 'Lower your chin slightly toward your chest.',
  },
  {
    key: 'LEFT',
    label: 'LEFT',
    instruction: 'Turn your face to your left.',
    hint: 'Rotate your head slightly toward your left shoulder.',
  },
  {
    key: 'RIGHT',
    label: 'RIGHT',
    instruction: 'Turn your face to your right.',
    hint: 'Rotate your head slightly toward your right shoulder.',
  },
];

const HOLD_DURATION_MS = 2000;

function DirectionVisualGuide({ direction, poseMatched, countdownSec }) {
  const ringColor = poseMatched
    ? 'border-emerald-400 bg-emerald-500/10'
    : 'border-blue-400/70 bg-slate-900/40';
  return (
    <div className="flex items-center gap-3 px-3.5 py-2.5 rounded-2xl bg-slate-950/85 backdrop-blur border border-slate-700/80 text-white shadow-lg">
      <div
        className={`relative w-12 h-12 rounded-full border-2 flex items-center justify-center transition-colors ${ringColor}`}
      >
        {direction === 'FRONT' && (
          <div className="w-3.5 h-3.5 rounded-full bg-blue-400 ring-4 ring-blue-400/30" />
        )}
        {direction === 'UP' && <ArrowUp className="w-6 h-6 text-blue-300 animate-bounce" />}
        {direction === 'DOWN' && <ArrowDown className="w-6 h-6 text-blue-300 animate-bounce" />}
        {direction === 'LEFT' && <ArrowLeft className="w-6 h-6 text-blue-300 animate-pulse" />}
        {direction === 'RIGHT' && <ArrowRight className="w-6 h-6 text-blue-300 animate-pulse" />}
      </div>
      <div className="min-w-0">
        <div className="flex items-center gap-2">
          <span className="text-[11px] font-bold uppercase tracking-wider px-2 py-0.5 rounded-full bg-blue-600 text-white">
            {direction}
          </span>
          {poseMatched && countdownSec !== null && (
            <span className="text-xs font-mono font-bold text-emerald-300">
              {countdownSec}s
            </span>
          )}
        </div>
        <p className="text-xs text-slate-200 mt-1 truncate">
          {GUIDED_DIRECTIONS.find((d) => d.key === direction)?.hint}
        </p>
      </div>
    </div>
  );
}

export default function FaceRegistrationPage() {
  const [searchParams] = useSearchParams();
  const initialStudentId = searchParams.get('studentId') || '';
  const { user, isTeacher } = useAuth();
  const teacherSubjects = isTeacher
    ? user?.assigned_subjects && user.assigned_subjects.length > 0
      ? user.assigned_subjects
      : user?.assignment
      ? [user.assignment]
      : []
    : [];

  const [sections, setSections] = useState([]);
  const [loadingSections, setLoadingSections] = useState(true);
  const [selectedSection, setSelectedSection] = useState('');
  const [students, setStudents] = useState([]);
  const [loadingStudents, setLoadingStudents] = useState(false);
  const [selectedId, setSelectedId] = useState('');
  const [consentConfirmed, setConsentConfirmed] = useState(false);
  const [replaceExisting, setReplaceExisting] = useState(false);

  // Guided 5-direction state
  const [guidedActive, setGuidedActive] = useState(false);
  const [currentStepIdx, setCurrentStepIdx] = useState(0);
  const [capturedMap, setCapturedMap] = useState({});
  const [poseFeedback, setPoseFeedback] = useState(null);
  const [countdownMs, setCountdownMs] = useState(null);
  const [captureStatus, setCaptureStatus] = useState(
    'Ready to begin 5-direction guided registration.'
  );

  // Optional fallback photo upload state
  const [showManualUpload, setShowManualUpload] = useState(false);
  const [manualSamples, setManualSamples] = useState([]);

  const [cameraActive, setCameraActive] = useState(false);
  const [cameraError, setCameraError] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [enrollResult, setEnrollResult] = useState(null);
  const [error, setError] = useState('');

  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const pollTimerRef = useRef(null);
  const inFlightRef = useRef(false);
  const holdStartRef = useRef(null);
  const stepIdxRef = useRef(0);
  const guidedActiveRef = useRef(false);
  const capturedMapRef = useRef({});
  const consentRef = useRef(consentConfirmed);
  const selectedSectionRef = useRef(selectedSection);
  const selectedIdRef = useRef(selectedId);
  const replaceExistingRef = useRef(replaceExisting);
  const fileInputRef = useRef(null);

  useEffect(() => {
    consentRef.current = consentConfirmed;
  }, [consentConfirmed]);

  useEffect(() => {
    selectedSectionRef.current = selectedSection;
  }, [selectedSection]);

  useEffect(() => {
    selectedIdRef.current = selectedId;
  }, [selectedId]);

  useEffect(() => {
    replaceExistingRef.current = replaceExisting;
  }, [replaceExisting]);

  const loadSections = async () => {
    setLoadingSections(true);
    try {
      const res = await api.listSections(true, isTeacher);
      setSections(res?.items || []);
    } catch (err) {
      setError(err.message || 'Failed to load sections.');
      setSections([]);
    } finally {
      setLoadingSections(false);
    }
  };

  const loadStudentsBySection = async (sectionName) => {
    if (!sectionName) {
      setStudents([]);
      return [];
    }
    setLoadingStudents(true);
    try {
      const res = await api.listStudents({ section: sectionName, is_active: true });
      const items = res?.items || [];
      setStudents(items);
      return items;
    } catch (err) {
      setError(err.message || 'Failed to load students for the selected section.');
      setStudents([]);
      return [];
    } finally {
      setLoadingStudents(false);
    }
  };

  useEffect(() => {
    const init = async () => {
      await loadSections();
      if (initialStudentId) {
        try {
          const st = await api.getStudent(initialStudentId);
          if (st?.section) {
            setSelectedSection(st.section);
            selectedSectionRef.current = st.section;
            const list = await loadStudentsBySection(st.section);
            if (list.some((item) => String(item.id) === String(st.id))) {
              setSelectedId(String(st.id));
            }
          }
        } catch {
          // Ignore invalid initial studentId query param
        }
      }
    };
    init();
    return () => {
      stopGuidedCapture();
      stopCamera();
    };
  }, [isTeacher]);

  const handleSectionChange = async (newSection) => {
    setSelectedSection(newSection);
    selectedSectionRef.current = newSection;
    setSelectedId('');
    selectedIdRef.current = '';
    setConsentConfirmed(false);
    setEnrollResult(null);
    setError('');
    resetGuidedState();
    if (!newSection) {
      setStudents([]);
      return;
    }
    await loadStudentsBySection(newSection);
  };

  const selectedStudent = students.find((s) => String(s.id) === String(selectedId));

  useEffect(() => {
    const st = students.find((s) => String(s.id) === String(selectedId));
    if (st) {
      setConsentConfirmed(Boolean(st.biometric_consent));
    } else {
      setConsentConfirmed(false);
    }
  }, [selectedId, students]);

  useEffect(() => {
    resetGuidedState();
  }, [selectedId]);

  const resetGuidedState = () => {
    stopGuidedCapture();
    setCurrentStepIdx(0);
    stepIdxRef.current = 0;
    setCapturedMap({});
    capturedMapRef.current = {};
    setPoseFeedback(null);
    setCountdownMs(null);
    holdStartRef.current = null;
    setCaptureStatus('Ready to begin 5-direction guided registration.');
  };

  const startCamera = async () => {
    setCameraError('');
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setCameraError(
        'Webcam API is unavailable in this browser context. Ensure you are using localhost or HTTPS.'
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
      setCameraActive(true);
      return true;
    } catch (err) {
      const msg =
        err.name === 'NotAllowedError'
          ? 'Camera permission denied. Allow webcam access in browser site settings and try again.'
          : err.name === 'NotFoundError'
          ? 'No webcam detected on this device.'
          : `Could not access webcam: ${err.message}`;
      setCameraError(msg);
      setCameraActive(false);
      return false;
    }
  };

  const stopCamera = () => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
    setCameraActive(false);
  };

  const captureFrameDataUrl = () => {
    const video = videoRef.current;
    if (!video || !video.videoWidth || !video.videoHeight) return null;
    const canvas = document.createElement('canvas');
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    // Capture unflipped raw camera coordinates for accurate anatomical pose detection
    canvas.getContext('2d').drawImage(video, 0, 0, canvas.width, canvas.height);
    return canvas.toDataURL('image/jpeg', 0.92);
  };

  const stopGuidedCapture = () => {
    guidedActiveRef.current = false;
    setGuidedActive(false);
    if (pollTimerRef.current) {
      clearInterval(pollTimerRef.current);
      pollTimerRef.current = null;
    }
    holdStartRef.current = null;
    setCountdownMs(null);
  };

  const submitGuidedEnroll = async (finalMap) => {
    if (!selectedIdRef.current) {
      setError('Please select a student first.');
      return;
    }
    if (!consentRef.current) {
      setError(
        'Biometric consent must be confirmed before generating and storing FaceNet embeddings.'
      );
      return;
    }

    const directions = GUIDED_DIRECTIONS.map((d) => d.key);
    const images_base64 = directions.map((dir) => finalMap[dir]?.image).filter(Boolean);
    if (images_base64.length !== 5) {
      setError('All 5 face directions (FRONT, UP, DOWN, LEFT, RIGHT) are required.');
      return;
    }

    setSubmitting(true);
    setError('');
    setCaptureStatus('Generating 512-D FaceNet embeddings and validating dimensions...');
    try {
      const res = await api.enrollStudentFaces(selectedIdRef.current, {
        consent_confirmed: true,
        images_base64,
        directions,
        replace_existing: replaceExistingRef.current,
      });
      setEnrollResult(res);
      setCaptureStatus('All 5 directions captured and FaceNet embeddings saved successfully.');
      await loadStudentsBySection(selectedSectionRef.current);
    } catch (err) {
      setError(err.message || 'Failed to generate and store FaceNet embeddings.');
      setCaptureStatus('Embedding generation failed. Review the error and retry.');
    } finally {
      setSubmitting(false);
    }
  };

  const startGuidedCapture = async () => {
    setError('');
    setEnrollResult(null);

    if (!selectedId) {
      setError('Please select a registered student before starting face capture.');
      return;
    }
    if (!consentConfirmed) {
      setError(
        'Please confirm informed biometric consent before starting guided face registration.'
      );
      return;
    }

    let ready = cameraActive;
    if (!ready) {
      ready = await startCamera();
    }
    if (!ready) return;

    let startIdx = GUIDED_DIRECTIONS.findIndex((d) => !capturedMapRef.current[d.key]);
    if (startIdx === -1) {
      setCapturedMap({});
      capturedMapRef.current = {};
      startIdx = 0;
    }

    setCurrentStepIdx(startIdx);
    stepIdxRef.current = startIdx;
    holdStartRef.current = null;
    setCountdownMs(null);
    setPoseFeedback(null);
    guidedActiveRef.current = true;
    setGuidedActive(true);
    setCaptureStatus(GUIDED_DIRECTIONS[startIdx].instruction);

    if (pollTimerRef.current) clearInterval(pollTimerRef.current);
    pollTimerRef.current = setInterval(async () => {
      if (!guidedActiveRef.current || inFlightRef.current) return;
      const frameUrl = captureFrameDataUrl();
      if (!frameUrl) return;

      const idx = stepIdxRef.current;
      const target = GUIDED_DIRECTIONS[idx];
      if (!target) return;

      inFlightRef.current = true;
      try {
        const poseRes = await api.checkStudentPose({
          image_base64: frameUrl,
          target_direction: target.key,
        });
        if (!guidedActiveRef.current) return;

        setPoseFeedback(poseRes);

        if (poseRes.status === 'no_face') {
          holdStartRef.current = null;
          setCountdownMs(null);
          setCaptureStatus(`Paused: No face detected. ${target.instruction}`);
          return;
        }
        if (poseRes.status === 'multiple_faces') {
          holdStartRef.current = null;
          setCountdownMs(null);
          setCaptureStatus(
            `Paused: ${poseRes.faces_detected} faces detected. Please remain alone in the camera frame.`
          );
          return;
        }
        if (!poseRes.pose_matched) {
          holdStartRef.current = null;
          setCountdownMs(null);
          setCaptureStatus(poseRes.message || target.instruction);
          return;
        }

        const now = Date.now();
        if (!holdStartRef.current) {
          holdStartRef.current = now;
        }
        const elapsed = now - holdStartRef.current;
        const remaining = Math.max(0, HOLD_DURATION_MS - elapsed);
        setCountdownMs(remaining);
        setCaptureStatus('Perfect! Capturing your face...');

        if (elapsed >= HOLD_DURATION_MS) {
          const updatedMap = {
            ...capturedMapRef.current,
            [target.key]: {
              image: frameUrl,
              quality_score: poseRes.quality_score,
              yaw_deg: poseRes.yaw_deg,
              pitch_deg: poseRes.pitch_deg,
            },
          };
          capturedMapRef.current = updatedMap;
          setCapturedMap(updatedMap);
          holdStartRef.current = null;
          setCountdownMs(null);

          const nextIdx = idx + 1;
          if (nextIdx >= GUIDED_DIRECTIONS.length) {
            stopGuidedCapture();
            stopCamera();
            setCaptureStatus('All 5 directions captured successfully.');
            await submitGuidedEnroll(updatedMap);
          } else {
            stepIdxRef.current = nextIdx;
            setCurrentStepIdx(nextIdx);
            setPoseFeedback(null);
            setCaptureStatus(GUIDED_DIRECTIONS[nextIdx].instruction);
          }
        }
      } catch (err) {
        holdStartRef.current = null;
        setCountdownMs(null);
        setCaptureStatus(err.message || 'Pose check paused.');
      } finally {
        inFlightRef.current = false;
      }
    }, 400);
  };

  const recaptureDirection = (idx) => {
    const dirKey = GUIDED_DIRECTIONS[idx].key;
    const nextMap = { ...capturedMapRef.current };
    delete nextMap[dirKey];
    capturedMapRef.current = nextMap;
    setCapturedMap(nextMap);
    setCurrentStepIdx(idx);
    stepIdxRef.current = idx;
    setEnrollResult(null);
  };

  const handleManualFileUpload = (e) => {
    const files = Array.from(e.target.files || []);
    if (!files.length) return;
    const remaining = 10 - manualSamples.length;
    files.slice(0, remaining).forEach((file) => {
      const reader = new FileReader();
      reader.onload = () => {
        if (typeof reader.result === 'string') {
          setManualSamples((prev) => (prev.length < 10 ? [...prev, reader.result] : prev));
        }
      };
      reader.readAsDataURL(file);
    });
    e.target.value = '';
  };

  const handleManualEnroll = async () => {
    setError('');
    setEnrollResult(null);
    if (!selectedId) {
      setError('Please select a student first.');
      return;
    }
    if (!consentConfirmed) {
      setError('Biometric consent must be confirmed before saving face embeddings.');
      return;
    }
    if (manualSamples.length === 0) {
      setError('Upload at least 1 face image.');
      return;
    }
    setSubmitting(true);
    try {
      const res = await api.enrollStudentFaces(selectedId, {
        consent_confirmed: true,
        images_base64: manualSamples,
        replace_existing: replaceExisting,
      });
      setEnrollResult(res);
      if (res.accepted_samples > 0) setManualSamples([]);
      await loadStudentsBySection(selectedSectionRef.current);
    } catch (err) {
      setError(err.message || 'Manual photo enrollment failed.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleDeleteBiometrics = async () => {
    if (!selectedStudent) return;
    if (
      !window.confirm(
        `Permanently delete all stored facial embeddings for ${selectedStudent.full_name}?`
      )
    ) {
      return;
    }
    try {
      await api.deleteStudentBiometrics(selectedStudent.id);
      setEnrollResult(null);
      resetGuidedState();
      await loadStudentsBySection(selectedSectionRef.current);
    } catch (err) {
      setError(err.message || 'Failed to delete biometric records.');
    }
  };

  const capturedCount = GUIDED_DIRECTIONS.filter((d) => Boolean(capturedMap[d.key])).length;
  const activeDirection = GUIDED_DIRECTIONS[currentStepIdx] || GUIDED_DIRECTIONS[0];
  const countdownSec = countdownMs !== null ? Math.max(1, Math.ceil(countdownMs / 1000)) : null;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Guided Face Registration</h1>
          <p className="text-sm text-slate-500">
            {isTeacher && teacherSubjects.length > 0
              ? `5-direction landmark capture for students enrolled in ${teacherSubjects
                  .map((s) => s.subject_name)
                  .join(', ')}.`
              : '5-direction landmark & head-pose verification (FRONT, UP, DOWN, LEFT, RIGHT) with FaceNet 512-D embeddings.'}
          </p>
        </div>

        <button
          type="button"
          onClick={() => setShowManualUpload((v) => !v)}
          className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700 self-start"
        >
          <Upload className="w-4 h-4" />
          {showManualUpload ? 'Hide Photo Upload Fallback' : 'Photo Upload Fallback'}
        </button>
      </div>

      {error && (
        <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-sm flex items-start gap-2.5">
          <AlertCircle className="w-4 h-4 mt-0.5 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {enrollResult && (
        <div className="p-5 rounded-2xl bg-white border border-emerald-200 shadow-sm space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-emerald-700 font-semibold">
              <CheckCircle2 className="w-5 h-5" />
              <span>
                Face Registration Complete for {enrollResult.full_name} ({enrollResult.student_id})
              </span>
            </div>
            <StatusBadge variant="success">
              Total Stored Embeddings: {enrollResult.total_stored_embeddings}
            </StatusBadge>
          </div>
          <p className="text-xs text-slate-600">
            Accepted {enrollResult.accepted_samples} sample(s), Rejected{' '}
            {enrollResult.rejected_samples} sample(s).
          </p>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-2">
            {enrollResult.results.map((r) => (
              <div
                key={r.sample_index}
                className={`p-2.5 rounded-xl border text-xs flex flex-col gap-1 ${
                  r.accepted
                    ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                    : 'bg-rose-50 border-rose-200 text-rose-800'
                }`}
              >
                <div className="flex items-center justify-between font-semibold">
                  <span>{r.pose_direction || `Sample #${r.sample_index + 1}`}</span>
                  {r.accepted && (
                    <span className="font-mono">Q: {(r.quality_score * 100).toFixed(0)}%</span>
                  )}
                </div>
                <span className="text-[11px]">{r.message}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
        {/* Left: Guided Webcam Preview & 5-Step Progress */}
        <div className="lg:col-span-3 bg-white rounded-2xl border border-slate-200/80 p-5 shadow-sm space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <Compass className="w-5 h-5 text-blue-600" />
              <div>
                <h2 className="text-base font-semibold text-slate-900">
                  Guided Pose Capture ({capturedCount}/5)
                </h2>
                <p className="text-xs text-slate-500">
                  Current step:{' '}
                  <strong className="text-blue-700">{activeDirection.label}</strong> (
                  {Math.min(capturedCount + (capturedCount < 5 ? 1 : 0), 5)}/5)
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2">
              {!guidedActive ? (
                <button
                  type="button"
                  onClick={startGuidedCapture}
                  disabled={submitting}
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white text-xs font-semibold shadow-sm"
                >
                  <Play className="w-4 h-4" />
                  {capturedCount === 5
                    ? 'Recapture All 5 Directions'
                    : capturedCount > 0
                    ? 'Resume Guided Capture'
                    : 'Start Guided Capture'}
                </button>
              ) : (
                <button
                  type="button"
                  onClick={() => {
                    stopGuidedCapture();
                    stopCamera();
                    setCaptureStatus('Guided capture paused.');
                  }}
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold shadow-sm"
                >
                  <Square className="w-4 h-4" />
                  Stop Capture
                </button>
              )}

              {capturedCount > 0 && !guidedActive && (
                <button
                  type="button"
                  onClick={resetGuidedState}
                  title="Reset 5-direction captures"
                  className="inline-flex items-center gap-1 px-3 py-2 rounded-xl border border-slate-300 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                >
                  <RotateCcw className="w-3.5 h-3.5" />
                  Reset
                </button>
              )}
            </div>
          </div>

          {/* 5-Step Progress Indicator Bar */}
          <div className="space-y-2">
            <div className="w-full h-2 bg-slate-100 rounded-full overflow-hidden">
              <div
                className="h-full bg-blue-600 rounded-full transition-all duration-300"
                style={{ width: `${(capturedCount / 5) * 100}%` }}
              />
            </div>
            <div className="grid grid-cols-5 gap-2">
              {GUIDED_DIRECTIONS.map((dir, idx) => {
                const done = Boolean(capturedMap[dir.key]);
                const isCurrent = !done && idx === currentStepIdx;
                return (
                  <div
                    key={dir.key}
                    className={`px-2 py-1.5 rounded-xl border text-center text-[11px] font-semibold transition-all ${
                      done
                        ? 'bg-emerald-50 border-emerald-300 text-emerald-700'
                        : isCurrent
                        ? 'bg-blue-50 border-blue-400 text-blue-700 ring-2 ring-blue-500/20'
                        : 'bg-slate-50 border-slate-200 text-slate-400'
                    }`}
                  >
                    {idx + 1}. {dir.label} {done ? '✓' : ''}
                  </div>
                );
              })}
            </div>
          </div>

          {cameraError && (
            <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 text-amber-800 text-xs flex items-start gap-2">
              <ShieldAlert className="w-4 h-4 mt-0.5 shrink-0" />
              <span>{cameraError}</span>
            </div>
          )}

          {/* Prominent Direction Instruction & Status Banner */}
          <div
            className={`p-4 rounded-2xl border flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${
              capturedCount === 5
                ? 'bg-emerald-50 border-emerald-200 text-emerald-900'
                : poseFeedback?.status === 'multiple_faces' || poseFeedback?.status === 'no_face'
                ? 'bg-amber-50 border-amber-200 text-amber-900'
                : poseFeedback?.pose_matched
                ? 'bg-emerald-50 border-emerald-200 text-emerald-900'
                : 'bg-blue-50 border-blue-200 text-blue-950'
            }`}
          >
            <div>
              <p className="text-xs font-bold uppercase tracking-wider opacity-75">
                {capturedCount === 5
                  ? 'Completed (5/5)'
                  : `Direction ${currentStepIdx + 1}/5 • ${activeDirection.label}`}
              </p>
              <p className="text-base font-bold mt-0.5">
                {capturedCount === 5
                  ? 'All 5 directions captured successfully.'
                  : activeDirection.instruction}
              </p>
              <p className="text-xs mt-1 font-medium">{captureStatus}</p>
            </div>

            {guidedActive && poseFeedback && (
              <div className="text-right shrink-0 font-mono text-[11px] bg-white/80 px-3 py-2 rounded-xl border border-black/10">
                <div>Detected: {poseFeedback.detected_direction}</div>
                <div>
                  Yaw: {poseFeedback.yaw_deg}° • Pitch: {poseFeedback.pitch_deg}°
                </div>
              </div>
            )}
          </div>

          {/* Large Live Webcam Preview with Visual Head-Position Guide */}
          <div className="relative aspect-video bg-slate-950 rounded-2xl overflow-hidden flex items-center justify-center border border-slate-800 shadow-inner">
            <video
              ref={videoRef}
              playsInline
              muted
              className={`w-full h-full object-cover scale-x-[-1] ${
                cameraActive ? 'block' : 'hidden'
              }`}
            />

            {cameraActive && (
              <div className="absolute inset-0 pointer-events-none flex items-center justify-center">
                <div
                  className={`w-48 h-64 rounded-[50%] border-2 border-dashed transition-colors ${
                    poseFeedback?.pose_matched
                      ? 'border-emerald-400 shadow-[0_0_25px_rgba(16,185,129,0.35)]'
                      : poseFeedback?.status === 'no_face' ||
                        poseFeedback?.status === 'multiple_faces'
                      ? 'border-amber-400'
                      : 'border-blue-400/80'
                  }`}
                />
              </div>
            )}

            {cameraActive && guidedActive && capturedCount < 5 && (
              <div className="absolute top-3 left-3 right-3 flex items-start justify-between gap-2 pointer-events-none">
                <DirectionVisualGuide
                  direction={activeDirection.key}
                  poseMatched={Boolean(poseFeedback?.pose_matched)}
                  countdownSec={countdownSec}
                />
                {poseFeedback?.pose_matched && countdownSec !== null && (
                  <div className="px-4 py-2 rounded-2xl bg-emerald-600 text-white font-bold text-sm shadow-lg animate-pulse">
                    Hold steady: {countdownSec}s
                  </div>
                )}
              </div>
            )}

            {!cameraActive && (
              <div className="text-center text-slate-400 p-6 space-y-2">
                <ScanFace className="w-14 h-14 mx-auto text-slate-600" />
                <p className="text-sm font-medium text-slate-200">
                  Guided 5-Direction Camera Ready
                </p>
                <p className="text-xs text-slate-500 max-w-md mx-auto">
                  Select a student, confirm biometric consent, and click &ldquo;Start Guided
                  Capture&rdquo; to automatically capture FRONT, UP, DOWN, LEFT, and RIGHT poses.
                </p>
              </div>
            )}
          </div>

          {/* Captured 5-Direction Thumbnail Grid */}
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 pt-1">
            {GUIDED_DIRECTIONS.map((dir, idx) => {
              const sample = capturedMap[dir.key];
              return (
                <div
                  key={dir.key}
                  className={`rounded-xl border overflow-hidden flex flex-col ${
                    sample
                      ? 'border-emerald-300 bg-emerald-50/40'
                      : idx === currentStepIdx && guidedActive
                      ? 'border-blue-400 bg-blue-50/40'
                      : 'border-slate-200 bg-slate-50'
                  }`}
                >
                  <div className="aspect-square bg-slate-900 relative flex items-center justify-center">
                    {sample ? (
                      <>
                        <img
                          src={sample.image}
                          alt={dir.label}
                          className="w-full h-full object-cover scale-x-[-1]"
                        />
                        {!guidedActive && (
                          <button
                            type="button"
                            onClick={() => recaptureDirection(idx)}
                            className="absolute bottom-1.5 right-1.5 px-2 py-0.5 rounded-lg bg-slate-900/80 text-white text-[10px] font-semibold hover:bg-blue-600"
                          >
                            Redo
                          </button>
                        )}
                      </>
                    ) : (
                      <span className="text-[11px] font-semibold text-slate-500">
                        {dir.label}
                      </span>
                    )}
                  </div>
                  <div className="px-2 py-1.5 flex items-center justify-between text-[11px]">
                    <span className="font-semibold text-slate-700">{dir.label}</span>
                    {sample ? (
                      <span className="font-mono text-emerald-700">
                        {(sample.quality_score * 100).toFixed(0)}%
                      </span>
                    ) : (
                      <span className="text-slate-400">Pending</span>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Right: Student Selection, Consent & Controls */}
        <div className="lg:col-span-2 space-y-5">
          <div className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-sm space-y-5">
            <h2 className="text-base font-semibold text-slate-900">
              Student &amp; Biometric Consent
            </h2>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                Step 1: Select Section
              </label>
              <select
                value={selectedSection}
                onChange={(e) => handleSectionChange(e.target.value)}
                disabled={guidedActive || loadingSections}
                className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm bg-white disabled:bg-slate-100 focus:outline-none focus:ring-2 focus:ring-blue-500"
              >
                <option value="">
                  {loadingSections
                    ? 'Loading sections...'
                    : sections.length === 0
                    ? '-- No sections available --'
                    : '-- Select a section --'}
                </option>
                {sections.map((sec) => (
                  <option key={sec.id} value={sec.name}>
                    {sec.name.toLowerCase() === 'other' ? 'Other' : `Section ${sec.name}`} (
                    {sec.student_count} student{sec.student_count === 1 ? '' : 's'})
                  </option>
                ))}
              </select>
              {!loadingSections && sections.length === 0 && (
                <p className="text-[11px] text-amber-700 mt-1.5">
                  {isTeacher
                    ? 'No sections with enrolled students found for your assigned subjects.'
                    : 'No active sections configured. Add a section in Section Management first.'}
                </p>
              )}
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                Step 2: Select Registered Student
              </label>
              <select
                value={selectedId}
                onChange={(e) => setSelectedId(e.target.value)}
                disabled={
                  !selectedSection || loadingStudents || students.length === 0 || guidedActive
                }
                className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm bg-white disabled:bg-slate-100 disabled:text-slate-400 focus:outline-none focus:ring-2 focus:ring-blue-500"
              >
                <option value="">
                  {!selectedSection
                    ? '-- Select a section first --'
                    : loadingStudents
                    ? 'Loading students...'
                    : students.length === 0
                    ? '-- No students in this section --'
                    : '-- Choose a student --'}
                </option>
                {students.map((st) => (
                  <option key={st.id} value={st.id}>
                    {st.student_id} — {st.full_name} ({st.face_samples_count} samples)
                  </option>
                ))}
              </select>
              {selectedSection && !loadingStudents && students.length === 0 && (
                <p className="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded-xl px-3 py-2 mt-2">
                  No registered students exist in{' '}
                  {selectedSection.toLowerCase() === 'other'
                    ? 'Other'
                    : `Section ${selectedSection}`}
                  {isTeacher ? ' for your assigned subjects' : ''}.
                </p>
              )}
            </div>

            {selectedStudent && (
              <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-2 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-slate-900 text-sm">
                    {selectedStudent.full_name}
                  </span>
                  <StatusBadge
                    variant={selectedStudent.face_samples_count > 0 ? 'success' : 'warning'}
                  >
                    {selectedStudent.face_samples_count} stored embeddings
                  </StatusBadge>
                </div>
                <p className="text-slate-600">
                  ID: <span className="font-mono">{selectedStudent.student_id}</span> •{' '}
                  {selectedStudent.department}
                </p>
                <p className="text-slate-600">
                  {selectedStudent.course} (Semester {selectedStudent.semester} •{' '}
                  {(selectedStudent.section || 'A').toLowerCase() === 'other'
                    ? 'Other'
                    : `Section ${selectedStudent.section || 'A'}`}
                  )
                </p>
                {selectedStudent.face_samples_count >= 10 && !replaceExisting && (
                  <p className="text-[11px] font-medium text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-2.5 py-1.5">
                    10/10 embedding slots are currently stored. Enable &ldquo;Replace existing face
                    embeddings&rdquo; below only if you want to overwrite them.
                  </p>
                )}
                {selectedStudent.face_samples_count > 0 && (
                  <button
                    type="button"
                    onClick={handleDeleteBiometrics}
                    className="mt-2 inline-flex items-center gap-1.5 text-rose-600 hover:text-rose-700 font-semibold"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                    Delete Existing Biometric Records
                  </button>
                )}
              </div>
            )}

            <label className="flex items-start gap-2.5 p-3.5 rounded-xl bg-blue-50/70 border border-blue-200 cursor-pointer">
              <input
                type="checkbox"
                checked={consentConfirmed}
                onChange={(e) => setConsentConfirmed(e.target.checked)}
                className="mt-0.5 rounded border-slate-300 text-blue-600 focus:ring-blue-500"
              />
              <span className="text-xs text-slate-700 leading-relaxed">
                <strong>Informed Consent Required:</strong> I confirm the selected student has
                consented to capture 5-direction facial samples and store private 512-D FaceNet
                embeddings strictly for attendance tracking.
              </span>
            </label>

            <label className="flex items-center gap-2.5 text-xs text-slate-700 cursor-pointer">
              <input
                type="checkbox"
                checked={replaceExisting}
                onChange={(e) => setReplaceExisting(e.target.checked)}
                className="rounded border-slate-300 text-blue-600 focus:ring-blue-500"
              />
              <span>
                Replace existing face embeddings when enrolling (off by default — appends safely)
              </span>
            </label>

            {capturedCount === 5 && (
              <button
                type="button"
                onClick={() => submitGuidedEnroll(capturedMap)}
                disabled={submitting || !selectedId || !consentConfirmed}
                className="w-full py-3 px-4 rounded-xl bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white font-semibold text-sm shadow-md shadow-emerald-600/20"
              >
                {submitting
                  ? 'Generating FaceNet Embeddings...'
                  : 'Save 5-Direction FaceNet Embeddings'}
              </button>
            )}

            <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 text-[11px] text-slate-600 space-y-1">
              <p className="font-semibold text-slate-800">How Guided Capture Works:</p>
              <p>1. Align your face with each prompt: FRONT → UP → DOWN → LEFT → RIGHT.</p>
              <p>2. Hold each correct pose steady for 2 seconds to auto-capture.</p>
              <p>3. Capture pauses automatically if no face or multiple faces appear.</p>
            </div>
          </div>

          {/* Optional Manual Photo Upload Fallback */}
          {showManualUpload && (
            <div className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-sm space-y-4">
              <h3 className="text-sm font-semibold text-slate-900">
                Manual Photo Upload (Fallback)
              </h3>
              <input
                ref={fileInputRef}
                type="file"
                accept="image/*"
                multiple
                onChange={handleManualFileUpload}
                className="hidden"
              />
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-slate-300 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                >
                  <Upload className="w-4 h-4" />
                  Choose Face Photos ({manualSamples.length}/10)
                </button>
                {manualSamples.length > 0 && (
                  <button
                    type="button"
                    onClick={() => setManualSamples([])}
                    className="text-xs text-rose-600 hover:underline ml-auto"
                  >
                    Clear
                  </button>
                )}
              </div>

              {manualSamples.length > 0 && (
                <div className="grid grid-cols-4 gap-2">
                  {manualSamples.map((src, idx) => (
                    <img
                      key={idx}
                      src={src}
                      alt={`Upload ${idx + 1}`}
                      className="w-full aspect-square object-cover rounded-lg border border-slate-200"
                    />
                  ))}
                </div>
              )}

              <button
                type="button"
                onClick={handleManualEnroll}
                disabled={submitting || !selectedId || manualSamples.length === 0}
                className="w-full py-2.5 px-4 rounded-xl bg-slate-900 hover:bg-slate-800 disabled:opacity-50 text-white text-xs font-semibold"
              >
                {submitting
                  ? 'Processing...'
                  : `Upload & Generate Embeddings (${manualSamples.length})`}
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
