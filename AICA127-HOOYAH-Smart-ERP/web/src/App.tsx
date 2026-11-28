import React, { useEffect, useState, useRef } from 'react';
import { Header } from './components/Header';
import { SettingsModal } from './components/SettingsModal';
import { getSupabase, getSupabaseConfig } from './services/supabaseClient';
import type { UserProfile } from './types';
import { LayoutDashboard, ScanLine, FileCheck2, Boxes, Shirt, BarChart3, Calculator, Users, Scale, CheckCheck, LogOut, ShieldCheck, Lock, Mail, ArrowRight, Database, AlertCircle } from 'lucide-react';


const BRAND = {"logo": "data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20width%3D%22160%22%20height%3D%22160%22%20viewBox%3D%220%200%20160%20160%22%3E%3Crect%20width%3D%22160%22%20height%3D%22160%22%20rx%3D%2224%22%20fill%3D%22%2310192f%22%2F%3E%3Cpath%20d%3D%22M30%2038H58V68H102V38H130V122H102V92H58V122H30Z%22%20fill%3D%22%235eead4%22%2F%3E%3C%2Fsvg%3E", "socks": "data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20width%3D%22300%22%20height%3D%22160%22%3E%3Crect%20width%3D%22300%22%20height%3D%22160%22%20rx%3D%2212%22%20fill%3D%22%23e2e8f0%22%2F%3E%3Cpath%20d%3D%22M95%2026H140V88L108%20120H65V98L95%2072ZM170%2026H215V88L183%20120H140V98L170%2072Z%22%20fill%3D%22%230f766e%22%20stroke%3D%22%23fff%22%20stroke-width%3D%224%22%2F%3E%3C%2Fsvg%3E", "custom": "data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20width%3D%22300%22%20height%3D%22160%22%3E%3Crect%20width%3D%22300%22%20height%3D%22160%22%20rx%3D%2212%22%20fill%3D%22%23e2e8f0%22%2F%3E%3Cpath%20d%3D%22M95%2026H140V88L108%20120H65V98L95%2072ZM170%2026H215V88L183%20120H140V98L170%2072Z%22%20fill%3D%22%230f766e%22%20stroke%3D%22%23fff%22%20stroke-width%3D%224%22%2F%3E%3C%2Fsvg%3E", "yarn": "data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20width%3D%22300%22%20height%3D%22160%22%3E%3Crect%20width%3D%22300%22%20height%3D%22160%22%20rx%3D%2212%22%20fill%3D%22%23e2e8f0%22%2F%3E%3Cpath%20d%3D%22M95%2026H140V88L108%20120H65V98L95%2072ZM170%2026H215V88L183%20120H140V98L170%2072Z%22%20fill%3D%22%230f766e%22%20stroke%3D%22%23fff%22%20stroke-width%3D%224%22%2F%3E%3C%2Fsvg%3E", "production": "data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20width%3D%22300%22%20height%3D%22160%22%3E%3Crect%20width%3D%22300%22%20height%3D%22160%22%20rx%3D%2212%22%20fill%3D%22%23e2e8f0%22%2F%3E%3Cpath%20d%3D%22M95%2026H140V88L108%20120H65V98L95%2072ZM170%2026H215V88L183%20120H140V98L170%2072Z%22%20fill%3D%22%230f766e%22%20stroke%3D%22%23fff%22%20stroke-width%3D%224%22%2F%3E%3C%2Fsvg%3E"} as const;
function BrandLogo({className='w-12 h-12'}:{className?:string}) {return <img src={BRAND.logo} alt="HOOYAH" className={className+' object-contain rounded-lg bg-white shrink-0'}/>;}
function BrandLoading({message,photo=BRAND.socks}:{message:string;photo?:string}){return <div role="status" aria-live="polite" className="flex flex-wrap items-center gap-4 rounded-xl border border-slate-200 bg-white p-4"><div className="relative shrink-0"><BrandLogo className="w-14 h-14"/><span aria-hidden="true" className="absolute -inset-1 border-2 border-blue-600 border-t-red-500 rounded-xl motion-safe:animate-spin"/></div><div className="flex-1 min-w-[130px]"><p className="font-bold text-slate-900">HOOYAH ERP</p><p className="text-sm text-slate-600">{message}</p></div><img src={photo} alt="HOOYAH catalogue" className="w-20 h-16 object-cover rounded-lg"/></div>}
function BrandPhoto({src,alt}:{src:string;alt:string}){return <img src={src} alt={alt} className="w-full max-w-sm h-28 object-contain object-left rounded-lg bg-white" loading="lazy"/>;}

interface SidebarProps {
  activeTab: string;
  setActiveTab: (tab: string) => void;
  user: UserProfile;
  onLogout: () => void;
  isCollapsed: boolean;
  setIsCollapsed: (collapsed: boolean) => void;
}

const NAV_ITEMS = [
  { id: 'dashboard', label: 'Executive MIS', icon: LayoutDashboard },
  { id: 'scan_invoice', label: 'AI Invoice Scan', icon: ScanLine },
  { id: 'invoices', label: 'Invoice Approvals', icon: FileCheck2 },
  { id: 'raw_materials', label: 'Raw Materials & Cost', icon: Boxes },
  { id: 'finished_goods', label: 'Finished Goods', icon: Shirt },
  { id: 'reports', label: 'Purchase & Sales', icon: BarChart3 },
  { id: 'costing', label: 'Batch Costing & BOM', icon: Calculator },
  { id: 'payroll', label: 'Attendance & Payroll', icon: Users },
  { id: 'financials', label: 'Trial Balance & P&L', icon: Scale },
  { id: 'opening_balances', label: 'Opening Balances', icon: CheckCheck },
];

const Sidebar: React.FC<SidebarProps> = ({
  activeTab,
  setActiveTab,
  user,
  onLogout,
  isCollapsed,
  setIsCollapsed,
}) => {
  return (
    <aside 
      className={`bg-slate-900 text-slate-100 transition-all duration-300 flex flex-col border-r border-slate-800 relative z-20 ${
        isCollapsed ? 'w-20' : 'w-72'
      }`}
    >
      {/* Brand Header */}
      <div className="p-4 border-b border-slate-800 flex items-center justify-between">
        {!isCollapsed && (
          <div className="flex items-center space-x-3 overflow-hidden">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-teal-500 to-cyan-600 flex items-center justify-center shadow-lg shadow-teal-500/20 text-white font-bold shrink-0">
              <BrandLogo className="w-10 h-10" />
            </div>
            <div>
              <h1 className="font-bold text-sm tracking-wide text-white truncate">HOOYAH ERP</h1>
              <p className="text-xs text-teal-400 font-medium">Wayanad Socks Plant</p>
            </div>
          </div>
        )}
        {isCollapsed && (
          <div className="mx-auto w-10 h-10 rounded-xl bg-gradient-to-br from-teal-500 to-cyan-600 flex items-center justify-center shadow-lg shadow-teal-500/20 text-white font-bold">
            <BrandLogo className="w-10 h-10" />
          </div>
        )}
      </div>

      {/* Beta / Demo Badge */}
      {!isCollapsed && (
        <div className="mx-3 mt-3 px-3 py-2 bg-amber-500/10 border border-amber-500/30 rounded-lg flex items-center space-x-2 text-amber-300 text-xs font-medium">
          <ShieldCheck className="w-4 h-4 shrink-0 text-amber-400" />
          <span className="truncate">Beta / Demo Environment</span>
        </div>
      )}

      {/* Navigation Links */}
      <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-1.5 scrollbar-thin scrollbar-thumb-slate-700">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const isActive = activeTab === item.id;
          return (
            <button
              key={item.id}
              onClick={() => setActiveTab(item.id)}
              title={isCollapsed ? item.label : undefined}
              className={`w-full flex items-center space-x-3 px-3 py-2.5 rounded-xl text-sm font-medium transition-all group relative ${
                isActive
                  ? 'bg-gradient-to-r from-teal-600 to-cyan-600 text-white shadow-md shadow-teal-600/30'
                  : 'text-slate-300 hover:bg-slate-800 hover:text-white'
              }`}
            >
              <Icon className={`w-5 h-5 shrink-0 transition-transform group-hover:scale-110 ${isActive ? 'text-white' : 'text-teal-400'}`} />
              {!isCollapsed && <span className="truncate">{item.label}</span>}
              {isCollapsed && (
                <div className="absolute left-full ml-2 px-2.5 py-1 bg-slate-800 text-white text-xs rounded-md shadow-xl opacity-0 pointer-events-none group-hover:opacity-100 transition-opacity whitespace-nowrap z-50">
                  {item.label}
                </div>
              )}
            </button>
          );
        })}
      </nav>

      {/* User Info & Footer */}
      <div className="p-3 border-t border-slate-800 bg-slate-950/40">
        {!isCollapsed ? (
          <div className="flex items-center justify-between">
            <div className="flex items-center space-x-3 overflow-hidden">
              <div className="w-9 h-9 rounded-full bg-slate-800 border border-slate-700 flex items-center justify-center text-teal-400 font-bold text-sm shrink-0">
                {user.name.charAt(0)}
              </div>
              <div className="overflow-hidden">
                <p className="text-xs font-semibold text-slate-200 truncate">{user.name}</p>
                <p className="text-[11px] text-slate-400 capitalize">{user.role} • Wayanad</p>
              </div>
            </div>
            <button
              onClick={onLogout}
              title="Logout"
              className="p-2 text-slate-400 hover:text-rose-400 hover:bg-slate-800 rounded-lg transition-colors"
            >
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        ) : (
          <div className="flex justify-center">
            <button
              onClick={onLogout}
              title="Logout"
              className="p-2 text-slate-400 hover:text-rose-400 hover:bg-slate-800 rounded-lg transition-colors"
            >
              <LogOut className="w-5 h-5" />
            </button>
          </div>
        )}
      </div>
    </aside>
  );
};

interface LoginModalProps {
  onLogin: (user: UserProfile) => void;
  onOpenSettings: () => void;
}

const LoginModal: React.FC<LoginModalProps> = ({
  onLogin,
  onOpenSettings,
}) => {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const config = getSupabaseConfig();

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMessage(null);

    if (!config.isConfigured) {
      setErrorMessage('Supabase Anon Key is not configured. Please click "Configure Supabase DB" to enter your publishable API key.');
      return;
    }

    const supabase = getSupabase();
    if (!supabase) {
      setErrorMessage('Failed to initialize Supabase connection.');
      return;
    }

    setLoading(true);
    try {
      // 1. Authenticate with Supabase Auth
      const { data: authData, error: authError } = await supabase.auth.signInWithPassword({
        email: email.trim().toLowerCase(),
        password,
      });

      if (authError) {
        setErrorMessage(`Authentication Error [${authError.status || '401'}]: ${authError.message}`);
        setLoading(false);
        return;
      }

      if (!authData.user || !authData.session) {
        setErrorMessage('Authentication failed: No active user session returned.');
        setLoading(false);
        return;
      }

      // 2. Ensure session handling and attach access token to request
      await supabase.auth.setSession(authData.session);

      // 3. Retrieve user profile using exact public.user_profiles columns
      const { data: profile, error: profileError } = await supabase
        .from('user_profiles')
        .select('id, full_name, role, is_active')
        .eq('id', authData.user.id)
        .single();

      if (profileError || !profile) {
        const code = profileError?.code || 'UNKNOWN';
        const msg = profileError?.message || 'Profile record not found.';
        setErrorMessage(`User profile error [Code: ${code}]: ${msg}`);
        setLoading(false);
        return;
      }

      // 4. Verify role === 'OWNER' and is_active === true
      const roleStr = String(profile.role || '').toUpperCase();
      if (roleStr !== 'OWNER') {
        setErrorMessage('Access denied: Active OWNER account role required to enter HOOYAH Owner Portal.');
        setLoading(false);
        return;
      }

      if (!profile.is_active) {
        setErrorMessage('Access denied: User account is inactive.');
        setLoading(false);
        return;
      }

      onLogin({
        id: authData.user.id,
        name: profile.full_name || authData.user.email || 'Owner',
        email: authData.user.email || email,
        role: 'owner',
        plantLocation: 'Wayanad Manufacturing Plant, Kerala'
      });
    } catch (err: any) {
      console.error('Login error:', err);
      setErrorMessage(err.message || 'An unexpected error occurred during login.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-950 flex items-center justify-center p-4 relative overflow-x-hidden">
      <div className="absolute top-1/4 left-1/4 w-96 h-96 bg-teal-600/10 rounded-full blur-3xl pointer-events-none"></div>
      <div className="absolute bottom-1/4 right-1/4 w-96 h-96 bg-cyan-600/10 rounded-full blur-3xl pointer-events-none"></div>

      <div className="w-full max-w-md bg-slate-900 border border-slate-800 rounded-3xl shadow-2xl p-4 sm:p-8 relative z-10 text-slate-100">
        <div className="text-center mb-5">
          <div className="w-16 h-16 rounded-2xl bg-gradient-to-br from-teal-500 to-cyan-600 flex items-center justify-center mx-auto shadow-xl shadow-teal-500/20 text-white mb-4">
            <BrandLogo className="w-16 h-16" />
          </div>
          <img src={BRAND.socks} alt="Synthetic illustration socks" className="w-full h-24 object-cover rounded-xl mb-4"/><h1 className="text-2xl font-black tracking-tight text-white">HOOYAH ERP</h1>
          <p className="text-sm text-teal-400 font-semibold mt-1">Designer socks manufacturer • Owner Portal</p>
          
          <div className="mt-3 inline-flex items-center space-x-1.5 px-3 py-1 bg-amber-500/10 border border-amber-500/30 rounded-full text-amber-300 text-xs font-semibold">
            <ShieldCheck className="w-3.5 h-3.5 text-amber-400" />
            <span>Supabase Authenticated Owner Access</span>
          </div>
        </div>

        {!config.isConfigured && (
          <div className="mb-6 p-4 bg-amber-500/10 border border-amber-500/30 rounded-2xl text-amber-300 text-xs space-y-2">
            <div className="flex items-center space-x-2 font-bold">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>Supabase Key Required</span>
            </div>
            <p>Project URL is set to <span className="font-mono text-white">{config.url}</span>. Please enter your publishable Anon Key to proceed.</p>
            <button
              type="button"
              onClick={onOpenSettings}
              className="w-full py-2 bg-amber-500 hover:bg-amber-600 text-slate-950 font-bold rounded-xl text-xs transition-colors"
            >
              Configure Supabase Anon Key Now
            </button>
          </div>
        )}

        {errorMessage && (
          <div className="mb-6 p-4 bg-rose-500/10 border border-rose-500/30 rounded-2xl text-rose-300 text-xs flex items-start space-x-2">
            <AlertCircle className="w-4 h-4 shrink-0 mt-0.5 text-rose-400" />
            <span className="break-all">{errorMessage}</span>
          </div>
        )}

        <p className="mb-3 text-xs text-slate-400 break-all">Login update V9.1 • {config.url}</p>
        <form onSubmit={handleLogin} className="space-y-4">
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1">Owner Email</label>
            <div className="relative">
              <Mail className="w-4 h-4 text-slate-500 absolute left-3.5 top-3.5" />
              <input
                type="email"
                autoCapitalize="none"
                autoCorrect="off"
                spellCheck={false}
                autoComplete="username"
                inputMode="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full bg-slate-950 border border-slate-800 rounded-xl px-4 py-3 pl-10 text-sm text-white focus:outline-none focus:border-teal-500 transition-colors"
                placeholder="owner@example.invalid"
                required
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1">Password</label>
            <div className="relative">
              <Lock className="w-4 h-4 text-slate-500 absolute left-3.5 top-3.5" />
              <input
                type={showPassword ? "text" : "password"}
                autoCapitalize="none"
                autoCorrect="off"
                spellCheck={false}
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="pr-20 w-full bg-slate-950 border border-slate-800 rounded-xl px-4 py-3 pl-10 text-sm text-white focus:outline-none focus:border-teal-500 transition-colors"
                placeholder="••••••••"
                required
              />
              <button type="button" onClick={() => setShowPassword(v => !v)} aria-pressed={showPassword} className="absolute right-3 top-3 text-xs font-semibold text-teal-300 p-1">{showPassword ? "Hide" : "Show"}</button>
            </div>
          </div>

          <button
            type="submit"
            disabled={loading || !config.isConfigured}
            className="w-full bg-gradient-to-r from-teal-500 to-cyan-600 text-white font-bold py-3.5 px-4 rounded-xl shadow-lg shadow-teal-500/25 hover:from-teal-600 hover:to-cyan-700 transition-all flex items-center justify-center space-x-2 text-sm cursor-pointer disabled:opacity-50"
          >
            {loading ? (
              <><BrandLogo className="w-7 h-7"/><span>Signing in securely…</span></>
            ) : (
              <>
                <span>Sign In to Owner Portal</span>
                <ArrowRight className="w-4 h-4" />
              </>
            )}
          </button>
        </form>

        <div className="mt-6 pt-6 border-t border-slate-800 flex items-center justify-between">
          <button
            onClick={onOpenSettings}
            className="text-xs text-slate-400 hover:text-teal-400 flex items-center space-x-1.5 transition-colors"
          >
            <Database className="w-3.5 h-3.5" />
            <span>{config.isConfigured ? 'Supabase Connected' : 'Configure Supabase DB'}</span>
          </button>

          <span className="text-xs text-slate-500">Wayanad, Kerala</span>
        </div>
      </div>
    </div>
  );
};


type Row = Record<string, any>;
type Data = { batches: Row[]; lines: Row[]; rm: Row[]; fg: Row[]; tb: Row[]; pl: Row[]; bs: Row[] };
const money = (v: number) => new Intl.NumberFormat('en-IN', {style:'currency',currency:'INR',maximumFractionDigits:2}).format(v);
const num = (v: any) => Number(v);
const sum = (rows: Row[], field: string) => rows.reduce((s,r)=>s+num(r[field]),0);
function Table({rows, cols}: {rows: Row[]; cols: [string,string,boolean?][]}) {
  return <div className="max-w-full overflow-x-auto bg-white rounded-xl border border-slate-200"><table className="w-full text-sm text-left"><thead className="bg-slate-100"><tr>{cols.map(([k,label])=><th key={k} className="p-3 whitespace-nowrap">{label}</th>)}</tr></thead><tbody>{rows.map((r,i)=><tr key={i} className="border-t border-slate-100">{cols.map(([k,,currency])=><td key={k} className="p-3 whitespace-nowrap">{currency ? money(num(r[k])) : String(r[k]??'—')}</td>)}</tr>)}</tbody></table>{!rows.length && <p className="p-4 text-slate-500">No records returned.</p>}</div>;
}
function InvoiceScanner({rm,onPosted}: {rm:Row[];onPosted:(id:string)=>void}){
  const [mapping,setMapping]=useState(false);
  const [verified,setVerified]=useState(false);
  const [postingPurchase,setPostingPurchase]=useState(false);
  const [attempted,setAttempted]=useState(false);
  const [postError,setPostError]=useState('');
  const postLock=useRef(false);
  const [text,setText]=useState('');
  const [file,setFile]=useState<File|null>(null);
  const [result,setResult]=useState<Row|null>(null);
  const [err,setErr]=useState('');
  const [loading,setLoading]=useState(false);
  const [mode,setMode]=useState<'text'|'image'>('text');
  async function extract(){
    if(loading||postingPurchase||attempted)return;
    setMapping(false);setVerified(false);setPostError('');
    setLoading(true);setErr('');setResult(null);
    try{
      const sb=getSupabase();if(!sb)throw new Error('Supabase not configured');
      let body:Row;
      if(mode==='text'){
        if(!text.trim()||text.length>30000)throw new Error('Enter invoice text (maximum 30,000 characters).');
        body={invoice_text:text.trim()};
      }else{
        if(!file||!['image/jpeg','image/png','image/webp'].includes(file.type)||file.size>5000000)throw new Error('Select a JPG, PNG or WebP image up to 5 MB.');
        const base64=await new Promise<string>((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result).split(',')[1]||'');reader.onerror=()=>reject(new Error('Could not read image'));reader.readAsDataURL(file);});
        if(!base64)throw new Error('Empty image');
        body={image_base64:base64,mime_type:file.type};
      }
      const {data:sessionData,error:sessionError}=await sb.auth.getSession();
      if(sessionError||!sessionData.session?.access_token)throw new Error('Please sign in again.');
      const {data:response,error:invokeError}=await sb.functions.invoke('scan-invoice',{body,headers:{Authorization:'Bearer '+sessionData.session.access_token}});
      if(invokeError){
        let detail='';
        try{const r=await invokeError.context?.json();detail=[r?.code,r?.error,r?.message,r?.provider_status].filter(v=>typeof v==='string'||typeof v==='number').join(' | ');}catch{}
        throw new Error(detail||invokeError.message||'Extraction request failed');
      }
      if(!response?.success||response.status!=='DRAFT'||response.accounting_posted!==false||!Array.isArray(response.invoice?.items))throw new Error('Unexpected scanner response; no draft accepted.');
      setResult(response);
    }catch(e:any){setErr(e?.message||'Extraction failed');}finally{setLoading(false);}
  }
  const invoice=result?.invoice;
  const line=invoice?.items?.[0];
  const numeric=(v:any)=>v===null||v===undefined||String(v).trim()===''?NaN:Number(String(v).replace(/,/g,'').replace(/%$/,'').trim());
  const zero=(v:any)=>v===null||v===undefined||numeric(v)===0;
  const dateText=String(invoice?.invoice_date??'').trim().toLowerCase();
  const stock=rm.find(r=>r.code==='RM001');
  // Deliberately narrow capstone-only workflow, not a general-purpose purchase form.
  const eligible=!!invoice&&invoice.items.length===1&&
    String(invoice.document_type??'').trim().toUpperCase().replace(/\s+/g,'_')==='TAX_INVOICE'&&
    String(invoice.invoice_number??'').trim().toUpperCase()==='DEMO-YARN-001'&&
    ['01/12/2026','01 dec 2026','2026-12-01','01-12-2026','1 dec 2026','01 december 2026','1 december 2026'].includes(dateText)&&
    String(invoice.currency??'').trim().toUpperCase()==='INR'&&
    ['DEMO SYNTHETIC YARN SUPPLIERS','DEMO YARN TRADERS'].includes(String(invoice.supplier_name??'').trim().toUpperCase())&&
    /black\s+synthetic\s+yarn/i.test(String(line?.description??''))&&
    ['kg','kgs','kilogram','kilograms'].includes(String(line?.unit??'').trim().toLowerCase())&&
    numeric(line?.quantity)===100&&numeric(line?.unit_price)===360&&numeric(line?.gst_rate)===5&&
    numeric(line?.taxable_value)===36000&&zero(line?.discount)&&zero(line?.cgst)&&zero(line?.sgst)&&
    (line?.igst==null||numeric(line.igst)===1800)&&[36000,37800].includes(numeric(line?.line_total))&&
    numeric(invoice.subtotal)===36000&&numeric(invoice.total_igst)===1800&&numeric(invoice.grand_total)===37800&&
    zero(invoice.total_cgst)&&zero(invoice.total_sgst)&&zero(invoice.freight)&&zero(invoice.round_off)&&
    !!stock&&num(stock.current_qty_kg)===30&&num(stock.current_value_inr)===7950;
  async function postDemoPurchase(){
    if(!eligible||!mapping||!verified||attempted||postLock.current||loading)return;
    postLock.current=true;setPostingPurchase(true);setAttempted(true);setPostError('');
    try{
      const sb=getSupabase();if(!sb)throw new Error('Supabase not configured');
      const {data:sessionData,error:sessionError}=await sb.auth.getSession();
      if(sessionError||!sessionData.session?.user)throw new Error('Please sign in again.');
      // Resolve the synthetic supplier in the evaluator's own isolated database.
      const {data:supplier,error:supplierError}=await sb.from('suppliers').select('id').eq('name','Demo Supplier').single();
      if(supplierError||!supplier?.id)throw new Error('Create the synthetic Demo Supplier master first.');
      // Fixed idempotency key for this one verified synthetic invoice; never generate a retry key.
      const {data:id,error}=await sb.rpc('rpc_post_purchase_invoice',{p_payload:{
        idempotency_key:'HOOYAH-DEMO-PUR-001',supplier_id:supplier.id,
        invoice_number:'DEMO-YARN-001',document_type:'TAX_INVOICE',invoice_timestamp:'2026-12-01T10:00:00+05:30',
        is_interstate:true,is_gst_recoverable:true,payment_mode:'CREDIT',
        notes:'SYNTHETIC CAPSTONE ONLY; manual mapping to Demo Supplier; simulated recoverable IGST; not eligible for actual tax credit.',
        lines:[{material_code:'RM001',quantity_kg:numeric(line.quantity),unit_price_inr:numeric(line.unit_price),discount_inr:0,gst_rate_percent:numeric(line.gst_rate)}]
      }});
      if(error)throw error;
      if(typeof id!=='string'||!id)throw new Error('Unexpected RPC response');
      onPosted(id);
    }catch(e:any){setPostError('Posting not confirmed: '+(e?.message||'Unknown error')+'. Do not retry until purchase and stock records have been checked in Supabase.');}
    finally{setPostingPurchase(false);}
  }
  const display=(v:any)=>v===null||v===undefined?'Not extracted':typeof v==='object'?JSON.stringify(v):String(v);
  return <section className="space-y-4">
    <h1 className="text-2xl font-bold">AI Invoice Scan</h1>
    <p className="text-sm text-slate-600">Gemini via authenticated Supabase Edge Function. Synthetic test invoices only. Extraction does not save or post any transaction. Educational copy of V9.1 — restricted demo purchase review.</p>
    <div className="bg-white rounded-xl border p-4 space-y-3">
      <div className="flex gap-3 flex-wrap">{(['text','image'] as const).map(m=><button type="button" key={m} disabled={loading||postingPurchase||attempted} onClick={()=>{setMode(m);setResult(null);setErr('');setMapping(false);setVerified(false);}} className={'px-4 py-2 rounded-lg '+(mode===m?'bg-teal-700 text-white':'bg-slate-100')}>{m==='text'?'Paste invoice text':'Upload invoice photo'}</button>)}</div>
      {mode==='text'?<textarea aria-label="Invoice text" rows={6} maxLength={30000} disabled={loading||postingPurchase||attempted} value={text} onChange={e=>{setText(e.target.value);setResult(null);setErr('');}} placeholder="Paste synthetic invoice text here" className="w-full border rounded-lg p-3"/>:<><input aria-label="Invoice photo" type="file" className="block w-full min-w-0 text-sm" accept="image/jpeg,image/png,image/webp" disabled={loading||postingPurchase||attempted} onChange={e=>{setFile(e.target.files?.[0]||null);setResult(null);setErr('');}}/><p className="text-sm text-slate-500">JPG, PNG, WebP only; maximum 5 MB. PDF not supported by the current backend.</p></>}
      <button type="button" disabled={loading||postingPurchase||attempted||(mode==='text'?!text.trim():!file)} onClick={extract} className="bg-teal-700 text-white px-4 py-3 rounded-lg disabled:opacity-50">{loading?'Extracting with Gemini…':'Extract invoice with AI'}</button>
      {loading&&<BrandLoading message="AI is analyzing your invoice…"/>}{postingPurchase&&<BrandLoading message="Updating accounts and inventory…"/>}{err&&<p role="alert" className="bg-red-50 text-red-800 rounded-lg p-3">{err}</p>}
    </div>
    {invoice&&<div className="bg-white border rounded-xl p-4 space-y-4">
      <p className="bg-amber-50 border border-amber-200 rounded-lg p-3 font-medium">AI extraction draft — not saved or posted. Verify every field against the source document.</p>
      <p className="text-sm">Provider: {display(result?.provider)} • Model: {display(result?.model)}</p>
      <div className="grid sm:grid-cols-2 gap-3">{[['document_type','Document type'],['supplier_name','Supplier'],['supplier_gstin','Supplier GSTIN'],['invoice_number','Invoice number'],['invoice_date','Invoice date'],['currency','Currency'],['subtotal','Subtotal'],['total_cgst','CGST'],['total_sgst','SGST'],['total_igst','IGST'],['freight','Freight'],['round_off','Round off'],['grand_total','Grand total']].map(([k,label])=><div key={k} className="border rounded-lg p-3"><p className="text-xs text-slate-500">{label}</p><p className="font-semibold break-words">{display(invoice[k])}</p></div>)}</div>
      <h2 className="font-bold">Extracted line items</h2><Table rows={invoice.items} cols={[["description","Description"],["hsn_code","HSN"],["quantity","Qty"],["unit","Unit"],["unit_price","Rate"],["discount","Discount"],["taxable_value","Taxable value"],["gst_rate","GST %"],["cgst","CGST"],["sgst","SGST"],["igst","IGST"],["line_total","Line total"]]}/>
      <h2 className="font-bold">AI warnings</h2><ul className="list-disc pl-5">{Array.isArray(invoice.warnings)&&invoice.warnings.length?invoice.warnings.map((w:any,i:number)=><li key={i}>{display(w)}</li>):<li>No warnings returned; human review still required.</li>}</ul>
      <div className="border border-teal-300 rounded-xl p-4 space-y-4 bg-teal-50">
        <h2 className="text-lg font-bold">Human review — synthetic purchase only</h2>
        <p className="text-sm">V8 supports only the reconciled single-line sample DEMO-YARN-001. Other invoices remain extraction-only. Missing GSTIN means this is not a valid document for actual GST credit or payment.</p>
        {!eligible&&<p role="alert" className="bg-amber-100 rounded-lg p-3">Posting disabled: extraction or opening stock does not match the verified sample. Check the source and refresh database records. No automatic correction or posting has occurred.</p>}
        {eligible&&<>
          <div className="grid sm:grid-cols-2 gap-3 text-sm">
            <div>Invoice: <b>DEMO-YARN-001</b><br/>Date: 01 Dec 2026 (simulation)</div>
            <div>Extracted supplier: <b>{display(invoice.supplier_name)}</b><br/>Mapped master: <b>Demo Supplier</b></div>
            <div>Material: <b>RM001 — Black Yarn</b><br/>100 kg × ₹360</div>
            <div>Credit purchase • Interstate<br/>Illustrative recoverable IGST: ₹1,800</div>
          </div>
          <p className="text-sm">Review tax allocation: AI header IGST {money(numeric(invoice.total_igst))}; AI line IGST {display(line.igst)}; AI line total {display(line.line_total)}. For this one-line sample the reviewed line IGST is ₹1,800 and the tax-inclusive total is ₹37,800. The RPC recalculates tax and landed cost from the reviewed quantity, rate and GST percentage.</p>
          <Table rows={[{account:'1200 — Raw materials',dr:36000,cr:0},{account:'1400 — GST recoverable (simulated)',dr:1800,cr:0},{account:'2000 — Supplier payable',dr:0,cr:37800}]} cols={[["account","Expected journal"],["dr","Debit",true],["cr","Credit",true]]}/>
          <p className="font-semibold">Expected stock: 30 → 130 kg • WAC ₹265 → ₹338.0769/kg • Value ₹43,950</p>
          <label className="flex gap-3 items-start"><input type="checkbox" className="w-5 h-5 shrink-0" disabled={attempted||postingPurchase} checked={mapping} onChange={e=>{setMapping(e.target.checked);setVerified(false);}}/><span>I have checked the source and explicitly map the fictional supplier to Demo Supplier and this yarn to RM001.</span></label>
          <label className="flex gap-3 items-start"><input type="checkbox" className="w-5 h-5 shrink-0" disabled={!mapping||attempted||postingPurchase} checked={verified} onChange={e=>setVerified(e.target.checked)}/><span>I verified the date, quantity, price, credit terms and corrected tax allocation. I authorize permanent posting of this synthetic purchase using simulated recoverable IGST, with no actual GST claim.</span></label>
          <button type="button" disabled={!mapping||!verified||attempted||postingPurchase||loading} onClick={postDemoPurchase} className="bg-teal-700 text-white px-4 py-3 rounded-lg disabled:opacity-50">{postingPurchase?'Posting via secured RPC…':'Confirm & post synthetic purchase'}</button>
        </>}
        {postError&&<p role="alert" className="bg-red-50 text-red-800 rounded-lg p-3">{postError}</p>}
      </div>
    </div>}
  </section>;
}

export default function App(){
  const [user,setUser]=useState<UserProfile|null>(null);
  const [tab,setTab]=useState('dashboard');
  const [collapsed,setCollapsed]=useState(false);
  const [mobileNav,setMobileNav]=useState(false);
  useEffect(()=>{
    const mq=window.matchMedia('(min-width: 1024px)');
    const close=()=>{if(mq.matches)setMobileNav(false);};
    const escape=(e:KeyboardEvent)=>{if(e.key==='Escape')setMobileNav(false);};
    mq.addEventListener('change',close);window.addEventListener('keydown',escape);
    return ()=>{mq.removeEventListener('change',close);window.removeEventListener('keydown',escape);};
  },[]);
  useEffect(()=>{if(!user)setMobileNav(false);},[user]);
  const [settings,setSettings]=useState(false);
  const [data,setData]=useState<Data|null>(null);
  const [error,setError]=useState('');
  const [busy,setBusy]=useState(false);
  const [revision,setRevision]=useState(0);
  const [posting,setPosting]=useState(false);
  const [confirmBatch,setConfirmBatch]=useState<string|null>(null);
  const [notice,setNotice]=useState('');
  useEffect(()=>{
    const sb=getSupabase(); if(!sb)return;
    let alive=true;
    sb.auth.getSession().then(async ({data:{session}})=>{
      if(!session?.user)return;
      const {data:p,error}=await sb.from('user_profiles').select('id,full_name,role,is_active').eq('id',session.user.id).single();
      if(alive&&!error&&p?.role==='OWNER'&&p.is_active) setUser({id:p.id,name:p.full_name,email:session.user.email||'',role:'owner',plantLocation:'Wayanad, Kerala'});
    }).catch(()=>{});
    const {data:{subscription}}=sb.auth.onAuthStateChange((event)=>{if(event==='SIGNED_OUT'){setUser(null);setData(null);setConfirmBatch(null);}});
    return ()=>{alive=false;subscription.unsubscribe();};
  },[]);
  useEffect(()=>{
    if(!user){setData(null);return;}
    let alive=true; setBusy(true);setError('');setData(null);
    const load=async()=>{
      const sb=getSupabase();if(!sb)throw new Error('Supabase not configured');
      const read=async (name:string,fields:string)=>{
        const {data,error}=await sb.from(name).select(fields).limit(1000);
        if(error)throw new Error(name+': '+error.message);
        if(!data || data.length>=1000)throw new Error(name+': incomplete results; pagination required');
        return data as Row[];
      };
      const [batches,lines,rm,fg,tb,pl,bs]=await Promise.all([
        read('opening_balance_batches','id,cutoff_date,is_locked,approved_by_name,approved_at'),
        read('opening_balance_lines','id,batch_id,category,code_or_name,quantity,unit_wac_inr,debit_inr,credit_inr,notes'),
        read('raw_materials','code,name,current_qty_kg,current_wac_inr,current_value_inr'),
        read('finished_products','sku,name,current_qty_pairs,current_wac_inr,current_value_inr'),
        read('v_trial_balance','account_code,account_name,account_type,net_debit_balance_inr,net_credit_balance_inr'),
        read('v_profit_and_loss','account_code,line_item,account_type,amount_inr'),
        read('v_balance_sheet','account_code,account_name,section,balance_inr')]);
      if(alive)setData({batches,lines,rm,fg,tb,pl,bs});
    };
    load().catch(e=>{if(alive)setError(e.message||'Database read failed');}).finally(()=>{if(alive)setBusy(false);});
    return ()=>{alive=false;};
  },[user,revision]);
  async function logout(){const sb=getSupabase();if(sb){const {error}=await sb.auth.signOut();if(error){setError(error.message);return;}}setUser(null);setData(null);setNotice('');setConfirmBatch(null);}
  async function approve(b:Row, lines:Row[]){
    if(posting||busy||b.is_locked||!lines.length)return;
    const dr=sum(lines,'debit_inr'),cr=sum(lines,'credit_inr');
    if(dr<=0||Math.round(dr*100)!==Math.round(cr*100))return;
    if(confirmBatch!==b.id)return;
    setConfirmBatch(null);
    setPosting(true);setNotice('');setError('');
    try{const sb=getSupabase();if(!sb)throw new Error('Not connected');const {error}=await sb.rpc('rpc_approve_opening_balances',{p_batch_id:b.id});if(error)throw error;setNotice('Approval RPC succeeded. Refreshing database balances.');}
    catch(e:any){setNotice('Approval not confirmed: '+(e.message||'Unknown error')+'. Refresh and check batch status before retrying.');}
    finally{setPosting(false);setRevision(x=>x+1);}
  }
  const modal=<SettingsModal isOpen={settings} onClose={()=>setSettings(false)} onConfigChanged={()=>{setUser(null);setData(null);window.location.reload();}}/>;
  if(!user)return <><LoginModal onLogin={setUser} onOpenSettings={()=>setSettings(true)}/>{modal}</>;
  const net=(code:string)=>{const r=data?.tb.find(x=>x.account_code===code);return r?num(r.net_debit_balance_inr)-num(r.net_credit_balance_inr):0;};
  const pending=data?.batches.filter(x=>!x.is_locked)||[];
  const stockCols:[string,string,boolean?][]=[['name','Item'],['current_wac_inr','WAC / unit',true],['current_value_inr','Stock value',true]];
  return <div className="flex h-dvh bg-slate-100 text-slate-900 overflow-hidden">
    <div className="hidden lg:flex shrink-0"><Sidebar activeTab={tab} setActiveTab={setTab} user={user} onLogout={logout} isCollapsed={collapsed} setIsCollapsed={setCollapsed}/></div>
    {mobileNav&&<div className="fixed inset-0 z-40 flex lg:hidden" role="dialog" aria-label="Navigation menu" aria-modal="true">
      <button type="button" aria-label="Close navigation" onClick={()=>setMobileNav(false)} className="absolute inset-0 bg-slate-950/60"/>
      <div className="relative z-10 flex flex-col h-full w-72 max-w-[85vw] bg-slate-900 overflow-hidden shadow-xl">
        <button type="button" autoFocus onClick={()=>setMobileNav(false)} className="text-white text-right px-4 py-3 shrink-0">Close menu ✕</button>
        <div className="flex flex-1 min-h-0 [&>aside]:w-full"><Sidebar activeTab={tab} setActiveTab={t=>{setTab(t);setMobileNav(false);}} user={user} onLogout={()=>{setMobileNav(false);void logout();}} isCollapsed={false} setIsCollapsed={()=>setMobileNav(false)}/></div>
      </div>
    </div>}
    <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
      <div className="hidden lg:block shrink-0"><Header activeTab={tab} user={user} isCollapsed={collapsed} setIsCollapsed={setCollapsed} onOpenSettings={()=>setSettings(true)} isSupabaseConnected={!!data&&!error}/></div>
      <header className="lg:hidden shrink-0 flex items-center gap-2 bg-slate-900 text-white px-3 py-3">
        <button type="button" aria-label="Open navigation" aria-expanded={mobileNav} onClick={()=>setMobileNav(true)} className="rounded-lg bg-slate-800 px-3 py-2 text-xl leading-none">☰</button>
        <BrandLogo className="w-9 h-9"/><div className="flex-1 min-w-0"><p className="font-bold truncate">HOOYAH ERP</p><p className="text-xs text-teal-300 truncate">Wayanad Socks Plant</p></div>
        <button type="button" onClick={()=>setSettings(true)} className="rounded-lg bg-slate-800 px-2 py-2 text-xs">Settings</button>
        <span role="status" aria-label={data&&!error?'Supabase connected':'Database not ready'} title={data&&!error?'Supabase connected':'Database not ready'} className={'w-3 h-3 rounded-full shrink-0 '+(data&&!error?'bg-emerald-400':'bg-amber-400')}/>
      </header>
      <main className="flex-1 min-w-0 overflow-y-auto overflow-x-hidden p-3 sm:p-4 lg:p-8 space-y-5 break-words">
    <div className="bg-amber-50 border border-amber-200 rounded-xl p-3 text-sm">HOOYAH • Beta / synthetic demonstration data • Posted balances only, unless explicitly marked draft. No date filter applied.</div>
    <button disabled={busy||posting} onClick={()=>setRevision(x=>x+1)} className="rounded-lg bg-slate-800 text-white px-4 py-2 disabled:opacity-50">Refresh from database</button>
    {busy&&<BrandLoading message="Synchronizing factory records…"/>}{posting&&<BrandLoading message="Posting opening balances…"/>}{error&&<p className="bg-red-50 text-red-800 p-4 rounded-xl">Database error: {error}</p>}{notice&&<p className="bg-blue-50 p-4 rounded-xl">{notice}</p>}
    {data&&!busy&&!error&&<>
      {tab==='dashboard'&&<><div className="bg-slate-900 text-white rounded-2xl p-5 border-b-4 border-orange-400 flex flex-wrap items-center gap-4"><BrandLogo className="w-14 h-14"/><div className="flex-1 min-w-[150px]"><h1 className="text-2xl font-bold">HOOYAH Owner Dashboard</h1><p className="text-teal-200 mt-2">Designer socks manufacturer</p><p className="text-xs text-slate-300 mt-1">Wayanad, Kerala • Database-backed demo</p></div><img src={BRAND.custom} alt="HOOYAH branded socks from catalogue" className="w-full sm:w-32 h-24 object-cover rounded-lg"/></div>{pending.length>0&&<p className="bg-amber-100 p-4 rounded-xl">Opening balances are not yet posted. Review them in Opening Balances before interpreting financial figures.</p>}<div className="grid grid-cols-1 min-[360px]:grid-cols-2 xl:grid-cols-3 gap-3 lg:gap-4">{[['Cash & bank',net('1000')+net('1010')],['Inventory (GL)',net('1200')+net('1210')+net('1300')],['Receivables',net('1100')],['Supplier payables',-net('2000')],['Total assets',sum(data.bs.filter(r=>r.section==='ASSET'),'balance_inr')],['Profit / (loss), all posted entries',num(data.pl.find(r=>r.account_code==='NET_PROFIT')?.amount_inr??0)]].map(([label,value])=><div key={String(label)} className="bg-white border border-slate-200 rounded-xl p-3 lg:p-5 min-w-0"><p className="text-sm text-slate-500">{label}</p><p className="text-base sm:text-2xl font-bold mt-2 break-words">{money(Number(value))}</p></div>)}</div><div className="flex flex-wrap gap-3">{[['opening_balances','Review opening balances'],['raw_materials','Check yarn stock'],['financials','Financial reports']].map(([id,label])=><button key={id} onClick={()=>setTab(id)} className="bg-teal-700 text-white rounded-lg px-4 py-3">{label}</button>)}</div></>}
      {tab==='opening_balances'&&<><h1 className="text-2xl font-bold">Opening balance review — V4</h1>{!data.batches.length&&<p>No opening batch found.</p>}{data.batches.map(b=>{const lines=data.lines.filter(l=>l.batch_id===b.id);const dr=sum(lines,'debit_inr'),cr=sum(lines,'credit_inr');return <section key={b.id} className="space-y-3 bg-white p-4 rounded-xl"><h2 className="font-bold">{b.cutoff_date} • {b.is_locked?'Posted / locked':'Draft — not posted'}</h2><p>{lines.length} entries • Debit {money(dr)} • Credit {money(cr)} • Difference {money(dr-cr)}</p>{b.is_locked&&<p>Approved by {b.approved_by_name} on {b.approved_at}</p>}{!b.is_locked&&<div className="border border-amber-400 bg-amber-50 rounded-xl p-4 space-y-3"><p className="font-bold">Review and authorize demo posting</p><label className="flex items-center gap-3 cursor-pointer"><input type="checkbox" className="w-5 h-5" checked={confirmBatch===b.id} disabled={posting||busy} onChange={e=>setConfirmBatch(e.target.checked?b.id:null)}/> I confirm permanent posting of this synthetic opening batch dated {b.cutoff_date}.</label><button type="button" disabled={posting||busy||confirmBatch!==b.id||!lines.length||dr<=0||Math.round(dr*100)!==Math.round(cr*100)} onClick={()=>approve(b,lines)} className="bg-teal-700 text-white rounded-lg px-4 py-3 disabled:opacity-50">{posting?'Posting…':'Confirm & post demo balances'}</button><p className="text-sm">{confirmBatch===b.id?'Confirmation selected. Click the posting button to proceed.':'Tick the checkbox to enable posting.'}</p></div>}<Table rows={lines} cols={[["category","Category"],["code_or_name","Item / account"],["quantity","Quantity"],["unit_wac_inr","Unit cost",true],["debit_inr","Debit",true],["credit_inr","Credit",true]]}/></section>;})}</>}
      {tab==='raw_materials'&&<><h1 className="text-2xl font-bold">Raw material inventory</h1><BrandPhoto src={BRAND.yarn} alt="Catalogue yarn and fabric illustration"/><p>Total value: {money(sum(data.rm,'current_value_inr'))}</p><Table rows={data.rm} cols={[["code","Code"],["current_qty_kg","Quantity (kg)"],...stockCols]}/></>}
      {tab==='finished_goods'&&<><h1 className="text-2xl font-bold">Finished goods inventory</h1><BrandPhoto src={BRAND.socks} alt="HOOYAH socks collection"/><p>Total value: {money(sum(data.fg,'current_value_inr'))}</p><Table rows={data.fg} cols={[["sku","SKU"],["current_qty_pairs","Quantity (pairs)"],...stockCols]}/></>}
      {tab==='financials'&&<><h1 className="text-2xl font-bold">Trial balance — posted journals</h1><p>Debit {money(sum(data.tb,'net_debit_balance_inr'))} • Credit {money(sum(data.tb,'net_credit_balance_inr'))}</p><Table rows={data.tb.filter(r=>num(r.net_debit_balance_inr)||num(r.net_credit_balance_inr))} cols={[["account_code","Code"],["account_name","Account"],["net_debit_balance_inr","Debit",true],["net_credit_balance_inr","Credit",true]]}/><h2 className="text-xl font-bold">Profit & loss</h2><Table rows={data.pl} cols={[["line_item","Account"],["account_type","Type"],["amount_inr","Amount",true]]}/><h2 className="text-xl font-bold">Balance sheet</h2><Table rows={data.bs} cols={[["section","Section"],["account_name","Account"],["balance_inr","Balance",true]]}/></>}
      {tab==='scan_invoice'&&<InvoiceScanner key={user.id} rm={data.rm} onPosted={id=>{setNotice("Purchase RPC returned invoice "+id+". Verify refreshed stock and GL against the expected results.");setTab("raw_materials");setRevision(x=>x+1);}}/> }
      {!['dashboard','opening_balances','raw_materials','finished_goods','financials','scan_invoice'].includes(tab)&&<div className="bg-white p-6 rounded-xl">{tab==='costing'&&<BrandPhoto src={BRAND.production} alt="Catalogue manufacturing process"/>}{tab==='reports'&&<BrandPhoto src={BRAND.custom} alt="Catalogue customized socks"/>}<h2 className="text-xl font-bold">Integration pending</h2><p className="mt-2">This module is disabled until its secured backend workflow is verified. No fictional transactions or local posting are enabled.</p></div>}
    </>}
  </main></div>{modal}</div>;
}
