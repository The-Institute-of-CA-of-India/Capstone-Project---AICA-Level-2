'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { HeartPulse, CalendarClock, Activity, LogOut, ShieldCheck } from 'lucide-react';
import { useAuth } from '@/context/AuthContext';

export default function Navbar() {
  const pathname = usePathname();
  const { user, logout } = useAuth();

  return (
    <header className="sticky top-0 z-40 bg-white border-b border-slate-200 shadow-sm">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="flex items-center justify-between h-16">
          <div className="flex items-center space-x-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-emerald-600 to-teal-500 flex items-center justify-center text-white shadow-md shadow-emerald-500/20">
              <HeartPulse className="w-6 h-6" />
            </div>
            <div>
              <Link href="/" className="text-xl font-bold text-slate-900 tracking-tight">
                MediBuddy
              </Link>
              <p className="text-xs text-slate-500 hidden sm:block">
                Multilingual Voice Healthcare Assistant for Elders
              </p>
            </div>
          </div>

          <nav className="flex items-center space-x-1 sm:space-x-2">
            {user ? (
              <>
                <Link
                  href="/"
                  className={`flex items-center gap-2 px-3.5 py-2 rounded-lg text-sm font-medium transition-all ${
                    pathname === '/'
                      ? 'bg-emerald-50 text-emerald-700 shadow-sm border border-emerald-200/60'
                      : 'text-slate-600 hover:text-slate-900 hover:bg-slate-100'
                  }`}
                >
                  <Activity className="w-4 h-4" />
                  <span>Adherence Live</span>
                </Link>

                <Link
                  href="/schedules"
                  className={`flex items-center gap-2 px-3.5 py-2 rounded-lg text-sm font-medium transition-all ${
                    pathname === '/schedules'
                      ? 'bg-emerald-50 text-emerald-700 shadow-sm border border-emerald-200/60'
                      : 'text-slate-600 hover:text-slate-900 hover:bg-slate-100'
                  }`}
                >
                  <CalendarClock className="w-4 h-4" />
                  <span>Schedules &amp; Elders</span>
                </Link>

                <div className="h-5 w-[1px] bg-slate-200 mx-1 hidden sm:block"></div>

                <div className="flex items-center gap-2">
                  <div className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-emerald-50 border border-emerald-200 text-xs text-emerald-800 animate-in fade-in">
                    <ShieldCheck className="w-4 h-4 text-emerald-600" />
                    <span className="font-semibold">{user.name}</span>
                  </div>
                  <button
                    onClick={logout}
                    title="Sign Out"
                    className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-slate-600 hover:text-rose-600 hover:bg-rose-50 border border-slate-200 rounded-lg transition"
                  >
                    <LogOut className="w-3.5 h-3.5" />
                    <span>Sign Out</span>
                  </button>
                </div>
              </>
            ) : null}
          </nav>
        </div>
      </div>
    </header>
  );
}
