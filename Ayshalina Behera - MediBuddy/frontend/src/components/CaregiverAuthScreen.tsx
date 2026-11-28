'use client';

import { useState } from 'react';
import {
  HeartPulse,
  Phone,
  KeyRound,
  User,
  Lock,
  ArrowRight,
  RefreshCw,
} from 'lucide-react';
import { api, COUNTRY_CODES } from '@/lib/api';
import { useAuth } from '@/context/AuthContext';

export default function CaregiverAuthScreen() {
  const { login } = useAuth();
  const [mode, setMode] = useState<'signin' | 'signup'>('signin');
  const [signInMethod, setSignInMethod] = useState<'otp' | 'password'>('otp');

  // Form fields
  const [name, setName] = useState('');
  const [countryCode, setCountryCode] = useState('+91');
  const [phone, setPhone] = useState('');
  const [password, setPassword] = useState('');
  const [otp, setOtp] = useState('');

  // UI States
  const [otpSent, setOtpSent] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const resetState = () => {
    setError(null);
    setMessage(null);
    setOtpSent(false);
    setOtp('');
  };

  const handleSwitchMode = (newMode: 'signin' | 'signup') => {
    setMode(newMode);
    resetState();
  };

  const getFullPhone = () => {
    const cleanDigits = phone.replace(/\D/g, '');
    const cleanCode = countryCode.replace(/\D/g, '');
    return `${cleanCode}${cleanDigits}`;
  };

  const handleSendOtp = async (purpose: 'SIGNUP' | 'LOGIN') => {
    const cleanDigits = phone.replace(/\D/g, '');
    if (cleanDigits.length < 7) {
      setError('Please enter a valid phone number');
      return;
    }

    setLoading(true);
    setError(null);
    setMessage(null);

    const fullPhone = getFullPhone();

    try {
      const res = await api.sendOtp(fullPhone, purpose);
      setOtpSent(true);
      setMessage(res.message || 'Verification code sent to your WhatsApp number.');
    } catch (err: any) {
      setError(err.message || 'Failed to dispatch WhatsApp verification code');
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

    const fullPhone = getFullPhone();

    try {
      const res = await api.signupWithOtp({
        name,
        whatsapp_number: fullPhone,
        otp_code: otp,
        password: password || undefined,
      });
      login(res);
    } catch (err: any) {
      setError(err.message || 'Verification failed. Please check the code.');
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

    const fullPhone = getFullPhone();

    try {
      const res = await api.loginWithOtp({
        whatsapp_number: fullPhone,
        otp_code: otp,
      });
      login(res);
    } catch (err: any) {
      setError(err.message || 'Invalid or expired WhatsApp OTP code');
    } finally {
      setLoading(false);
    }
  };

  const handleLoginPassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);

    const fullPhone = getFullPhone();

    try {
      const res = await api.loginWithPassword({
        whatsapp_number: fullPhone,
        password,
      });
      login(res);
    } catch (err: any) {
      setError(err.message || 'Incorrect password or unregistered number');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-[calc(100vh-14rem)] flex items-center justify-center py-10 px-4">
      <div className="w-full max-w-sm space-y-6">
        {/* Header */}
        <div className="text-center space-y-2">
          <div className="inline-flex items-center justify-center w-12 h-12 rounded-xl bg-gradient-to-tr from-emerald-600 to-teal-500 text-white shadow-md shadow-emerald-500/20 mb-1">
            <HeartPulse className="w-6 h-6" />
          </div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            {mode === 'signin' ? 'Sign in to MediBuddy' : 'Create an account'}
          </h1>
          <p className="text-xs text-slate-500">
            {mode === 'signin'
              ? 'Enter your WhatsApp number to manage reminders'
              : 'Register as a caregiver to manage eldercare schedules'}
          </p>
        </div>

        {/* Card */}
        <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-6 sm:p-7 space-y-5">
          {/* Mode Switcher */}
          <div className="flex p-1 bg-slate-100 rounded-lg text-xs font-medium">
            <button
              type="button"
              onClick={() => handleSwitchMode('signin')}
              className={`flex-1 py-1.5 rounded-md transition text-center ${
                mode === 'signin'
                  ? 'bg-white text-slate-900 shadow-sm font-semibold'
                  : 'text-slate-500 hover:text-slate-900'
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => handleSwitchMode('signup')}
              className={`flex-1 py-1.5 rounded-md transition text-center ${
                mode === 'signup'
                  ? 'bg-white text-slate-900 shadow-sm font-semibold'
                  : 'text-slate-500 hover:text-slate-900'
              }`}
            >
              Sign Up
            </button>
          </div>

          {error && (
            <div className="p-3 rounded-lg text-xs bg-rose-50 border border-rose-200 text-rose-700">
              {error}
            </div>
          )}

          {message && (
            <div className="p-3 rounded-lg text-xs bg-emerald-50 border border-emerald-200 text-emerald-800">
              {message}
            </div>
          )}

          {/* SIGN IN VIEW */}
          {mode === 'signin' && (
            <>
              {signInMethod === 'otp' ? (
                <form onSubmit={handleLoginOtp} className="space-y-4">
                  <div>
                    <label className="block text-xs font-medium text-slate-700 mb-1.5">
                      WhatsApp Number
                    </label>
                    <div className="flex gap-2">
                      <select
                        value={countryCode}
                        disabled={otpSent}
                        onChange={(e) => setCountryCode(e.target.value)}
                        className="w-24 text-xs px-2 py-2.5 border border-slate-200 rounded-lg bg-slate-50 font-medium focus:outline-none focus:border-slate-900 disabled:opacity-60"
                      >
                        {COUNTRY_CODES.map((c) => (
                          <option key={c.code} value={c.code}>
                            {c.code} ({c.country})
                          </option>
                        ))}
                      </select>
                      <div className="relative flex-1">
                        <Phone className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
                        <input
                          type="tel"
                          required
                          placeholder="Phone number"
                          value={phone}
                          disabled={otpSent}
                          onChange={(e) => setPhone(e.target.value.replace(/\D/g, ''))}
                          className="w-full text-xs pl-9 pr-3 py-2.5 border border-slate-200 rounded-lg focus:outline-none focus:border-slate-900 transition disabled:bg-slate-50 disabled:text-slate-500"
                        />
                      </div>
                    </div>
                  </div>

                  {otpSent && (
                    <div className="space-y-1">
                      <label className="block text-xs font-medium text-slate-700 mb-1.5">
                        6-Digit OTP Code
                      </label>
                      <div className="relative">
                        <KeyRound className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
                        <input
                          type="text"
                          required
                          maxLength={6}
                          placeholder="••••••"
                          value={otp}
                          onChange={(e) => setOtp(e.target.value)}
                          className="w-full text-sm pl-9 pr-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:border-slate-900 font-mono tracking-widest font-semibold"
                        />
                      </div>
                      <div className="flex justify-end pt-1">
                        <button
                          type="button"
                          onClick={() => {
                            setOtpSent(false);
                            setOtp('');
                          }}
                          className="text-[11px] text-slate-500 hover:text-slate-800"
                        >
                          Change number
                        </button>
                      </div>
                    </div>
                  )}

                  <button
                    type="submit"
                    disabled={loading}
                    className="w-full py-2.5 px-4 bg-slate-900 hover:bg-slate-800 text-white text-xs font-medium rounded-lg transition flex items-center justify-center gap-2 shadow-sm disabled:opacity-60"
                  >
                    {loading ? (
                      <RefreshCw className="w-4 h-4 animate-spin" />
                    ) : otpSent ? (
                      <>
                        <span>Sign In</span>
                        <ArrowRight className="w-3.5 h-3.5" />
                      </>
                    ) : (
                      'Send WhatsApp Code'
                    )}
                  </button>

                  <div className="pt-2 text-center">
                    <button
                      type="button"
                      onClick={() => {
                        resetState();
                        setSignInMethod('password');
                      }}
                      className="text-xs text-slate-500 hover:text-slate-900 transition"
                    >
                      Sign in with password instead
                    </button>
                  </div>
                </form>
              ) : (
                <form onSubmit={handleLoginPassword} className="space-y-4">
                  <div>
                    <label className="block text-xs font-medium text-slate-700 mb-1.5">
                      WhatsApp Number
                    </label>
                    <div className="flex gap-2">
                      <select
                        value={countryCode}
                        onChange={(e) => setCountryCode(e.target.value)}
                        className="w-24 text-xs px-2 py-2.5 border border-slate-200 rounded-lg bg-slate-50 font-medium focus:outline-none focus:border-slate-900"
                      >
                        {COUNTRY_CODES.map((c) => (
                          <option key={c.code} value={c.code}>
                            {c.code} ({c.country})
                          </option>
                        ))}
                      </select>
                      <div className="relative flex-1">
                        <Phone className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
                        <input
                          type="tel"
                          required
                          placeholder="Phone number"
                          value={phone}
                          onChange={(e) => setPhone(e.target.value.replace(/\D/g, ''))}
                          className="w-full text-xs pl-9 pr-3 py-2.5 border border-slate-200 rounded-lg focus:outline-none focus:border-slate-900 transition"
                        />
                      </div>
                    </div>
                  </div>

                  <div>
                    <label className="block text-xs font-medium text-slate-700 mb-1.5">
                      Password
                    </label>
                    <div className="relative">
                      <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
                      <input
                        type="password"
                        required
                        placeholder="Enter password"
                        value={password}
                        onChange={(e) => setPassword(e.target.value)}
                        className="w-full text-xs pl-9 pr-3 py-2.5 border border-slate-200 rounded-lg focus:outline-none focus:border-slate-900 transition"
                      />
                    </div>
                  </div>

                  <button
                    type="submit"
                    disabled={loading}
                    className="w-full py-2.5 px-4 bg-slate-900 hover:bg-slate-800 text-white text-xs font-medium rounded-lg transition flex items-center justify-center gap-2 shadow-sm disabled:opacity-60"
                  >
                    {loading ? (
                      <RefreshCw className="w-4 h-4 animate-spin" />
                    ) : (
                      <>
                        <span>Sign In</span>
                        <ArrowRight className="w-3.5 h-3.5" />
                      </>
                    )}
                  </button>

                  <div className="pt-2 text-center">
                    <button
                      type="button"
                      onClick={() => {
                        resetState();
                        setSignInMethod('otp');
                      }}
                      className="text-xs text-slate-500 hover:text-slate-900 transition"
                    >
                      Sign in with WhatsApp OTP instead
                    </button>
                  </div>
                </form>
              )}
            </>
          )}

          {/* SIGN UP VIEW */}
          {mode === 'signup' && (
            <form onSubmit={handleSignup} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1.5">
                  Full Name
                </label>
                <div className="relative">
                  <User className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
                  <input
                    type="text"
                    required
                    placeholder="Your name"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    className="w-full text-xs pl-9 pr-3 py-2.5 border border-slate-200 rounded-lg focus:outline-none focus:border-slate-900 transition"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1.5">
                  WhatsApp Number
                </label>
                <div className="flex gap-2">
                  <select
                    value={countryCode}
                    disabled={otpSent}
                    onChange={(e) => setCountryCode(e.target.value)}
                    className="w-24 text-xs px-2 py-2.5 border border-slate-200 rounded-lg bg-slate-50 font-medium focus:outline-none focus:border-slate-900 disabled:opacity-60"
                  >
                    {COUNTRY_CODES.map((c) => (
                      <option key={c.code} value={c.code}>
                        {c.code} ({c.country})
                      </option>
                    ))}
                  </select>
                  <div className="relative flex-1">
                    <Phone className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
                    <input
                      type="tel"
                      required
                      placeholder="Phone number"
                      value={phone}
                      disabled={otpSent}
                      onChange={(e) => setPhone(e.target.value.replace(/\D/g, ''))}
                      className="w-full text-xs pl-9 pr-3 py-2.5 border border-slate-200 rounded-lg focus:outline-none focus:border-slate-900 transition disabled:bg-slate-50 disabled:text-slate-500"
                    />
                  </div>
                </div>
              </div>

              {otpSent && (
                <>
                  <div className="space-y-1">
                    <label className="block text-xs font-medium text-slate-700 mb-1.5">
                      6-Digit OTP Code
                    </label>
                    <div className="relative">
                      <KeyRound className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
                      <input
                        type="text"
                        required
                        maxLength={6}
                        placeholder="••••••"
                        value={otp}
                        onChange={(e) => setOtp(e.target.value)}
                        className="w-full text-sm pl-9 pr-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:border-slate-900 font-mono tracking-widest font-semibold"
                      />
                    </div>
                  </div>

                  <div>
                    <label className="block text-xs font-medium text-slate-700 mb-1.5">
                      Create Password (Optional)
                    </label>
                    <div className="relative">
                      <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
                      <input
                        type="password"
                        placeholder="Optional password"
                        value={password}
                        onChange={(e) => setPassword(e.target.value)}
                        className="w-full text-xs pl-9 pr-3 py-2.5 border border-slate-200 rounded-lg focus:outline-none focus:border-slate-900 transition"
                      />
                    </div>
                  </div>
                </>
              )}

              <button
                type="submit"
                disabled={loading}
                className="w-full py-2.5 px-4 bg-slate-900 hover:bg-slate-800 text-white text-xs font-medium rounded-lg transition flex items-center justify-center gap-2 shadow-sm disabled:opacity-60"
              >
                {loading ? (
                  <RefreshCw className="w-4 h-4 animate-spin" />
                ) : otpSent ? (
                  <>
                    <span>Create Account</span>
                    <ArrowRight className="w-3.5 h-3.5" />
                  </>
                ) : (
                  'Send Verification Code'
                )}
              </button>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
