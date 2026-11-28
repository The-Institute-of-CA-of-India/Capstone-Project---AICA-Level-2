'use client';

import { useState } from 'react';
import {
  X,
  Phone,
  KeyRound,
  ShieldCheck,
  User,
  ArrowRight,
  RefreshCw,
  Lock,
  MessageSquare
} from 'lucide-react';
import { api, User as UserType } from '@/lib/api';
import { useAuth } from '@/context/AuthContext';

interface AuthModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSuccess?: (user: UserType) => void;
}

type TabType = 'signup' | 'login-otp' | 'login-password';

export default function AuthModal({ isOpen, onClose, onSuccess }: AuthModalProps) {
  const { login } = useAuth();
  const [tab, setTab] = useState<TabType>('signup');

  // Form fields
  const [name, setName] = useState('');
  const [phone, setPhone] = useState('');
  const [password, setPassword] = useState('');
  const [otp, setOtp] = useState('');

  // States
  const [otpSent, setOtpSent] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  if (!isOpen) return null;

  const resetState = () => {
    setError(null);
    setMessage(null);
    setOtpSent(false);
    setOtp('');
  };

  const switchTab = (newTab: TabType) => {
    setTab(newTab);
    resetState();
  };

  const handleSendOtp = async (purpose: 'SIGNUP' | 'LOGIN') => {
    const clean = phone.replace(/\D/g, '');
    if (!clean || clean.length < 10) {
      setError('Please enter a valid 10-digit WhatsApp number');
      return;
    }

    setLoading(true);
    setError(null);
    setMessage(null);

    try {
      const res = await api.sendOtp(phone, purpose);
      setOtpSent(true);
      setMessage(res.message || 'Verification code sent to your WhatsApp number.');
    } catch (err: any) {
      setError(err.message || 'Failed to send WhatsApp verification code');
    } finally {
      setLoading(false);
    }
  };

  const handleSignup = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!otpSent) {
      await handleSendOtp('SIGNUP');
      return;
    }

    setLoading(true);
    setError(null);

    try {
      const res = await api.signupWithOtp({
        name,
        whatsapp_number: phone,
        otp_code: otp,
        password: password || undefined,
      });

      login(res);
      if (onSuccess) onSuccess(res.user);
      onClose();
    } catch (err: any) {
      setError(err.message || 'Verification failed. Please check the code.');
    } finally {
      setLoading(false);
    }
  };

  const handleLoginPassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);

    try {
      const res = await api.loginWithPassword({
        whatsapp_number: phone,
        password,
      });

      login(res);
      if (onSuccess) onSuccess(res.user);
      onClose();
    } catch (err: any) {
      setError(err.message || 'Login failed. Check your password or try WhatsApp OTP.');
    } finally {
      setLoading(false);
    }
  };

  const handleLoginOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!otpSent) {
      await handleSendOtp('LOGIN');
      return;
    }

    setLoading(true);
    setError(null);

    try {
      const res = await api.loginWithOtp({
        whatsapp_number: phone,
        otp_code: otp,
      });

      login(res);
      if (onSuccess) onSuccess(res.user);
      onClose();
    } catch (err: any) {
      setError(err.message || 'Invalid or expired OTP code');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-sm animate-in fade-in">
      <div className="bg-white rounded-2xl max-w-md w-full shadow-2xl border border-slate-200 overflow-hidden">
        {/* Header */}
        <div className="p-6 bg-gradient-to-r from-emerald-600 to-teal-600 text-white flex items-center justify-between">
          <div>
            <div className="flex items-center gap-2">
              <ShieldCheck className="w-5 h-5 text-emerald-200" />
              <h2 className="text-lg font-bold">Caregiver Portal Access</h2>
            </div>
            <p className="text-xs text-emerald-100 mt-1">
              WhatsApp verified login &amp; account management
            </p>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg text-emerald-200 hover:text-white hover:bg-white/10 transition"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Tab Switcher */}
        <div className="flex border-b border-slate-200 bg-slate-50 text-xs font-medium">
          <button
            onClick={() => switchTab('signup')}
            className={`flex-1 py-3 text-center transition-all ${
              tab === 'signup'
                ? 'bg-white text-emerald-700 font-semibold border-b-2 border-emerald-600'
                : 'text-slate-500 hover:text-slate-900'
            }`}
          >
            Sign Up (WhatsApp)
          </button>
          <button
            onClick={() => switchTab('login-otp')}
            className={`flex-1 py-3 text-center transition-all ${
              tab === 'login-otp'
                ? 'bg-white text-emerald-700 font-semibold border-b-2 border-emerald-600'
                : 'text-slate-500 hover:text-slate-900'
            }`}
          >
            WhatsApp OTP Login
          </button>
          <button
            onClick={() => switchTab('login-password')}
            className={`flex-1 py-3 text-center transition-all ${
              tab === 'login-password'
                ? 'bg-white text-emerald-700 font-semibold border-b-2 border-emerald-600'
                : 'text-slate-500 hover:text-slate-900'
            }`}
          >
            Password Login
          </button>
        </div>

        {/* Form Body */}
        <div className="p-6">
          {error && (
            <div className="mb-4 p-3 rounded-lg text-xs bg-rose-50 border border-rose-200 text-rose-700">
              {error}
            </div>
          )}

          {message && (
            <div className="mb-4 p-3 rounded-lg text-xs bg-emerald-50 border border-emerald-200 text-emerald-800">
              {message}
            </div>
          )}

          {/* TAB 1: SIGN UP */}
          {tab === 'signup' && (
            <form onSubmit={handleSignup} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">
                  Caregiver Full Name
                </label>
                <div className="relative">
                  <User className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                  <input
                    type="text"
                    required
                    placeholder="e.g. Dr. Rohit Sharma"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    className="w-full text-xs pl-9 pr-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-emerald-500"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">
                  WhatsApp Phone Number
                </label>
                <div className="relative">
                  <Phone className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                  <input
                    type="text"
                    required
                    placeholder="9198XXXXXXXX"
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    className="w-full text-xs pl-9 pr-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-emerald-500"
                  />
                </div>
                <p className="text-[10px] text-slate-400 mt-1">Country code + 10 digits (e.g. 919460918400)</p>
              </div>

              {otpSent && (
                <>
                  <div>
                    <label className="block text-xs font-medium text-slate-700 mb-1">
                      Enter 6-Digit WhatsApp OTP
                    </label>
                    <div className="relative">
                      <KeyRound className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                      <input
                        type="text"
                        required
                        maxLength={6}
                        placeholder="123456"
                        value={otp}
                        onChange={(e) => setOtp(e.target.value)}
                        className="w-full text-xs pl-9 pr-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-emerald-500 font-mono tracking-widest text-base font-semibold"
                      />
                    </div>
                  </div>

                  <div>
                    <label className="block text-xs font-medium text-slate-700 mb-1">
                      Set Login Password (Optional)
                    </label>
                    <div className="relative">
                      <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                      <input
                        type="password"
                        placeholder="Choose a password for password login"
                        value={password}
                        onChange={(e) => setPassword(e.target.value)}
                        className="w-full text-xs pl-9 pr-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-emerald-500"
                      />
                    </div>
                    <p className="text-[10px] text-slate-400 mt-1">
                      You can log in in the future with either this password or a new WhatsApp OTP.
                    </p>
                  </div>
                </>
              )}

              <button
                type="submit"
                disabled={loading}
                className="w-full py-2.5 px-4 bg-emerald-600 text-white text-xs font-semibold rounded-lg hover:bg-emerald-700 transition flex items-center justify-center gap-2 shadow-sm disabled:opacity-60"
              >
                {loading ? (
                  <RefreshCw className="w-4 h-4 animate-spin" />
                ) : otpSent ? (
                  <>
                    <ShieldCheck className="w-4 h-4" />
                    Verify OTP &amp; Complete Sign Up
                  </>
                ) : (
                  <>
                    <MessageSquare className="w-4 h-4" />
                    Send WhatsApp OTP Code
                  </>
                )}
              </button>
            </form>
          )}

          {/* TAB 2: WHATSAPP OTP LOGIN */}
          {tab === 'login-otp' && (
            <form onSubmit={handleLoginOtp} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">
                  Registered WhatsApp Number
                </label>
                <div className="relative">
                  <Phone className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                  <input
                    type="text"
                    required
                    placeholder="9198XXXXXXXX"
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    className="w-full text-xs pl-9 pr-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-emerald-500"
                  />
                </div>
              </div>

              {otpSent && (
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">
                    Enter WhatsApp OTP Code
                  </label>
                  <div className="relative">
                    <KeyRound className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                    <input
                      type="text"
                      required
                      maxLength={6}
                      placeholder="123456"
                      value={otp}
                      onChange={(e) => setOtp(e.target.value)}
                      className="w-full text-xs pl-9 pr-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-emerald-500 font-mono tracking-widest text-base font-semibold"
                    />
                  </div>
                </div>
              )}

              <button
                type="submit"
                disabled={loading}
                className="w-full py-2.5 px-4 bg-teal-600 text-white text-xs font-semibold rounded-lg hover:bg-teal-700 transition flex items-center justify-center gap-2 shadow-sm disabled:opacity-60"
              >
                {loading ? (
                  <RefreshCw className="w-4 h-4 animate-spin" />
                ) : otpSent ? (
                  <>
                    <ArrowRight className="w-4 h-4" />
                    Verify &amp; Log In
                  </>
                ) : (
                  <>
                    <MessageSquare className="w-4 h-4" />
                    Send Login WhatsApp OTP
                  </>
                )}
              </button>
            </form>
          )}

          {/* TAB 3: PASSWORD LOGIN */}
          {tab === 'login-password' && (
            <form onSubmit={handleLoginPassword} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">
                  Registered WhatsApp Number
                </label>
                <div className="relative">
                  <Phone className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                  <input
                    type="text"
                    required
                    placeholder="9198XXXXXXXX"
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    className="w-full text-xs pl-9 pr-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-emerald-500"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">
                  Password
                </label>
                <div className="relative">
                  <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                  <input
                    type="password"
                    required
                    placeholder="Enter your account password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="w-full text-xs pl-9 pr-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-emerald-500"
                  />
                </div>
              </div>

              <button
                type="submit"
                disabled={loading}
                className="w-full py-2.5 px-4 bg-emerald-600 text-white text-xs font-semibold rounded-lg hover:bg-emerald-700 transition flex items-center justify-center gap-2 shadow-sm disabled:opacity-60"
              >
                {loading ? (
                  <RefreshCw className="w-4 h-4 animate-spin" />
                ) : (
                  <>
                    <ArrowRight className="w-4 h-4" />
                    Log In with Password
                  </>
                )}
              </button>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
