'use client';

import { useState, useEffect, useMemo } from 'react';
import Link from 'next/link';
import {
  CheckCircle2,
  Clock,
  AlertTriangle,
  Send,
  Volume2,
  RefreshCw,
  PlusCircle,
  Play,
  Languages,
  Check,
  PhoneCall,
  Sparkles,
  Siren,
  Phone,
  ShieldCheck,
  UserCheck,
  X
} from 'lucide-react';
import { api, ReminderLog, TTSResponse, SARVAM_LANGUAGES } from '@/lib/api';
import CaregiverAuthScreen from '@/components/CaregiverAuthScreen';
import { useAuth } from '@/context/AuthContext';

export default function DashboardPage() {
  const { user, loading: authLoading } = useAuth();

  const [logs, setLogs] = useState<ReminderLog[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  // Quick TTS Voice Preview state
  const [testPatient, setTestPatient] = useState('Aaji');
  const [testMedicine, setTestMedicine] = useState('BP chi goli');
  const [testInstruction, setTestInstruction] = useState('nashta zalyavar');
  const [testLang, setTestLang] = useState('mr-IN');
  const [ttsLoading, setTtsLoading] = useState(false);
  const [ttsResult, setTtsResult] = useState<TTSResponse | null>(null);

  const [bannerDismissed, setBannerDismissed] = useState(false);
  const [resolving, setResolving] = useState(false);
  const [showEmergencyModal, setShowEmergencyModal] = useState(false);

  const activeEmergencyLogs = useMemo(() => logs.filter((l) => l.status === 'EMERGENCY'), [logs]);

  const fetchLogs = async () => {
    try {
      const data = await api.getLogs();
      setLogs(data);
    } catch (err) {
      console.error('Error fetching reminder logs:', err);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  const handleResolveAllEmergencies = async () => {
    setResolving(true);
    try {
      await api.resolveAllEmergencies();
      setBannerDismissed(true);
      fetchLogs();
    } catch (err: any) {
      alert(`Could not resolve emergencies: ${err.message}`);
    } finally {
      setResolving(false);
    }
  };

  const handleResolveSingleEmergency = async (logId: string) => {
    try {
      await api.resolveEmergency(logId);
      fetchLogs();
    } catch (err: any) {
      alert(`Could not resolve emergency: ${err.message}`);
    }
  };

  useEffect(() => {
    if (user) {
      fetchLogs();
      const interval = setInterval(fetchLogs, 15000); // 15-second polling
      return () => clearInterval(interval);
    }
  }, [user]);

  const handleManualRefresh = () => {
    setRefreshing(true);
    fetchLogs();
  };

  const handleTestTTS = async () => {
    setTtsLoading(true);
    try {
      const res = await api.generateTTS({
        patientName: testPatient,
        medicine: testMedicine,
        instruction: testInstruction,
        language: testLang,
      });
      setTtsResult(res);
    } catch (err: any) {
      alert(`TTS preview error: ${err.message}`);
    } finally {
      setTtsLoading(false);
    }
  };

  // --------------------------------------------------------------------------
  // Deduplicated Dose Metrics Computation
  // Multiple snoozes for ONE reminder dose must NOT inflate the denominator (e.g. 1/7).
  // We group logs into distinct dose events by schedule and day/time slot.
  // --------------------------------------------------------------------------
  const doseMetrics = useMemo(() => {
    if (!logs || logs.length === 0) {
      return {
        totalDoses: 0,
        takenDoses: 0,
        snoozedDoses: 0,
        missedDoses: 0,
        emergencyDoses: 0,
        totalSnoozeEvents: 0,
        adherenceRate: null,
      };
    }

    // Direct count of all emergency / distress events across all logs
    const emergencyEvents = logs.filter((l) => l.status === 'EMERGENCY').length;

    // Group logs by schedule + date + scheduled reminder time
    const doseGroups: Record<
      string,
      {
        logs: ReminderLog[];
        outcome: 'TAKEN' | 'EMERGENCY' | 'MISSED' | 'SNOOZED' | 'PENDING';
      }
    > = {};

    let totalSnoozeEvents = 0;

    for (const log of logs) {
      if (log.status === 'SNOOZED') totalSnoozeEvents++;

      const datePart = new Date(log.scheduled_for).toISOString().split('T')[0];
      const timePart = log.reminder_time || '';
      const key = `${log.schedule_id}_${datePart}_${timePart}`;

      if (!doseGroups[key]) {
        doseGroups[key] = { logs: [], outcome: 'PENDING' };
      }
      doseGroups[key].logs.push(log);
    }

    // Determine the terminal status for each distinct dose event
    let takenDoses = 0;
    let missedDoses = 0;
    let snoozedDoses = 0;

    for (const key in doseGroups) {
      const groupLogs = doseGroups[key].logs;
      const statuses = groupLogs.map((l) => l.status);

      // 1. If distress/emergency reported in this dose slot, prioritize EMERGENCY flag
      if (statuses.includes('EMERGENCY')) {
        doseGroups[key].outcome = 'EMERGENCY';
      }
      // 2. If confirmed TAKEN at any point, dose is TAKEN
      if (statuses.includes('TAKEN')) {
        if (doseGroups[key].outcome !== 'EMERGENCY') {
          doseGroups[key].outcome = 'TAKEN';
        }
        takenDoses++;
      }
      // 3. If explicit MISSED (> 30m timeout), dose is MISSED
      else if (statuses.includes('MISSED')) {
        if (doseGroups[key].outcome !== 'EMERGENCY') {
          doseGroups[key].outcome = 'MISSED';
        }
        missedDoses++;
      }
      // 4. If currently in SNOOZED state awaiting retry
      else if (statuses.includes('SNOOZED')) {
        if (doseGroups[key].outcome !== 'EMERGENCY') {
          doseGroups[key].outcome = 'SNOOZED';
        }
        snoozedDoses++;
      } else {
        if (doseGroups[key].outcome !== 'EMERGENCY') {
          doseGroups[key].outcome = 'PENDING';
        }
      }
    }

    const totalDoses = Object.keys(doseGroups).length;
    // Adherence: Taken doses divided by total distinct prescribed doses
    const adherenceRate = totalDoses > 0 ? Math.round((takenDoses / totalDoses) * 100) : null;

    return {
      totalDoses,
      takenDoses,
      snoozedDoses,
      missedDoses,
      emergencyDoses: emergencyEvents,
      totalSnoozeEvents,
      adherenceRate,
    };
  }, [logs]);

  // Wait until initial client auth check completes
  if (authLoading) {
    return (
      <div className="py-24 text-center text-slate-400 flex items-center justify-center gap-2">
        <RefreshCw className="w-5 h-5 animate-spin" />
        <span>Loading MediBuddy Caregiver Portal...</span>
      </div>
    );
  }

  // REQUIREMENT 1: Home Screen - Login Screen if caregiver is not logged in
  if (!user) {
    return <CaregiverAuthScreen />;
  }

  // Once authenticated, display Today's Adherence Dashboard
  const {
    totalDoses,
    takenDoses,
    snoozedDoses,
    missedDoses,
    emergencyDoses,
    totalSnoozeEvents,
    adherenceRate,
  } = doseMetrics;

  return (
    <div className="space-y-8 animate-in fade-in">
      {/* Top Welcome & Actions Bar */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 bg-white p-5 rounded-2xl border border-slate-200/80 shadow-sm">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-xl sm:text-2xl font-bold tracking-tight text-slate-900">
              Today&apos;s Adherence Dashboard
            </h1>
            <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-100 text-emerald-800">
              <UserCheck className="w-3.5 h-3.5 text-emerald-600" />
              Verified Caregiver
            </span>
          </div>
          <p className="text-xs sm:text-sm text-slate-500 mt-1">
            Logged in as <strong className="text-slate-800">{user.name}</strong> ({user.whatsapp_number})
          </p>
        </div>

        <div className="flex items-center gap-2 sm:gap-3">
          <button
            onClick={handleManualRefresh}
            disabled={refreshing}
            className="inline-flex items-center gap-1.5 px-3 py-2 text-xs sm:text-sm font-medium text-slate-700 bg-white border border-slate-300 rounded-lg hover:bg-slate-50 transition-colors shadow-sm disabled:opacity-60"
          >
            <RefreshCw className={`w-4 h-4 ${refreshing ? 'animate-spin' : ''}`} />
            Refresh
          </button>

          <Link
            href="/schedules"
            className="inline-flex items-center gap-1.5 px-3.5 py-2 text-xs sm:text-sm font-medium text-white bg-emerald-600 rounded-lg hover:bg-emerald-700 transition shadow-sm shadow-emerald-600/20"
          >
            <PlusCircle className="w-4 h-4" />
            Add Schedule / Elder
          </Link>
        </div>
      </div>

      {/* Emergency Distress Banner (Strictly for Emergency Intents) */}
      {emergencyDoses > 0 && !bannerDismissed && (
        <div className="p-4 rounded-xl bg-gradient-to-r from-red-600 via-rose-600 to-rose-700 text-white shadow-lg flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div
            onClick={() => setShowEmergencyModal(true)}
            className="flex items-center gap-3 cursor-pointer hover:opacity-95 transition"
            title="Click to view full distress details and elder voice transcript"
          >
            <div className="w-10 h-10 rounded-lg bg-white/20 flex items-center justify-center flex-shrink-0 animate-pulse">
              <Siren className="w-6 h-6 text-white" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h2 className="font-bold text-sm sm:text-base">
                  URGENT: {emergencyDoses} Elder Distress Alert{emergencyDoses > 1 ? 's' : ''} Active!
                </h2>
                <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-white/20 uppercase tracking-wide">
                  Attention Required
                </span>
              </div>
              <p className="text-xs text-rose-100 mt-0.5">
                Elder indicated distress or acute pain. Click to review spoken transcript, audio recording &amp; contacts.
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 self-start sm:self-auto flex-shrink-0">
            <button
              type="button"
              onClick={() => setShowEmergencyModal(true)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white text-rose-700 hover:bg-rose-50 text-xs font-bold transition shadow-sm"
              title="View full distress details, elder phone, and spoken voice note"
            >
              <Siren className="w-3.5 h-3.5 text-rose-600" />
              <span>Review Details</span>
            </button>

            <button
              type="button"
              onClick={handleResolveAllEmergencies}
              disabled={resolving}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-rose-800/80 hover:bg-rose-900 text-white text-xs font-semibold transition border border-rose-500/50 shadow-sm disabled:opacity-60"
              title="Confirm that caregiver has attended to the elder and resolve active distress alert"
            >
              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
              <span>{resolving ? 'Resolving...' : 'Mark Resolved'}</span>
            </button>

            <button
              type="button"
              onClick={() => setBannerDismissed(true)}
              className="p-1.5 text-rose-200 hover:text-white hover:bg-white/10 rounded-lg transition"
              title="Dismiss banner for this session"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>
      )}

      {/* KPI Stats Cards (Deduplicated Doses - Multiple snoozes do NOT inflate denominator) */}
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
        {/* Adherence Rate */}
        <div className="bg-white p-5 rounded-xl border border-slate-200/80 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Adherence Rate
            </span>
            <span className="w-8 h-8 rounded-lg bg-emerald-50 text-emerald-600 flex items-center justify-center">
              <Check className="w-4 h-4" />
            </span>
          </div>
          <div className="mt-3 flex items-baseline gap-2">
            <span className="text-3xl font-bold text-slate-900">
              {adherenceRate !== null ? `${adherenceRate}%` : '-'}
            </span>
            <span className="text-xs text-slate-500">
              {takenDoses}/{totalDoses} doses
            </span>
          </div>
          <div className="mt-3 w-full bg-slate-100 h-1.5 rounded-full overflow-hidden">
            <div
              className="bg-emerald-500 h-full rounded-full transition-all duration-500"
              style={{ width: `${adherenceRate ?? 0}%` }}
            ></div>
          </div>
          <p className="text-[10px] text-slate-400 mt-2">Deduplicated per reminder dose</p>
        </div>

        {/* Doses Taken */}
        <div className="bg-white p-5 rounded-xl border border-slate-200/80 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Doses Taken
            </span>
            <span className="w-8 h-8 rounded-lg bg-emerald-50 text-emerald-600 flex items-center justify-center">
              <CheckCircle2 className="w-4 h-4" />
            </span>
          </div>
          <div className="mt-3">
            <span className="text-3xl font-bold text-emerald-600">{takenDoses}</span>
            <p className="text-xs text-slate-400 mt-1">Confirmed voice replies</p>
          </div>
        </div>

        {/* Snoozed Doses */}
        <div className="bg-white p-5 rounded-xl border border-slate-200/80 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Snoozed (+15m)
            </span>
            <span className="w-8 h-8 rounded-lg bg-amber-50 text-amber-600 flex items-center justify-center">
              <Clock className="w-4 h-4" />
            </span>
          </div>
          <div className="mt-3">
            <span className="text-3xl font-bold text-amber-600">{snoozedDoses}</span>
            <p className="text-xs text-slate-400 mt-1">
              {totalSnoozeEvents > 0 ? `${totalSnoozeEvents} snooze events handled` : 'Awaiting retry'}
            </p>
          </div>
        </div>

        {/* Missed Doses (Strictly > 30m non-response, NOT emergency) */}
        <div className="bg-white p-5 rounded-xl border border-slate-200/80 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Missed Doses
            </span>
            <span className="w-8 h-8 rounded-lg bg-orange-50 text-orange-600 flex items-center justify-center">
              <AlertTriangle className="w-4 h-4" />
            </span>
          </div>
          <div className="mt-3">
            <span className="text-3xl font-bold text-orange-600">{missedDoses}</span>
            <p className="text-xs text-slate-400 mt-1">&gt; 30m non-response</p>
          </div>
        </div>

        {/* Emergency Escalations (Separated from Missed) */}
        <div
          onClick={() => emergencyDoses > 0 && setShowEmergencyModal(true)}
          className={`p-5 rounded-xl border shadow-sm ${
            emergencyDoses > 0
              ? 'bg-rose-50 border-rose-300 cursor-pointer hover:border-rose-500 hover:shadow-md transition'
              : 'bg-white border-slate-200/80'
          }`}
          title={emergencyDoses > 0 ? 'Click to view full emergency distress details' : undefined}
        >
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-rose-600">
              Distress / Emergency
            </span>
            <span
              className={`w-8 h-8 rounded-lg flex items-center justify-center ${
                emergencyDoses > 0 ? 'bg-rose-600 text-white animate-pulse' : 'bg-rose-100 text-rose-700'
              }`}
            >
              <Siren className="w-4 h-4" />
            </span>
          </div>
          <div className="mt-3">
            <span className="text-3xl font-bold text-rose-700">{emergencyDoses}</span>
            <p className="text-xs text-slate-500 mt-1">
              {emergencyDoses > 0 ? 'Click to review distress triage' : 'No active alerts'}
            </p>
          </div>
        </div>
      </div>

      {/* Main Grid: Live Logs + Voice Preview Studio */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        {/* Left 2 Cols: Live Reminder Log Table */}
        <div className="lg:col-span-2 space-y-4">
          <div className="bg-white border border-slate-200/80 rounded-xl shadow-sm overflow-hidden">
            <div className="p-5 border-b border-slate-100 flex items-center justify-between">
              <div>
                <h2 className="text-base font-semibold text-slate-900">Today&apos;s Medication Logs</h2>
                <p className="text-xs text-slate-500">
                  Live WhatsApp status, verified elder &amp; medicine details, and voice transcripts
                </p>
              </div>
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium bg-emerald-50 text-emerald-700 border border-emerald-200/70">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-ping"></span>
                Live Updates Listening
              </span>
            </div>

            {loading ? (
              <div className="p-12 text-center text-slate-400">Loading reminder logs...</div>
            ) : logs.length === 0 ? (
              <div className="p-12 text-center">
                <Clock className="w-10 h-10 text-slate-300 mx-auto mb-3" />
                <p className="text-sm font-medium text-slate-700">No reminder logs found for today</p>
                <p className="text-xs text-slate-400 mt-1">
                  Reminders will trigger automatically based on active schedules.
                </p>
              </div>
            ) : (
              <div className="divide-y divide-slate-100 overflow-x-auto">
                <table className="min-w-full text-left text-sm">
                  <thead className="bg-slate-50/70 text-slate-500 font-medium text-xs">
                    <tr>
                      <th className="px-5 py-3">Scheduled Time</th>
                      <th className="px-5 py-3">Patient &amp; Medicine</th>
                      <th className="px-5 py-3">Status</th>
                      <th className="px-5 py-3">Elder Voice Reply</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {logs.map((log) => {
                      const isEmergency = log.status === 'EMERGENCY';
                      const isMissed = log.status === 'MISSED';

                      const statusStyles = {
                        TAKEN: 'bg-emerald-50 text-emerald-700 border-emerald-200',
                        SNOOZED: 'bg-amber-50 text-amber-700 border-amber-200',
                        MISSED: 'bg-rose-50 text-rose-700 border-rose-200',
                        EMERGENCY: 'bg-red-100 text-red-800 border-red-300 font-bold animate-pulse',
                        RESOLVED: 'bg-emerald-50 text-emerald-800 border-emerald-200',
                        SENT: 'bg-blue-50 text-blue-700 border-blue-200',
                        PENDING: 'bg-slate-100 text-slate-700 border-slate-200',
                      }[log.status] || 'bg-slate-100 text-slate-700 border-slate-200';

                      const dateStr = new Date(log.scheduled_for).toLocaleTimeString([], {
                        hour: '2-digit',
                        minute: '2-digit',
                      });

                      return (
                        <tr
                          key={log.id}
                          className={`transition-colors ${
                            isEmergency
                              ? 'bg-red-50/70 hover:bg-red-100/60'
                              : isMissed
                              ? 'bg-rose-50/30 hover:bg-rose-50/60'
                              : 'hover:bg-slate-50/60'
                          }`}
                        >
                          <td className="px-5 py-4 whitespace-nowrap text-slate-600 font-mono text-xs">
                            {dateStr}
                          </td>
                          <td className="px-5 py-4">
                            <div className="flex items-center gap-1.5">
                              <span className="font-semibold text-slate-900">
                                {log.patient_name || 'Elder'}
                              </span>
                              {log.patient_phone && (
                                <span className="text-[10px] text-slate-400 font-mono">
                                  ({log.patient_phone})
                                </span>
                              )}
                            </div>
                            <div className="text-xs font-medium text-emerald-700 mt-0.5">
                              💊 {log.medicine_name || 'Prescription Dose'}
                            </div>
                            {log.dosage_instruction && (
                              <div className="text-[11px] text-slate-500 italic mt-0.5">
                                &ldquo;{log.dosage_instruction}&rdquo;
                              </div>
                            )}
                          </td>
                          <td className="px-5 py-4 whitespace-nowrap">
                            {isEmergency ? (
                              <div className="flex flex-col items-start gap-1.5">
                                <span className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold border ${statusStyles}`}>
                                  <Siren className="w-3 h-3 text-red-600 animate-bounce" />
                                  <span>🚨 EMERGENCY</span>
                                </span>
                                <button
                                  type="button"
                                  onClick={() => handleResolveSingleEmergency(log.id)}
                                  className="inline-flex items-center gap-1 px-2 py-0.5 text-[10px] font-semibold text-emerald-700 hover:text-white bg-emerald-50 hover:bg-emerald-600 border border-emerald-200 hover:border-emerald-600 rounded-md transition shadow-xs"
                                  title="Mark this emergency as attended and resolved"
                                >
                                  <CheckCircle2 className="w-3 h-3" />
                                  <span>Mark Resolved</span>
                                </button>
                              </div>
                            ) : log.status === 'RESOLVED' ? (
                              <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold border bg-emerald-50 text-emerald-800 border-emerald-200">
                                <CheckCircle2 className="w-3 h-3 text-emerald-600" />
                                <span>Resolved (Attended)</span>
                              </span>
                            ) : (
                              <span
                                className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold border ${statusStyles}`}
                              >
                                {log.status}
                              </span>
                            )}
                          </td>
                          <td className="px-5 py-4">
                            {log.raw_transcript ? (
                              <div className="space-y-1">
                                <p
                                  className={`text-xs p-2 rounded border italic ${
                                    isEmergency
                                      ? 'bg-red-100/80 text-red-900 border-red-200 font-medium'
                                      : 'bg-slate-50 text-slate-800 border-slate-100'
                                  }`}
                                >
                                  &ldquo;{log.raw_transcript}&rdquo;
                                </p>
                                {log.audio_reply_url && (
                                  <audio
                                    controls
                                    src={log.audio_reply_url}
                                    className="h-7 w-48 mt-1"
                                  />
                                )}
                              </div>
                            ) : (
                              <span className="text-xs text-slate-400">Awaiting voice reply...</span>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>

        {/* Right 1 Col: Test Voice Reminder (Sarvam AI TTS Studio) */}
        <div className="space-y-4">
          <div className="bg-gradient-to-br from-white to-emerald-50/30 border border-slate-200 rounded-xl p-5 shadow-sm">
            <div className="flex items-center gap-2 mb-3">
              <div className="w-8 h-8 rounded-lg bg-emerald-100 text-emerald-800 flex items-center justify-center">
                <Volume2 className="w-4 h-4" />
              </div>
              <div>
                <h3 className="font-semibold text-slate-900 text-sm">Instant Voice Note Preview</h3>
                <p className="text-xs text-slate-500">Regional Voice Preview (All 11 Languages)</p>
              </div>
            </div>

            <p className="text-xs text-slate-600 mb-4">
              Test how medication reminders sound in any of the 11 regional languages before delivering the voice note.
            </p>

            <div className="space-y-3">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">
                  Elder Name
                </label>
                <input
                  type="text"
                  value={testPatient}
                  onChange={(e) => setTestPatient(e.target.value)}
                  className="w-full text-xs px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-emerald-500"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">
                  Medicine Name
                </label>
                <input
                  type="text"
                  value={testMedicine}
                  onChange={(e) => setTestMedicine(e.target.value)}
                  className="w-full text-xs px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-emerald-500"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">
                  Dosage Instruction
                </label>
                <input
                  type="text"
                  value={testInstruction}
                  onChange={(e) => setTestInstruction(e.target.value)}
                  className="w-full text-xs px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-emerald-500"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">
                  Regional Voice Language
                </label>
                <select
                  value={testLang}
                  onChange={(e) => setTestLang(e.target.value)}
                  className="w-full text-xs px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-emerald-500 bg-white"
                >
                  {SARVAM_LANGUAGES.map((lang) => (
                    <option key={lang.code} value={lang.code}>
                      {lang.name} ({lang.native}) — {lang.code}
                    </option>
                  ))}
                </select>
              </div>

              <button
                onClick={handleTestTTS}
                disabled={ttsLoading}
                className="w-full py-2.5 px-4 bg-emerald-600 text-white text-xs font-semibold rounded-lg hover:bg-emerald-700 transition flex items-center justify-center gap-2 shadow-sm disabled:opacity-60"
              >
                {ttsLoading ? (
                  <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <Play className="w-3.5 h-3.5 fill-current" />
                )}
                Generate Regional Voice Preview
              </button>
            </div>

            {ttsResult && (
              <div className="mt-4 p-3 bg-white border border-emerald-200 rounded-lg space-y-2">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-semibold text-slate-800">Generated Voice Prompt:</span>
                  <span className="text-[10px] text-emerald-600 font-mono">
                    {ttsResult.is_mock ? 'Sample Audio' : 'HD Voice Audio'}
                  </span>
                </div>
                <p className="text-xs text-slate-600 italic bg-slate-50 p-2 rounded">
                  &ldquo;{ttsResult.prompt}&rdquo;
                </p>
                <audio
                  controls
                  autoPlay
                  src={ttsResult.audio_url}
                  className="w-full h-8 mt-2"
                />
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Emergency Distress Details Modal */}
      {showEmergencyModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-in fade-in">
          <div className="bg-white w-full max-w-2xl rounded-2xl shadow-2xl border border-rose-200 overflow-hidden flex flex-col max-h-[90vh]">
            {/* Modal Header */}
            <div className="p-5 bg-gradient-to-r from-red-600 via-rose-600 to-rose-700 text-white flex items-center justify-between">
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-xl bg-white/20 flex items-center justify-center animate-pulse flex-shrink-0">
                  <Siren className="w-6 h-6 text-white" />
                </div>
                <div>
                  <h3 className="font-bold text-base sm:text-lg">
                    Emergency Distress Escalation Details
                  </h3>
                  <p className="text-xs text-rose-100">
                    {activeEmergencyLogs.length} active emergency alert{activeEmergencyLogs.length > 1 ? 's' : ''} requiring caregiver triage
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setShowEmergencyModal(false)}
                className="p-1.5 text-rose-200 hover:text-white hover:bg-white/10 rounded-lg transition"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {/* Modal Content / Active Incidents */}
            <div className="p-6 overflow-y-auto space-y-4 flex-1">
              {activeEmergencyLogs.length === 0 ? (
                <div className="text-center py-8 text-slate-500 space-y-2">
                  <CheckCircle2 className="w-10 h-10 text-emerald-500 mx-auto" />
                  <p className="text-sm font-semibold text-slate-800">All emergency alerts have been attended and resolved!</p>
                  <p className="text-xs text-slate-400">There are no active distress escalations at this time.</p>
                </div>
              ) : (
                activeEmergencyLogs.map((log) => {
                  const caregiverList = log.caregiver_whatsapp
                    ? log.caregiver_whatsapp.split(/[,;\s]+/).filter(Boolean)
                    : [];
                  const timeFormatted = new Date(log.scheduled_for).toLocaleTimeString([], {
                    hour: '2-digit',
                    minute: '2-digit',
                  });
                  const dateFormatted = new Date(log.scheduled_for).toLocaleDateString([], {
                    month: 'short',
                    day: 'numeric',
                    year: 'numeric'
                  });

                  return (
                    <div
                      key={log.id}
                      className="p-4 rounded-xl border-2 border-rose-200 bg-rose-50/40 space-y-3.5 shadow-sm"
                    >
                      {/* Top: Elder info & Timestamp */}
                      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 pb-2 border-b border-rose-200/60">
                        <div>
                          <div className="flex items-center gap-2">
                            <h4 className="font-bold text-sm text-slate-900">{log.patient_name || 'Elder'}</h4>
                            <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-red-100 text-red-800 border border-red-300 animate-pulse">
                              🚨 ACTIVE DISTRESS
                            </span>
                          </div>
                          <p className="text-xs text-slate-600 mt-0.5">
                            Elder WhatsApp: <strong className="font-mono text-slate-800">{log.patient_phone || 'Unknown'}</strong>
                          </p>
                        </div>

                        <div className="text-xs text-slate-500 sm:text-right font-mono">
                          <div>{timeFormatted}</div>
                          <div className="text-[10px] text-slate-400">{dateFormatted}</div>
                        </div>
                      </div>

                      {/* Medicine context if attached */}
                      {log.medicine_name && (
                        <div className="text-xs text-slate-700 bg-white p-2.5 rounded-lg border border-rose-100 flex items-center justify-between">
                          <span>
                            Medication: <strong className="text-emerald-700 font-semibold">{log.medicine_name}</strong>
                            {log.dosage_instruction && ` (${log.dosage_instruction})`}
                          </span>
                          {log.reminder_time && (
                            <span className="font-mono text-[10px] bg-slate-100 px-1.5 py-0.5 rounded text-slate-600">
                              Dose: {log.reminder_time.slice(0, 5)}
                            </span>
                          )}
                        </div>
                      )}

                      {/* Exact Spoken Voice Transcript */}
                      <div className="space-y-1">
                        <label className="text-[11px] font-semibold text-rose-900 uppercase tracking-wider block">
                          Elder&apos;s Voice Distress Reply:
                        </label>
                        <div className="p-3 bg-white rounded-xl border border-rose-200 shadow-inner">
                          <p className="text-sm font-medium text-slate-900 italic">
                            &ldquo;{log.raw_transcript || 'Distress signal received (no voice transcription available)'}&rdquo;
                          </p>
                          {log.audio_reply_url && (
                            <div className="mt-2.5 pt-2 border-t border-slate-100">
                              <span className="text-[10px] text-slate-400 block mb-1">Original Audio Recording:</span>
                              <audio controls src={log.audio_reply_url} className="w-full h-8" />
                            </div>
                          )}
                        </div>
                      </div>

                      {/* Notified Caretakers */}
                      {caregiverList.length > 0 && (
                        <div className="text-xs text-slate-600">
                          <span className="text-[10px] font-semibold text-slate-500 uppercase tracking-wider block mb-1">
                            WhatsApp Alerts Dispatched To:
                          </span>
                          <div className="flex flex-wrap gap-1">
                            {caregiverList.map((num, i) => (
                              <span
                                key={i}
                                className="text-[10px] font-mono bg-white text-slate-700 px-2 py-0.5 rounded border border-rose-200"
                              >
                                {num}
                              </span>
                            ))}
                          </div>
                        </div>
                      )}

                      {/* Quick Action Buttons for this emergency */}
                      <div className="pt-2 flex flex-wrap items-center justify-between gap-2">
                        {log.patient_phone && (
                          <a
                            href={`https://wa.me/${log.patient_phone.replace(/\D/g, '')}`}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold transition shadow-sm"
                          >
                            <Phone className="w-3.5 h-3.5" />
                            <span>Contact Elder on WhatsApp</span>
                          </a>
                        )}

                        <button
                          type="button"
                          onClick={async () => {
                            await handleResolveSingleEmergency(log.id);
                          }}
                          className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-emerald-50 hover:bg-emerald-600 text-emerald-800 hover:text-white border border-emerald-300 hover:border-emerald-600 text-xs font-bold transition shadow-sm ml-auto"
                        >
                          <CheckCircle2 className="w-4 h-4" />
                          <span>Mark Attended &amp; Resolved</span>
                        </button>
                      </div>
                    </div>
                  );
                })
              )}
            </div>

            {/* Modal Footer */}
            <div className="p-4 bg-slate-50 border-t border-slate-200 flex items-center justify-between gap-3">
              <span className="text-xs text-slate-500">
                {activeEmergencyLogs.length > 0
                  ? 'Verify with elder before marking resolved.'
                  : 'All distress alerts clear.'}
              </span>

              <div className="flex items-center gap-2">
                {activeEmergencyLogs.length > 1 && (
                  <button
                    type="button"
                    onClick={async () => {
                      await handleResolveAllEmergencies();
                      setShowEmergencyModal(false);
                    }}
                    disabled={resolving}
                    className="px-3.5 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold transition shadow-sm disabled:opacity-60"
                  >
                    Resolve All ({activeEmergencyLogs.length})
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => setShowEmergencyModal(false)}
                  className="px-4 py-2 rounded-lg bg-white border border-slate-300 hover:bg-slate-50 text-slate-700 text-xs font-semibold transition shadow-sm"
                >
                  Close
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
