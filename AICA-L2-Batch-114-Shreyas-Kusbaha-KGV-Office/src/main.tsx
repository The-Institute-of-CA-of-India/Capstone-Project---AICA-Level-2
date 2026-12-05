import React, { useState, useEffect } from "react";
import type { FormEvent } from "react";
import { createRoot } from "react-dom/client";

import {
  LayoutDashboard, ClipboardList, CalendarCheck,
  CalendarDays, Users, Building2, CalendarClock,
  CheckCircle, Bell, BarChart3, Settings,
  LogOut, Moon, Sun, ShieldCheck, AlertCircle,
  Menu, LockKeyhole
} from "lucide-react";

import {
  signInWithEmailAndPassword,
  onAuthStateChanged,
  signOut
} from "firebase/auth";

import { doc, getDocFromServer } from "./cloud-data";
import { auth, db, cloudBuild, setLoginPersistence } from "./firebase";

import "@fontsource/poppins/400.css";
import "@fontsource/poppins/500.css";
import "@fontsource/poppins/600.css";
import "@fontsource/poppins/700.css";
import "./style.css";
import { Reports } from "./Reports";
import { TaskManager, useTaskRegister } from "./TaskManager";
import { ActionCenter, useActionData } from "./Phase5A";
import type { Notice } from "./Phase5A";
import { useAttendance, AttendancePage, AttendanceSummary, AttendanceLink } from "./Attendance";
import { useCompliance, CompliancePage, ComplianceSummary } from "./Compliance";
import { MasterData } from "./MasterData";
import {parseAttendanceQR,attendanceLinkPresent} from "./attendance-qr";
import type {AttendanceQR} from "./attendance-qr";

type Profile = {
  name: string;
  role: "director" | "employee";
};

const navigation = [
  { name: "Dashboard", icon: LayoutDashboard },
  { name: "Tasks", icon: ClipboardList },
  { name: "Attendance", icon: CalendarCheck },
  { name: "Leave", icon: CalendarDays },
  { name: "Employees", icon: Users, management: true },
  { name: "Clients", icon: Building2, management: true },
  { name: "Compliance", icon: CalendarClock },
  { name: "Approvals", icon: CheckCircle, management: true },
  { name: "Notifications", icon: Bell },
  { name: "Reports", icon: BarChart3, management: true },
  { name: "Settings", icon: Settings }
];

function App() {
  const [qr,setQr]=useState<AttendanceQR|null>(()=>attendanceLinkPresent(location.hash)?parseAttendanceQR(location.href,location.origin):null);
  const [badQr,setBadQr]=useState(()=>attendanceLinkPresent(location.hash)&&!parseAttendanceQR(location.href,location.origin));
  const [remember,setRemember]=useState(false);
  useEffect(()=>{
    function capture(){if(!attendanceLinkPresent(location.hash))return;const parsed=parseAttendanceQR(location.href,location.origin);setQr(parsed);setBadQr(!parsed);history.replaceState(null,'',location.pathname+location.search);}
    capture();window.addEventListener('hashchange',capture);return()=>window.removeEventListener('hashchange',capture);
  },[]);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [profile, setProfile] = useState<Profile | null>(null);
  const [authenticated, setAuthenticated] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [page, setPage] = useState("Dashboard");
  const [taskFocus, setTaskFocus] = useState("");
  const [actionFocus, setActionFocus] = useState("");
  const [menuOpen, setMenuOpen] = useState(false);
  const [dark, setDark] = useState(
    localStorage.getItem("kgv-theme") === "dark"
  );

  useEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    localStorage.setItem("kgv-theme", dark ? "dark" : "light");
  }, [dark]);

  useEffect(() => {
    return onAuthStateChanged(auth, async user => {
      setProfile(null);
      setAuthenticated(Boolean(user));
      setLoading(true);
      setPage("Dashboard");

      if (!user) {
        setLoading(false);
        return;
      }

      try {
        const snapshot = await getDocFromServer(doc(db, "users", user.uid));
        if (auth.currentUser?.uid !== user.uid) return;

        const data = snapshot.data();

        if (
          !snapshot.exists() ||
          !data ||
          !["director", "employee"].includes(data.role) ||
          typeof data.name !== "string"
        ) {
          setError("This account is not authorised.");
          return;
        }

        setProfile({
          name: data.name,
          role: data.role
        });
      } catch {
        setError("Unable to verify account permissions.");
      } finally {
        if (auth.currentUser?.uid === user.uid) setLoading(false);
      }
    });
  }, []);

  async function login(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError("");
    setBusy(true);

    try {
      await setLoginPersistence(remember);
      await signInWithEmailAndPassword(auth, email.trim(), password);
      setPassword("");
    } catch {
      setError("Login failed. Check your credentials.");
    } finally {
      setBusy(false);
    }
  }

  async function logout() {
    await signOut(auth);
    setQr(null);setBadQr(false);
    setError("");
    setPassword("");
    setPage("Dashboard");
  }

  const taskRegister = useTaskRegister(profile?.role);
  const actionData = useActionData(profile?.role);
  const attendanceRegister = useAttendance(profile?.role);
  const complianceRegister = useCompliance(profile?.role);
  function openCompliance(id:string){setActionFocus(id);setPage("Compliance");complianceRegister.refresh();}
  function openTask(id:string){setTaskFocus(id);setPage("Tasks");}
  function openNotice(n:Notice){
    if(n.kind==="compliance"){openCompliance(n.targetId);return;}
    if(n.kind==="leave" || n.kind==="attendance"){setActionFocus(n.targetId);setPage(n.kind==="leave"?"Leave":"Attendance");attendanceRegister.refresh();return;}
    if(n.kind==="info" || n.kind==="transfer"){setActionFocus(n.targetId);setPage(n.kind==="transfer" && profile?.role==="director"?"Approvals":"Dashboard");}
    else if(taskRegister.tasks.some(t=>t.id===n.taskId))openTask(n.taskId);
    else setPage("Notifications");
  }

  if (loading) {
    return <div className="loading">Loading KGV Office...</div>;
  }

  if (authenticated && !profile) {
    return (
      <div className="loading">
        <LockKeyhole size={36} />
        <h2>Access restricted</h2>
        <p>{error || "No authorised employee profile found."}</p>
        <button className="primary" onClick={logout}>
          Sign out
        </button>
      </div>
    );
  }

  if (!profile) {
    return (
      <div className="login-screen">
        <section className="login-brand">
          <div className="logo">KGV</div>
          <h1>KGV Office</h1>
          <p>Your complete office management workspace.</p>
          <div className="brand-feature">
            <ClipboardList /> Task management
          </div>
          <div className="brand-feature">
            <CalendarCheck /> Attendance and leave
          </div>
          <div className="brand-feature">
            <CalendarClock /> Compliance management
          </div>
          <div className="brand-feature">
            <BarChart3 /> Performance reporting
          </div>
          <small>Private workspace | {cloudBuild ? "Cloud candidate" : "Local development"}</small>
        </section>

        <section className="login-area">
          <form className="login-card" onSubmit={login}>
            <ShieldCheck size={38} />
            <h2>Welcome back</h2>
            <p>{qr?"Sign in using the same employee account as the desktop QR. If the code expires, scan a fresh one after signing in.":"Sign in to your office workspace."}</p>{badQr&&<p className="error">Invalid attendance link. Scan a fresh personal QR.</p>}

            <label>Email address</label>
            <input
              type="email"
              autoComplete="username"
              value={email}
              onChange={e => setEmail(e.target.value)}
              placeholder="Enter email address"
              required
            />

            <label>Password</label>
            <input
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={e => setPassword(e.target.value)}
              placeholder="Enter password"
              required
            />

            <label style={{display:'flex',alignItems:'center',gap:8}}><input type="checkbox" style={{width:'auto'}} checked={remember} onChange={e=>setRemember(e.target.checked)}/> Keep me signed in on this private device</label>
            <small>Leave unchecked on shared devices. Office-network and account checks still apply.</small>
            {error && <div className="error">{error}</div>}

            <button className="primary" disabled={busy}>
              {busy ? "Signing in..." : "Sign in"}
            </button>

            <div className="notice">
              {cloudBuild ? "Authorised accounts only. Do not enter office records until acceptance testing is complete." : "Local testing only. Do not enter real employee credentials."}
            </div>
          </form>
        </section>
      </div>
    );
  }

  if(qr&&profile.role==='employee')return <AttendanceLink key={qr.token} qr={qr} name={profile.name} onRecorded={attendanceRegister.refresh} onClose={()=>{setQr(null);setBadQr(false);setPage('Attendance');attendanceRegister.refresh();}}/>;
  if(qr||badQr)return <div className="loading"><h2>Attendance link unavailable</h2><p>{qr?'Employee account required. Sign out and use the employee account.':'Invalid attendance link. Scan a fresh personal QR.'}</p><button className="primary" onClick={()=>{setQr(null);setBadQr(false);setPage('Attendance');}}>Open register</button><button className="secondary-button" onClick={logout}>Sign out</button></div>;
  const director = profile.role === "director";

  const stats = director
    ? [
        { name: "Total employees", icon: Users },
        { name: "Present today", icon: CalendarCheck },
        { name: "Pending tasks", icon: ClipboardList },
        { name: "Overdue tasks", icon: AlertCircle },
        { name: "Upcoming compliance", icon: CalendarClock },
        { name: "Pending approvals", icon: CheckCircle }
      ]
    : [
        { name: "My pending tasks", icon: ClipboardList },
        { name: "My overdue tasks", icon: AlertCircle },
        { name: "My attendance", icon: CalendarCheck },
        { name: "Upcoming deadlines", icon: CalendarClock }
      ];

  return (
    <div className="app">
      <aside className={menuOpen ? "sidebar open" : "sidebar"}>
        <div className="sidebar-brand">
          <div className="logo">KGV</div>
          <div>
            <strong>KGV Office</strong>
            <small>Management System</small>
          </div>
        </div>

        <div className="nav-heading">WORKSPACE</div>

        <nav>
          {navigation
            .filter(item => !item.management || director)
            .map(({ name, icon: Icon }) => (
              <button
                key={name}
                className={page === name ? "nav active" : "nav"}
                onClick={() => {
                  setPage(name);
                  setTaskFocus("");setActionFocus("");
                  setMenuOpen(false);
                }}
              >
                <Icon size={19} />
                <span>{name}</span>
              </button>
            ))}
        </nav>

        <div className="sidebar-bottom">
          <small>KGV Office v1.0 candidate</small>
          <button className="nav" onClick={logout}>
            <LogOut size={19} /> Sign out
          </button>
        </div>
      </aside>

      <main>
        <header>
          <button
            className="icon-button mobile-menu"
            onClick={() => setMenuOpen(!menuOpen)}
            aria-label="Toggle menu"
          >
            <Menu />
          </button>

          <div>
            <strong>{page}</strong>
            <small>Office workspace</small>
          </div>

          <div className="header-right">
            <button
              className="icon-button"
              onClick={() => setDark(!dark)}
              aria-label="Toggle colour theme"
            >
              {dark ? <Sun /> : <Moon />}
            </button>

            <button
              className="icon-button a5-bell"
              onClick={() => setPage("Notifications")}
              aria-label="Notifications"
            >
              <Bell />{actionData.unread>0&&<span className="a5-count">{actionData.unread>99?"99+":actionData.unread}</span>}
            </button>

            <div className="avatar">
              {profile.name.charAt(0)}
            </div>

            <div className="profile">
              <strong>{profile.name}</strong>
              <small>{director ? "Director" : "Employee"}</small>
            </div>
          </div>
        </header>

        <div className="content">
          <div className="local-banner">
            <ShieldCheck size={19} />
            {cloudBuild ? "Production candidate | Acceptance required" : "Local development mode | No live company data"}
          </div>

          {page === "Dashboard" ? (
            <>
              <h1>{director ? "Management" : "Employee"} Dashboard</h1>
              <p className="muted">
                Welcome, {profile.name}. Your office workspace.
              </p>

              <div className="stats-grid">
                {stats.map(({ name, icon: Icon }) => (
                  <div className="stat-card" key={name}>
                    <div className="stat-icon">
                      <Icon size={23} />
                    </div>
                    <p>{name}</p>
                    <h2>{
    taskRegister.loading || taskRegister.error ? "—" :
    ["Pending tasks", "My pending tasks"].includes(name) ? taskRegister.pending :
    ["Overdue tasks", "My overdue tasks"].includes(name) ? taskRegister.overdueCount :
    ["Upcoming compliance","Upcoming deadlines"].includes(name) ? complianceRegister.data ? complianceRegister.dueSoon.length : "—" : name === "Pending approvals" ? taskRegister.submitted + complianceRegister.reviews.length : name === "Present today" ? attendanceRegister.data?.todayRows.filter(r=>r.checkIn).length ?? "—" : name === "Total employees" ? attendanceRegister.data?.people.filter(p=>p.status==="Active").length ?? "—" : name === "My attendance" ? attendanceRegister.data?.todayRows[0]?.status ?? "—" : "—"
  }</h2>
  <small>{
    ["Pending tasks", "My pending tasks", "Overdue tasks", "My overdue tasks", "Pending approvals"].includes(name)
      ? (name==="Pending approvals"?"Task and compliance reviews":"Task register") : ["Upcoming compliance","Upcoming deadlines"].includes(name) ? "Compliance due within 3 days" : ["Present today","Total employees","My attendance"].includes(name) ? "Attendance register" : "Module not connected yet"
  }</small>
                  </div>
                ))}
              </div>

              <ComplianceSummary register={complianceRegister} onOpen={openCompliance} />
              <AttendanceSummary register={attendanceRegister} role={profile.role} onPage={p=>{setActionFocus("");setPage(p);}} tasks={taskRegister.tasks} onTask={openTask} />
              <ActionCenter role={profile.role} data={actionData} tasks={taskRegister.tasks} now={taskRegister.now} view="dashboard" focus={actionFocus} onTask={openTask} onNotice={openNotice} />
              <section className="panel">
                <h3>Recent activity</h3>
                <p className="muted">
                  Task and attendance activity will appear here
                  once those modules are implemented.
                </p>
              </section>

              <section className="panel">
                <h3>System status</h3>
                <div className="status-row">
                  <ShieldCheck color="#16845b" />
                  Firebase authentication verified
                </div>
                <div className="status-row">
                  <CheckCircle color="#16845b" />
                  Employee profile verified
                </div>
                <div className="status-row">
                  <LockKeyhole />
                  Production deployment disabled
                </div>
              </section>
            </>
          ) : director && page === "Reports" ? (
            <Reports />
          ) : director && page === "Settings" ? (
            <><h1>Settings</h1><section className="panel"><h3>Google automation</h3><p>Configure the private Apps Script bridge. Cloud reminders are disabled until explicitly enabled.</p><p>Only reminder counts, dates and opaque compliance references are sent to the private bridge. Check the private Sheet for delivery history.</p><p>Cloud reminders require a fresh snapshot. Background mobile push is not implemented in this candidate.</p></section></>
          ) : page === "Compliance" ? (
            <CompliancePage register={complianceRegister} role={profile.role} focus={actionFocus} />
          ) : page === "Attendance" || page === "Leave" ? (
            <AttendancePage key={page} register={attendanceRegister} role={profile.role} page={page} focus={actionFocus} />
          ) : page === "Notifications" || (director && page === "Approvals") ? (
            <>
              <ComplianceSummary register={complianceRegister} compact={page==="Notifications"} onOpen={openCompliance}/>
              <ActionCenter key={page} role={profile.role} data={actionData} tasks={taskRegister.tasks} now={taskRegister.now} view={page==="Notifications"?"notifications":"approvals"} focus={actionFocus} onTask={openTask} onNotice={openNotice} />
            </>
          ) : page === "Tasks" ? (
            <TaskManager key={page}
              role={profile.role}
              name={profile.name}
              register={taskRegister}
              actionData={actionData} initialSelected={taskFocus}
            />
          ) : director && page === "Employees" ? (
            <MasterData key="employees" kind="employees" />
          ) : director && page === "Clients" ? (
            <MasterData key="clients" kind="clients" />
          ) : (
            <>
              <h1>{page}</h1>
              <section className="panel placeholder">
                <LockKeyhole size={38} />
                <h3>{page} module</h3>
                <p className="muted">
                  This module will be implemented in an upcoming
                  development phase.
                </p>
              </section>
            </>
          )}

          <footer>KGV Office | Internal Management System</footer>
        </div>
      </main>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
