'use client';

import { useState, useEffect } from 'react';
import { useRouter } from 'next/navigation';
import {
  UserPlus,
  CalendarPlus,
  Users,
  Clock,
  Phone,
  Pill,
  CheckCircle,
  AlertCircle,
  RefreshCw,
  Trash2,
  Plus,
  Minus,
  ShieldAlert,
  UserCheck
} from 'lucide-react';
import { api, Patient, Schedule, SARVAM_LANGUAGES, COUNTRY_CODES } from '@/lib/api';
import { useAuth } from '@/context/AuthContext';

interface CaretakerContact {
  countryCode: string;
  phone: string;
}

export default function SchedulesPage() {
  const { user, loading: authLoading } = useAuth();
  const router = useRouter();

  const [patients, setPatients] = useState<Patient[]>([]);
  const [schedules, setSchedules] = useState<Schedule[]>([]);
  const [loading, setLoading] = useState(true);

  // Elder / Patient Form State
  const [patientName, setPatientName] = useState('');
  const [patientCountryCode, setPatientCountryCode] = useState('+91');
  const [patientPhone, setPatientPhone] = useState('');
  const [patientLang, setPatientLang] = useState('hi-IN');
  const [caretakers, setCaretakers] = useState<CaretakerContact[]>([
    { countryCode: '+91', phone: '' },
  ]);
  const [patientSubmitting, setPatientSubmitting] = useState(false);
  const [patientMessage, setPatientMessage] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  // Schedule Form State (Multi-dose support)
  const [selectedPatientId, setSelectedPatientId] = useState('');
  const [medicineName, setMedicineName] = useState('');
  const [dosageInstruction, setDosageInstruction] = useState('');
  const [frequency, setFrequency] = useState<number>(1);
  const [intervalHours, setIntervalHours] = useState<number>(8);
  const [doseTimes, setDoseTimes] = useState<string[]>(['09:00']);
  const [scheduleSubmitting, setScheduleSubmitting] = useState(false);
  const [scheduleMessage, setScheduleMessage] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  // Route protection: No routes accessible if user is not logged in
  useEffect(() => {
    if (!authLoading && !user) {
      router.replace('/');
    }
  }, [user, authLoading, router]);

  useEffect(() => {
    if (user) {
      // Initialize primary caretaker from logged-in user with country code separated
      let code = '+91';
      let num = user.whatsapp_number.replace(/\D/g, '');
      if (num.startsWith('91') && num.length === 12) {
        code = '+91';
        num = num.slice(2);
      } else if (num.startsWith('1') && num.length === 11) {
        code = '+1';
        num = num.slice(1);
      } else if (num.startsWith('44') && num.length >= 11) {
        code = '+44';
        num = num.slice(2);
      } else if (num.startsWith('971') && num.length >= 11) {
        code = '+971';
        num = num.slice(3);
      }
      setCaretakers([{ countryCode: code, phone: num }]);
      loadData();
    }
  }, [user]);

  const loadData = async () => {
    try {
      const [pData, sData] = await Promise.all([api.getPatients(), api.getSchedules()]);
      setPatients(pData);
      setSchedules(sData);
      if (pData.length > 0 && !selectedPatientId) {
        setSelectedPatientId(pData[0].id);
      }
    } catch (err) {
      console.error('Error loading data:', err);
    } finally {
      setLoading(false);
    }
  };

  // Update default dose times when frequency changes
  const handleFrequencyChange = (freq: number) => {
    setFrequency(freq);
    if (freq === 1) {
      setDoseTimes(['09:00']);
      setIntervalHours(24);
    } else if (freq === 2) {
      setDoseTimes(['09:00', '21:00']);
      setIntervalHours(12);
    } else if (freq === 3) {
      setDoseTimes(['08:00', '14:00', '20:00']);
      setIntervalHours(6);
    } else if (freq === 4) {
      setDoseTimes(['07:00', '12:00', '17:00', '22:00']);
      setIntervalHours(5);
    }
  };

  const handleDoseTimeChange = (index: number, newTime: string) => {
    const updated = [...doseTimes];
    updated[index] = newTime;
    setDoseTimes(updated);
  };

  const handleAddDoseTime = () => {
    if (doseTimes.length >= 8) return;
    setDoseTimes([...doseTimes, '12:00']);
    setFrequency(doseTimes.length + 1);
  };

  const handleRemoveDoseTime = (index: number) => {
    if (doseTimes.length <= 1) return;
    const updated = doseTimes.filter((_, i) => i !== index);
    setDoseTimes(updated);
    setFrequency(updated.length);
  };

  // Caretaker contact dynamic management
  const handleAddCaretaker = () => {
    if (caretakers.length >= 5) return;
    setCaretakers([...caretakers, { countryCode: '+91', phone: '' }]);
  };

  const handleRemoveCaretaker = (index: number) => {
    if (caretakers.length <= 1) return;
    setCaretakers(caretakers.filter((_, i) => i !== index));
  };

  const handleCaretakerChange = (index: number, field: 'countryCode' | 'phone', value: string) => {
    const updated = [...caretakers];
    updated[index] = { ...updated[index], [field]: value };
    setCaretakers(updated);
  };

  const handleRegisterPatient = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!user) return;

    const cleanElderDigits = patientPhone.replace(/\D/g, '');
    if (cleanElderDigits.length < 7) {
      setPatientMessage({ type: 'error', text: 'Please enter a valid phone number for the elder' });
      return;
    }

    const cleanElderPhone = `${patientCountryCode.replace(/\D/g, '')}${cleanElderDigits}`;

    const formattedCaretakers = caretakers
      .map((c) => {
        const digits = c.phone.replace(/\D/g, '');
        return digits.length >= 7 ? `${c.countryCode.replace(/\D/g, '')}${digits}` : '';
      })
      .filter(Boolean)
      .join(', ');

    if (!formattedCaretakers) {
      setPatientMessage({
        type: 'error',
        text: 'Please enter at least one valid caregiver emergency WhatsApp number',
      });
      return;
    }

    setPatientSubmitting(true);
    setPatientMessage(null);

    try {
      const newPatient = await api.createPatient({
        name: patientName,
        whatsapp_number: cleanElderPhone,
        preferred_language: patientLang,
        caregiver_whatsapp: formattedCaretakers,
      });

      setPatientMessage({
        type: 'success',
        text: `Elder "${newPatient.name}" registered successfully with escalation contacts!`,
      });
      setPatientName('');
      setPatientPhone('');
      loadData();
    } catch (err: any) {
      setPatientMessage({ type: 'error', text: err.message || 'Failed to register elder' });
    } finally {
      setPatientSubmitting(false);
    }
  };

  const handleCreateSchedule = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!user) return;

    if (!selectedPatientId) {
      alert('Please select or register an elder first');
      return;
    }

    setScheduleSubmitting(true);
    setScheduleMessage(null);

    try {
      const formattedTimes = doseTimes.map((t) => (t.length === 5 ? `${t}:00` : t));

      await api.createSchedule({
        patient_id: selectedPatientId,
        medicine_name: medicineName,
        dosage_instruction: dosageInstruction,
        reminder_times: formattedTimes,
        frequency_times_per_day: formattedTimes.length,
        interval_hours: intervalHours,
        is_active: true,
      });

      setScheduleMessage({
        type: 'success',
        text: `Created ${formattedTimes.length} daily reminder dose(s) for "${medicineName}"!`,
      });
      setMedicineName('');
      setDosageInstruction('');
      loadData();
    } catch (err: any) {
      setScheduleMessage({ type: 'error', text: err.message || 'Failed to create schedule' });
    } finally {
      setScheduleSubmitting(false);
    }
  };

  const handleDeleteSchedule = async (scheduleId: string, name: string) => {
    if (!user) return;
    if (!confirm(`Are you sure you want to delete the schedule for "${name}"?`)) return;
    try {
      await api.deleteSchedule(scheduleId);
      loadData();
    } catch (err: any) {
      alert(`Could not delete schedule: ${err.message}`);
    }
  };

  const handleDeletePatient = async (patientId: string, name: string) => {
    if (!user) return;
    if (!confirm(`Are you sure you want to delete elder "${name}"? This will also remove all their associated medication schedules and reminder history.`)) {
      return;
    }
    try {
      await api.deletePatient(patientId);
      loadData();
      alert(`Elder "${name}" has been deleted.`);
    } catch (err: any) {
      alert(`Could not delete elder: ${err.message}`);
    }
  };

  const handleBulkDeleteSchedules = async () => {
    if (!user) return;
    if (schedules.length === 0) return;
    if (!confirm(`Are you sure you want to delete all ${schedules.length} reminder schedule(s) in bulk?`)) return;

    try {
      await api.deleteAllSchedules();
      loadData();
      alert('All reminder schedules have been deleted.');
    } catch (err: any) {
      alert(`Could not clear schedules: ${err.message}`);
    }
  };

  // Block rendering and show redirection if unauthenticated
  if (authLoading || !user) {
    return (
      <div className="py-24 text-center text-slate-400 flex flex-col items-center justify-center gap-3">
        <RefreshCw className="w-5 h-5 animate-spin" />
        <span className="text-xs font-medium">Caregiver authentication required. Redirecting to login...</span>
      </div>
    );
  }

  return (
    <div className="space-y-8 animate-in fade-in">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
            Elders &amp; Medication Schedules
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Configure multi-dose daily reminder schedules, multi-caretaker escalations, and regional dialects
          </p>
        </div>

        <div className="flex items-center gap-2 bg-emerald-50 border border-emerald-200 px-3 py-1.5 rounded-xl text-xs text-emerald-800">
          <UserCheck className="w-4 h-4 text-emerald-600" />
          <span>Caregiver: <strong>{user.name}</strong></span>
        </div>
      </div>

      {/* Two Column Grid: Forms Left, Lists Right */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
        {/* Left Column: Input Forms */}
        <div className="space-y-8">
          {/* Form 1: Register Patient */}
          <div className="bg-white p-6 rounded-xl border border-slate-200/80 shadow-sm">
            <div className="flex items-center gap-2.5 mb-4">
              <div className="w-8 h-8 rounded-lg bg-emerald-50 text-emerald-600 flex items-center justify-center">
                <UserPlus className="w-4 h-4" />
              </div>
              <div>
                <h2 className="text-base font-semibold text-slate-900">1. Register Elder</h2>
                <p className="text-xs text-slate-500">Contact details, native dialect &amp; emergency escalation contacts</p>
              </div>
            </div>

            {patientMessage && (
              <div
                className={`mb-4 p-3 rounded-lg text-xs flex items-center gap-2 ${
                  patientMessage.type === 'success'
                    ? 'bg-emerald-50 text-emerald-800 border border-emerald-200'
                    : 'bg-rose-50 text-rose-800 border border-rose-200'
                }`}
              >
                {patientMessage.type === 'success' ? (
                  <CheckCircle className="w-4 h-4 flex-shrink-0" />
                ) : (
                  <AlertCircle className="w-4 h-4 flex-shrink-0" />
                )}
                <span>{patientMessage.text}</span>
              </div>
            )}

            <form onSubmit={handleRegisterPatient} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">
                  Elder&apos;s Full Name
                </label>
                <input
                  type="text"
                  required
                  placeholder="e.g. Sushila Patil or Ramesh Shah"
                  value={patientName}
                  onChange={(e) => setPatientName(e.target.value)}
                  className="w-full text-xs px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-emerald-500"
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">
                    Elder&apos;s WhatsApp Number
                  </label>
                  <div className="flex gap-2">
                    <select
                      value={patientCountryCode}
                      onChange={(e) => setPatientCountryCode(e.target.value)}
                      className="w-24 text-xs px-2 py-2 border border-slate-300 rounded-lg bg-slate-50 font-medium focus:outline-none focus:ring-2 focus:ring-emerald-500"
                    >
                      {COUNTRY_CODES.map((c) => (
                        <option key={c.code} value={c.code}>
                          {c.code} ({c.country})
                        </option>
                      ))}
                    </select>
                    <input
                      type="tel"
                      required
                      placeholder="Phone number"
                      value={patientPhone}
                      onChange={(e) => setPatientPhone(e.target.value.replace(/\D/g, ''))}
                      className="flex-1 text-xs px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-emerald-500"
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">
                    Preferred Regional Language
                  </label>
                  <select
                    value={patientLang}
                    onChange={(e) => setPatientLang(e.target.value)}
                    className="w-full text-xs px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-emerald-500 bg-white"
                  >
                    {SARVAM_LANGUAGES.map((lang) => (
                      <option key={lang.code} value={lang.code}>
                        {lang.name} ({lang.native})
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              {/* Dynamic Caretaker Emergency Contacts */}
              <div className="space-y-2 pt-2 border-t border-slate-100">
                <div className="flex items-center justify-between">
                  <label className="block text-xs font-medium text-slate-700">
                    Caregiver Emergency Contact(s)
                  </label>
                  <button
                    type="button"
                    onClick={handleAddCaretaker}
                    disabled={caretakers.length >= 5}
                    className="text-[11px] text-emerald-600 hover:text-emerald-800 flex items-center gap-1 font-semibold disabled:opacity-50"
                  >
                    <Plus className="w-3.5 h-3.5" />
                    <span>Add Caretaker Number</span>
                  </button>
                </div>

                <div className="space-y-2">
                  {caretakers.map((c, idx) => (
                    <div key={idx} className="flex items-center gap-2">
                      <select
                        value={c.countryCode}
                        onChange={(e) => handleCaretakerChange(idx, 'countryCode', e.target.value)}
                        className="w-24 text-xs px-2 py-2 border border-slate-300 rounded-lg bg-slate-50 font-medium focus:outline-none focus:ring-2 focus:ring-emerald-500"
                      >
                        {COUNTRY_CODES.map((item) => (
                          <option key={item.code} value={item.code}>
                            {item.code} ({item.country})
                          </option>
                        ))}
                      </select>
                      <input
                        type="tel"
                        required
                        placeholder={`Caretaker ${idx + 1} phone number`}
                        value={c.phone}
                        onChange={(e) =>
                          handleCaretakerChange(idx, 'phone', e.target.value.replace(/\D/g, ''))
                        }
                        className="flex-1 text-xs px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-emerald-500"
                      />
                      {caretakers.length > 1 && (
                        <button
                          type="button"
                          onClick={() => handleRemoveCaretaker(idx)}
                          className="p-1.5 text-slate-400 hover:text-rose-600 hover:bg-rose-50 rounded-lg transition"
                          title="Remove caretaker"
                        >
                          <Minus className="w-3.5 h-3.5" />
                        </button>
                      )}
                    </div>
                  ))}
                </div>

                <p className="text-[10px] text-slate-500 flex items-center gap-1 mt-1">
                  <ShieldAlert className="w-3 h-3 text-emerald-600 flex-shrink-0" />
                  <span>On emergency distress, alerts are dispatched to all registered caretaker contacts simultaneously.</span>
                </p>
              </div>

              <button
                type="submit"
                disabled={patientSubmitting}
                className="w-full py-2.5 px-4 bg-emerald-600 text-white text-xs font-medium rounded-lg hover:bg-emerald-700 transition flex items-center justify-center gap-2 shadow-sm disabled:opacity-60"
              >
                {patientSubmitting ? (
                  <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <UserPlus className="w-3.5 h-3.5" />
                )}
                Register Elder
              </button>
            </form>
          </div>

          {/* Form 2: Create Multi-Dose Medication Schedule */}
          <div className="bg-white p-6 rounded-xl border border-slate-200/80 shadow-sm">
            <div className="flex items-center gap-2.5 mb-4">
              <div className="w-8 h-8 rounded-lg bg-teal-50 text-teal-600 flex items-center justify-center">
                <CalendarPlus className="w-4 h-4" />
              </div>
              <div>
                <h2 className="text-base font-semibold text-slate-900">2. Schedule Medication Reminder</h2>
                <p className="text-xs text-slate-500">Support for 1, 2, 3, 4+ daily doses with custom intervals</p>
              </div>
            </div>

            {scheduleMessage && (
              <div
                className={`mb-4 p-3 rounded-lg text-xs flex items-center gap-2 ${
                  scheduleMessage.type === 'success'
                    ? 'bg-emerald-50 text-emerald-800 border border-emerald-200'
                    : 'bg-rose-50 text-rose-800 border border-rose-200'
                }`}
              >
                {scheduleMessage.type === 'success' ? (
                  <CheckCircle className="w-4 h-4 flex-shrink-0" />
                ) : (
                  <AlertCircle className="w-4 h-4 flex-shrink-0" />
                )}
                <span>{scheduleMessage.text}</span>
              </div>
            )}

            <form onSubmit={handleCreateSchedule} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">
                  Select Elder
                </label>
                <select
                  value={selectedPatientId}
                  onChange={(e) => setSelectedPatientId(e.target.value)}
                  className="w-full text-xs px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500 bg-white"
                >
                  {patients.length === 0 ? (
                    <option value="">No elders registered yet</option>
                  ) : (
                    patients.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name} ({p.whatsapp_number}) — {p.preferred_language}
                      </option>
                    ))
                  )}
                </select>
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">
                  Medicine Name &amp; Strength
                </label>
                <input
                  type="text"
                  required
                  placeholder="e.g. BP tablet (Amlodipine 5mg) or Metformin 500mg"
                  value={medicineName}
                  onChange={(e) => setMedicineName(e.target.value)}
                  className="w-full text-xs px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">
                  Dosage Voice Instruction
                </label>
                <input
                  type="text"
                  required
                  placeholder="e.g. after breakfast with water"
                  value={dosageInstruction}
                  onChange={(e) => setDosageInstruction(e.target.value)}
                  className="w-full text-xs px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500"
                />
              </div>

              {/* Multi-dose Frequency Selector */}
              <div className="bg-slate-50 p-4 rounded-xl border border-slate-200 space-y-3">
                <div className="flex items-center justify-between">
                  <label className="block text-xs font-semibold text-slate-900">
                    Daily Frequency &amp; Timing
                  </label>
                  <span className="text-[10px] text-teal-700 font-medium bg-teal-50 border border-teal-200 px-2 py-0.5 rounded-full">
                    {doseTimes.length} dose(s) per day
                  </span>
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                  {[
                    { count: 1, label: '1x Daily', desc: 'Once a day' },
                    { count: 2, label: '2x Daily', desc: 'Every 12h' },
                    { count: 3, label: '3x Daily', desc: 'Every 6-8h' },
                    { count: 4, label: '4x Daily', desc: 'Every 5-6h' },
                  ].map((f) => (
                    <button
                      key={f.count}
                      type="button"
                      onClick={() => handleFrequencyChange(f.count)}
                      className={`p-2.5 rounded-lg border text-left transition ${
                        frequency === f.count && doseTimes.length === f.count
                          ? 'border-teal-600 bg-teal-50 text-teal-900 font-semibold shadow-sm'
                          : 'border-slate-200 bg-white text-slate-700 hover:border-slate-300'
                      }`}
                    >
                      <div className="text-xs font-bold">{f.label}</div>
                      <div className="text-[10px] text-slate-400 mt-0.5">{f.desc}</div>
                    </button>
                  ))}
                </div>

                {/* Dose Times List */}
                <div className="space-y-2 pt-2 border-t border-slate-200">
                  <div className="flex items-center justify-between text-xs font-medium text-slate-700">
                    <span>Configured Reminder Times:</span>
                    <button
                      type="button"
                      onClick={handleAddDoseTime}
                      disabled={doseTimes.length >= 8}
                      className="text-[11px] text-teal-600 hover:text-teal-800 flex items-center gap-1 font-semibold disabled:opacity-50"
                    >
                      <Plus className="w-3.5 h-3.5" />
                      Add Extra Dose
                    </button>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                    {doseTimes.map((time, idx) => (
                      <div
                        key={idx}
                        className="flex items-center gap-2 bg-white px-3 py-1.5 rounded-lg border border-slate-200 shadow-sm"
                      >
                        <Clock className="w-3.5 h-3.5 text-slate-400" />
                        <span className="text-xs text-slate-600 font-medium">Dose {idx + 1}:</span>
                        <input
                          type="time"
                          required
                          value={time}
                          onChange={(e) => handleDoseTimeChange(idx, e.target.value)}
                          className="text-xs font-mono font-semibold text-slate-800 bg-transparent focus:outline-none"
                        />
                        {doseTimes.length > 1 && (
                          <button
                            type="button"
                            onClick={() => handleRemoveDoseTime(idx)}
                            className="ml-auto text-slate-400 hover:text-rose-500 transition p-1"
                            title="Remove dose"
                          >
                            <Minus className="w-3.5 h-3.5" />
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              </div>

              <button
                type="submit"
                disabled={scheduleSubmitting || patients.length === 0}
                className="w-full py-2.5 px-4 bg-teal-600 text-white text-xs font-medium rounded-lg hover:bg-teal-700 transition flex items-center justify-center gap-2 shadow-sm disabled:opacity-60"
              >
                {scheduleSubmitting ? (
                  <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <CalendarPlus className="w-3.5 h-3.5" />
                )}
                Schedule {doseTimes.length} Reminder(s)
              </button>
            </form>
          </div>
        </div>

        {/* Right Column: Registered Elders & Active Schedules */}
        <div className="space-y-8">
          {/* Active Schedules List */}
          <div className="bg-white p-6 rounded-xl border border-slate-200/80 shadow-sm">
            <div className="flex items-center justify-between mb-4">
              <div className="flex items-center gap-2">
                <Clock className="w-4 h-4 text-slate-600" />
                <h3 className="font-semibold text-slate-900 text-sm">Active Schedules ({schedules.length})</h3>
              </div>
              <div className="flex items-center gap-3">
                <span className="text-[10px] text-slate-500 hidden sm:inline">Automated Daily Reminders</span>
                {schedules.length > 0 && (
                  <button
                    type="button"
                    onClick={handleBulkDeleteSchedules}
                    className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium text-rose-600 hover:text-white hover:bg-rose-600 border border-rose-200 hover:border-rose-600 rounded-lg transition"
                    title="Delete all medication schedules in bulk"
                  >
                    <Trash2 className="w-3 h-3" />
                    <span>Clear All Schedules</span>
                  </button>
                )}
              </div>
            </div>

            {loading ? (
              <p className="text-xs text-slate-400">Loading schedules...</p>
            ) : schedules.length === 0 ? (
              <p className="text-xs text-slate-400 italic">No medication schedules created yet.</p>
            ) : (
              <div className="space-y-3">
                {schedules.map((s) => {
                  const patient = patients.find((p) => p.id === s.patient_id);
                  return (
                    <div
                      key={s.id}
                      className="p-3.5 rounded-lg border border-slate-200 bg-slate-50/50 flex items-start justify-between gap-3 hover:bg-slate-50 transition"
                    >
                      <div className="space-y-1">
                        <div className="flex items-center gap-2">
                          <span className="font-semibold text-xs text-slate-900">{s.medicine_name}</span>
                          <span className="text-[10px] px-2 py-0.5 rounded-full font-mono font-medium bg-teal-100 text-teal-800 border border-teal-200">
                            {s.reminder_time.slice(0, 5)}
                          </span>
                          {s.frequency_times_per_day && s.frequency_times_per_day > 1 && (
                            <span className="text-[10px] px-1.5 py-0.2 rounded bg-slate-200 text-slate-700 font-medium">
                              {s.frequency_times_per_day}x daily
                            </span>
                          )}
                        </div>
                        <p className="text-xs text-slate-600">
                          Elder: <span className="font-medium text-slate-800">{patient ? patient.name : 'Unknown'}</span>
                        </p>
                        <p className="text-xs text-slate-500 italic">
                          Instruction: &ldquo;{s.dosage_instruction}&rdquo;
                        </p>
                      </div>

                      <div className="flex items-center gap-2">
                        <span className="inline-flex items-center px-2 py-0.5 rounded text-[10px] font-semibold bg-emerald-100 text-emerald-800">
                          Active
                        </span>
                        <button
                          onClick={() => handleDeleteSchedule(s.id, s.medicine_name)}
                          className="p-1 text-slate-400 hover:text-rose-600 hover:bg-rose-50 rounded transition"
                          title="Delete schedule"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {/* Registered Elders List */}
          <div className="bg-white p-6 rounded-xl border border-slate-200/80 shadow-sm">
            <div className="flex items-center gap-2 mb-4">
              <Users className="w-4 h-4 text-slate-600" />
              <h3 className="font-semibold text-slate-900 text-sm">Registered Elders ({patients.length})</h3>
            </div>

            {loading ? (
              <p className="text-xs text-slate-400">Loading elders...</p>
            ) : patients.length === 0 ? (
              <p className="text-xs text-slate-400 italic">No elders registered yet.</p>
            ) : (
              <div className="space-y-3">
                {patients.map((p) => {
                  const caregiverList = p.caregiver_whatsapp
                    ? p.caregiver_whatsapp.split(/[,;\s]+/).filter(Boolean)
                    : [];

                  return (
                    <div
                      key={p.id}
                      className="p-4 rounded-xl border border-slate-200 flex flex-col sm:flex-row sm:items-center justify-between gap-4 bg-white hover:border-slate-300 transition shadow-sm"
                    >
                      <div className="space-y-1">
                        <div className="flex items-center gap-2">
                          <h4 className="text-sm font-semibold text-slate-900">{p.name}</h4>
                          <span className="text-[10px] font-medium px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 border border-slate-200">
                            🌐 {p.preferred_language}
                          </span>
                        </div>
                        <p className="text-xs text-slate-500 flex items-center gap-2">
                          <span>WhatsApp: <strong className="text-slate-700 font-mono">{p.whatsapp_number}</strong></span>
                        </p>
                        {caregiverList.length > 0 && (
                          <div className="flex flex-wrap items-center gap-1 pt-1">
                            <span className="text-[10px] text-slate-400">Caregivers:</span>
                            {caregiverList.map((num, i) => (
                              <span
                                key={i}
                                className="text-[10px] font-mono bg-slate-100 text-slate-700 px-1.5 py-0.5 rounded border border-slate-200"
                              >
                                {num}
                              </span>
                            ))}
                          </div>
                        )}
                      </div>

                      <div className="flex items-center gap-2 self-start sm:self-auto">
                        <button
                          type="button"
                          onClick={() => {
                            setSelectedPatientId(p.id);
                            // Smooth scroll to Schedule form
                            window.scrollTo({ top: 400, behavior: 'smooth' });
                          }}
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium text-teal-700 hover:text-teal-900 bg-teal-50 hover:bg-teal-100 border border-teal-200 rounded-lg transition"
                        >
                          <Plus className="w-3.5 h-3.5" />
                          <span>Add Medicine</span>
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDeletePatient(p.id, p.name)}
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium text-rose-600 hover:text-white hover:bg-rose-600 border border-rose-200 hover:border-rose-600 rounded-lg transition"
                          title={`Delete elder ${p.name}`}
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                          <span>Delete Elder</span>
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
