const API_URL = process.env.NEXT_PUBLIC_API_URL || '';

export interface SarvamLanguage {
  code: string;
  name: string;
  native: string;
}

export const SARVAM_LANGUAGES: SarvamLanguage[] = [
  { code: 'hi-IN', name: 'Hindi', native: 'हिन्दी' },
  { code: 'mr-IN', name: 'Marathi', native: 'मराठी' },
  { code: 'gu-IN', name: 'Gujarati', native: 'ગુજરાતી' },
  { code: 'bn-IN', name: 'Bengali', native: 'বাংলা' },
  { code: 'ta-IN', name: 'Tamil', native: 'தமிழ்' },
  { code: 'te-IN', name: 'Telugu', native: 'తెలుగు' },
  { code: 'kn-IN', name: 'Kannada', native: 'ಕನ್ನಡ' },
  { code: 'ml-IN', name: 'Malayalam', native: 'മലയാളം' },
  { code: 'pa-IN', name: 'Punjabi', native: 'ਪੰਜਾਬੀ' },
  { code: 'od-IN', name: 'Odia', native: 'ଓଡ଼ିଆ' },
  { code: 'en-IN', name: 'Indian English', native: 'English' },
];

export interface CountryCode {
  code: string;
  country: string;
  label: string;
}

export const COUNTRY_CODES: CountryCode[] = [
  { code: '+91', country: 'IN', label: 'India (+91)' },
  { code: '+1', country: 'US', label: 'USA / Canada (+1)' },
  { code: '+44', country: 'GB', label: 'UK (+44)' },
  { code: '+971', country: 'AE', label: 'UAE (+971)' },
  { code: '+966', country: 'SA', label: 'Saudi Arabia (+966)' },
  { code: '+65', country: 'SG', label: 'Singapore (+65)' },
  { code: '+61', country: 'AU', label: 'Australia (+61)' },
  { code: '+49', country: 'DE', label: 'Germany (+49)' },
  { code: '+33', country: 'FR', label: 'France (+33)' },
  { code: '+81', country: 'JP', label: 'Japan (+81)' },
  { code: '+60', country: 'MY', label: 'Malaysia (+60)' },
  { code: '+974', country: 'QA', label: 'Qatar (+974)' },
  { code: '+968', country: 'OM', label: 'Oman (+968)' },
  { code: '+965', country: 'KW', label: 'Kuwait (+965)' },
  { code: '+973', country: 'BH', label: 'Bahrain (+973)' },
];

export interface User {
  id: string;
  name: string;
  whatsapp_number: string;
  is_verified: boolean;
  created_at: string;
}

export interface AuthResponse {
  status: string;
  access_token: string;
  token_type: string;
  user: User;
}

export interface Patient {
  id: string;
  name: string;
  whatsapp_number: string;
  preferred_language: string;
  caregiver_whatsapp: string;
  created_at: string;
}

export interface Schedule {
  id: string;
  patient_id: string;
  medicine_name: string;
  dosage_instruction: string;
  reminder_time: string;
  frequency_times_per_day?: number;
  interval_hours?: number;
  is_active: boolean;
  created_at: string;
  patient?: Patient;
}

export interface ReminderLog {
  id: string;
  schedule_id: string;
  scheduled_for: string;
  status: 'PENDING' | 'SENT' | 'TAKEN' | 'SNOOZED' | 'MISSED' | 'EMERGENCY' | 'RESOLVED';
  raw_transcript?: string | null;
  audio_reply_url?: string | null;
  updated_at: string;
  patient_name?: string;
  patient_phone?: string;
  medicine_name?: string;
  dosage_instruction?: string;
  reminder_time?: string;
  caregiver_whatsapp?: string;
}

export interface TTSRequest {
  patientName: string;
  medicine: string;
  instruction: string;
  language: string;
  customPrompt?: string;
  speaker?: string;
  pace?: number;
}

export interface TTSResponse {
  status: string;
  prompt: string;
  audio_url: string;
  audio_base64?: string;
  format: string;
  duration_seconds: number;
  is_mock: boolean;
}

function getAuthHeaders(): Record<string, string> {
  if (typeof window !== 'undefined') {
    const token = localStorage.getItem('medibuddy_token');
    if (token) return { Authorization: `Bearer ${token}` };
  }
  return {};
}

export const api = {
  async getHealth() {
    try {
      const res = await fetch(`${API_URL}/api/health`, { cache: 'no-store' });
      return await res.json();
    } catch {
      return { status: 'offline', database_connected: false, sarvam_ai_configured: false };
    }
  },

  // -------------------------------------------------------------
  // Authentication APIs
  // -------------------------------------------------------------
  async sendOtp(whatsapp_number: string, purpose: 'SIGNUP' | 'LOGIN' = 'SIGNUP') {
    const res = await fetch(`${API_URL}/api/auth/send-otp`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ whatsapp_number, purpose }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Failed to send WhatsApp verification code');
    }
    return await res.json();
  },

  async signupWithOtp(data: {
    name: string;
    whatsapp_number: string;
    otp_code: string;
    password?: string;
  }): Promise<AuthResponse> {
    const res = await fetch(`${API_URL}/api/auth/verify-and-signup`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Failed to sign up with OTP');
    }
    return await res.json();
  },

  async loginWithPassword(data: {
    whatsapp_number: string;
    password: string;
  }): Promise<AuthResponse> {
    const res = await fetch(`${API_URL}/api/auth/login-password`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Login failed. Check your password.');
    }
    return await res.json();
  },

  async loginWithOtp(data: {
    whatsapp_number: string;
    otp_code: string;
  }): Promise<AuthResponse> {
    const res = await fetch(`${API_URL}/api/auth/login-otp`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Invalid or expired OTP code');
    }
    return await res.json();
  },

  async getMe(token: string): Promise<User> {
    const res = await fetch(`${API_URL}/api/auth/me`, {
      headers: { Authorization: `Bearer ${token}` },
      cache: 'no-store'
    });
    if (!res.ok) throw new Error('Session invalid');
    return await res.json();
  },

  // -------------------------------------------------------------
  // Patients & Schedules APIs
  // -------------------------------------------------------------
  async getPatients(): Promise<Patient[]> {
    const authHeaders = getAuthHeaders();
    if (!authHeaders.Authorization) {
      return [];
    }
    try {
      const res = await fetch(`${API_URL}/api/patients`, {
        headers: { ...authHeaders },
        cache: 'no-store'
      });
      if (!res.ok) return [];
      return await res.json();
    } catch {
      return [];
    }
  },

  async createPatient(data: {
    name: string;
    whatsapp_number: string;
    preferred_language: string;
    caregiver_whatsapp: string;
  }): Promise<Patient> {
    const res = await fetch(`${API_URL}/api/patients`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...getAuthHeaders() },
      body: JSON.stringify(data),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Failed to create patient');
    }
    return await res.json();
  },

  async deletePatient(patientId: string) {
    const res = await fetch(`${API_URL}/api/patients/${patientId}`, {
      method: 'DELETE',
      headers: { ...getAuthHeaders() },
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Failed to delete patient');
    }
    return await res.json();
  },

  async getSchedules(): Promise<Schedule[]> {
    const authHeaders = getAuthHeaders();
    if (!authHeaders.Authorization) {
      return [];
    }
    try {
      const res = await fetch(`${API_URL}/api/schedules`, {
        headers: { ...authHeaders },
        cache: 'no-store'
      });
      if (!res.ok) return [];
      return await res.json();
    } catch {
      return [];
    }
  },

  async createSchedule(data: {
    patient_id: string;
    medicine_name: string;
    dosage_instruction: string;
    reminder_time?: string;
    reminder_times?: string[];
    frequency_times_per_day?: number;
    interval_hours?: number;
    is_active?: boolean;
  }): Promise<Schedule> {
    const res = await fetch(`${API_URL}/api/schedules`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...getAuthHeaders() },
      body: JSON.stringify(data),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Failed to create schedule');
    }
    return await res.json();
  },

  async deleteSchedule(scheduleId: string) {
    const res = await fetch(`${API_URL}/api/schedules/${scheduleId}`, {
      method: 'DELETE',
      headers: { ...getAuthHeaders() },
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Failed to delete schedule');
    }
    return await res.json();
  },

  async deleteAllSchedules() {
    const res = await fetch(`${API_URL}/api/schedules-bulk`, {
      method: 'DELETE',
      headers: { ...getAuthHeaders() },
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Failed to delete schedules in bulk');
    }
    return await res.json();
  },

  async getLogs(): Promise<ReminderLog[]> {
    const authHeaders = getAuthHeaders();
    if (!authHeaders.Authorization) {
      return [];
    }
    try {
      const res = await fetch(`${API_URL}/api/reminders/logs`, {
        headers: { ...authHeaders },
        cache: 'no-store'
      });
      if (!res.ok) return [];
      return await res.json();
    } catch {
      return [];
    }
  },

  async resolveEmergency(logId: string) {
    const res = await fetch(`${API_URL}/api/reminders/resolve-emergency/${logId}`, {
      method: 'POST',
      headers: { ...getAuthHeaders() },
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Failed to resolve emergency');
    }
    return await res.json();
  },

  async resolveAllEmergencies() {
    const res = await fetch(`${API_URL}/api/reminders/resolve-emergencies`, {
      method: 'POST',
      headers: { ...getAuthHeaders() },
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Failed to resolve emergencies');
    }
    return await res.json();
  },

  async generateTTS(data: TTSRequest): Promise<TTSResponse> {
    const res = await fetch(`${API_URL}/api/tts/generate-reminder`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Failed to generate TTS audio');
    }
    return await res.json();
  }
};
