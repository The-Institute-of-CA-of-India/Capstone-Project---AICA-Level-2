import React, { useState } from 'react';
import { ShieldCheck, Lock, Eye, EyeOff, Loader2, AlertCircle, Settings } from 'lucide-react';

interface AccessGateProps {
  onUnlock: (password: string) => Promise<void>;
  authConfigured?: boolean;
}

export const AccessGate: React.FC<AccessGateProps> = ({ onUnlock, authConfigured = true }) => {
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!authConfigured) {
      setError(
        'Access gate is not configured on the server. Set APP_PASSWORD in AI Studio Settings > Secrets (or your server environment variables) and restart.'
      );
      return;
    }
    if (!password.trim()) {
      setError('Please enter the access gate password.');
      return;
    }

    try {
      setIsLoading(true);
      setError(null);
      await onUnlock(password.trim());
    } catch (err: any) {
      setError(err?.message || 'Incorrect access password. Please try again.');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-950 flex flex-col justify-center items-center px-4 py-12 relative overflow-hidden select-none">
      {/* Background ambient lighting */}
      <div className="absolute top-1/4 left-1/2 -translate-x-1/2 -translate-y-1/2 w-96 h-96 bg-indigo-600/15 rounded-full blur-3xl pointer-events-none" />
      <div className="absolute bottom-10 right-10 w-80 h-80 bg-blue-600/10 rounded-full blur-3xl pointer-events-none" />

      <div className="max-w-md w-full relative z-10">
        {/* Brand Crest */}
        <div className="text-center mb-8">
          <div className="inline-flex items-center justify-center w-16 h-16 rounded-2xl bg-gradient-to-br from-indigo-500 to-blue-700 text-white shadow-xl shadow-indigo-500/20 mb-4 border border-indigo-400/30">
            <ShieldCheck className="w-8 h-8" />
          </div>
          <h1 className="text-2xl sm:text-3xl font-extrabold text-white tracking-tight">
            Okos TalentIQ
          </h1>
          <p className="text-xs uppercase tracking-widest text-indigo-400 font-semibold mt-1">
            Evidence-Backed Recruitment Engine
          </p>
        </div>

        {/* Security Card */}
        <div className="bg-slate-900/90 backdrop-blur-md rounded-2xl border border-slate-800 p-6 sm:p-8 shadow-2xl">
          <div className="flex items-center space-x-2 text-xs font-semibold text-slate-400 uppercase tracking-wider mb-2">
            <Lock className="w-3.5 h-3.5 text-indigo-400" />
            <span>Access Protection Gate</span>
          </div>
          <h2 className="text-base font-bold text-white mb-2">
            Candidate Data Protection
          </h2>
          <p className="text-xs text-slate-400 leading-relaxed mb-6">
            This portal stores candidate résumés, extracted documents, and screening dossiers. Sign in with the access password configured by your workspace administrator.
          </p>

          {!authConfigured && (
            <div className="mb-4 p-3.5 bg-amber-950/70 border border-amber-700/80 rounded-xl text-amber-100 text-xs space-y-1.5">
              <div className="flex items-center space-x-2 font-bold text-amber-300">
                <Settings className="w-4 h-4 shrink-0" />
                <span>Administrator Setup Required</span>
              </div>
              <p className="leading-relaxed">
                <code className="bg-amber-900/70 px-1 py-0.5 rounded font-mono text-[11px]">APP_PASSWORD</code> is not set on the server. Add a strong <code className="bg-amber-900/70 px-1 py-0.5 rounded font-mono text-[11px]">APP_PASSWORD</code> secret in AI Studio <strong>Settings &gt; Secrets</strong> (or your server environment variables) and restart the server before accessing candidate data.
              </p>
            </div>
          )}

          {error && (
            <div className="mb-4 p-3 bg-red-950/60 border border-red-800/80 rounded-xl text-red-200 text-xs flex items-center space-x-2">
              <AlertCircle className="w-4 h-4 text-red-400 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-xs font-semibold text-slate-300 mb-1.5">
                Workspace Access Password
              </label>
              <div className="relative">
                <input
                  type={showPassword ? 'text' : 'password'}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter access password..."
                  disabled={!authConfigured}
                  className="w-full bg-slate-950 border border-slate-700 rounded-xl px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-transparent transition disabled:opacity-50"
                  autoFocus
                  required
                />
                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  className="absolute right-3 top-3 text-slate-500 hover:text-slate-300 transition"
                >
                  {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={isLoading || !authConfigured}
              className="w-full inline-flex items-center justify-center space-x-2 bg-gradient-to-r from-indigo-600 to-blue-600 hover:from-indigo-500 hover:to-blue-500 text-white font-bold text-xs sm:text-sm py-3 px-4 rounded-xl shadow-lg shadow-indigo-600/20 transition active:scale-98 disabled:opacity-50"
            >
              {isLoading ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  <span>Verifying Credentials...</span>
                </>
              ) : (
                <>
                  <Lock className="w-4 h-4" />
                  <span>Unlock Recruitment Workspace</span>
                </>
              )}
            </button>
          </form>

          <div className="mt-6 pt-4 border-t border-slate-800/80 text-center">
            <span className="text-[11px] text-slate-500">
              Protected by server-side <code className="text-slate-400 font-mono text-[10px]">APP_PASSWORD</code> secret • Sessions expire on deploy
            </span>
          </div>
        </div>
      </div>
    </div>
  );
};
