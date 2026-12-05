import { useEffect, useState } from "react";
import type { FormEvent } from "react";

import {
  collection, doc, query, where,
  onSnapshot, orderBy,
  Timestamp
} from "./cloud-data";

import {
  Plus, Search, ClipboardList,
  Clock, AlertCircle, CheckCircle,
  X, History
} from "lucide-react";

import { auth, db } from "./firebase";
import { phase5aApi, TaskDependencies } from "./Phase5A";
import type { ActionData } from "./Phase5A";

type Role = "director" | "employee";

type Master = {
  id: string;
  name: string;
  status: string;
  accountUid?: string;
};

type Task = {
  id: string;
  title: string;
  description: string;
  employeeId: string;
  employeeName: string;
  assigneeUid: string;
  clientId: string;
  clientName: string;
  priority: string;
  complexity: string;
  status: string;
  createdBy: string;
  createdByName: string;
  createdAt: Timestamp | null;
  updatedAt: Timestamp | null;
  dueAt: Timestamp;
  originalDueAt: Timestamp;
  revision: number;
  reviewSince?: Timestamp | null;
};

type TaskEvent = {
  id: string;
  action: string;
  fromStatus: string;
  toStatus: string;
  actorName: string;
  actorUid: string;
  note: string;
  at: Timestamp | null;
  revision: number;
  employeeId: string;
  employeeName: string;
  dueAt: Timestamp;
};

const CLOSED = ["Completed", "Cancelled"];

const ACTIONS: Record<string, string> = {
  acknowledge: "Acknowledge task",
  start: "Start / resume work",
  wait: "Await information",
  submit: "Submit for review",
  approve: "Approve and complete",
  rework: "Return for rework",
  extend: "Change deadline",
  reassign: "Reassign employee",
  comment: "Add comment",
  cancel: "Cancel assignment",
  info_request: "Information requested",
  info_provide: "Information received",
  info_resolve: "Information accepted",
  info_reopen: "Information request reopened",
  info_cancel: "Information request cancelled",
  transfer_request: "Transfer requested",
  transfer_approve: "Transfer approved",
  transfer_reject: "Transfer rejected"
};

function fmt(value: Timestamp | null | undefined) {
  if (!value) return "Pending";
  return new Intl.DateTimeFormat("en-IN", {
    timeZone: "Asia/Kolkata",
    dateStyle: "medium",
    timeStyle: "short"
  }).format(value.toDate());
}

function defaultDeadline() {
  const tomorrow = new Date(Date.now() + 86400000);
  const date = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Kolkata",
    year: "numeric",
    month: "2-digit",
    day: "2-digit"
  }).format(tomorrow);

  return `${date}T17:00`;
}

function deadline(value: string) {
  const date = new Date(`${value}:00+05:30`);

  if (!Number.isFinite(date.getTime()) || date.getTime() <= Date.now()) {
    throw new Error("Choose a valid future deadline.");
  }

  return Timestamp.fromDate(date);
}

function duration(ms: number) {
  const minutes = Math.max(0, Math.floor(ms / 60000));
  const days = Math.floor(minutes / 1440);
  const hours = Math.floor((minutes % 1440) / 60);
  return `${days}d ${hours}h ${minutes % 60}m`;
}

export function useTaskRegister(role?: Role) {
  const [tasks, setTasks] = useState<Task[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [now, setNow] = useState(Date.now());

  useEffect(() => {
    const timer = window.setInterval(
      () => setNow(Date.now()), 60000
    );
    return () => window.clearInterval(timer);
  }, []);

  const uid = auth.currentUser?.uid;

  useEffect(() => {
    setTasks([]);
    setError("");

    if (!role || !uid) {
      setLoading(false);
      return;
    }

    setLoading(true);

    const reference = role === "director"
      ? collection(db, "tasks")
      : query(
          collection(db, "tasks"),
          where("assigneeUid", "==", uid)
        );

    return onSnapshot(reference, snapshot => {
      const rows = snapshot.docs.map(item => ({
        ...item.data(),
        id: item.id
      } as Task));

      rows.sort((a, b) =>
        (b.createdAt?.toMillis() ?? 0) -
        (a.createdAt?.toMillis() ?? 0)
      );

      setTasks(rows);
      setLoading(false);
    }, err => {
      setTasks([]);
      setError(err.message);
      setLoading(false);
    });
  }, [role, uid]);

  function overdue(task: Task) {
    return !CLOSED.includes(task.status) &&
      task.dueAt.toMillis() < now;
  }

  return {
    tasks,
    loading,
    error,
    now,
    overdue,
    pending: tasks.filter(t =>
      !CLOSED.includes(t.status)).length,
    overdueCount: tasks.filter(overdue).length,
    submitted: tasks.filter(t =>
      t.status === "Submitted").length
  };
}

function availableActions(task: Task, role: Role) {
  if (CLOSED.includes(task.status)) return [];

  const actions: string[] = [];

  if (role === "employee") {
    if (task.status === "Assigned") actions.push("acknowledge");

    if (["Acknowledged", "Awaiting information", "Ready to resume", "Rework"]
        .includes(task.status)) actions.push("start");

    if (task.status === "In progress") {
      actions.push("submit");
    }
  }

  if (role === "director") {
    if (task.status === "Submitted") {
      actions.push("approve", "rework");
    }

    actions.push("extend");

    if (task.status !== "Submitted") actions.push("reassign");

    actions.push("cancel");
  }

  actions.push("comment");
  return actions;
}

function nextStatus(action: string, old: string) {
  const statuses: Record<string, string> = {
    acknowledge: "Acknowledged",
    start: "In progress",
    wait: "Awaiting information",
    submit: "Submitted",
    approve: "Completed",
    rework: "Rework",
    reassign: "Assigned",
    cancel: "Cancelled"
  };

  return statuses[action] ?? old;
}

type Register = ReturnType<typeof useTaskRegister>;

export function TaskManager({
  role, name, register, actionData, initialSelected
}: {
  role: Role;
  name: string;
  register: Register;
  actionData: ActionData;
  initialSelected?: string;
}) {
  const director = role === "director";

  const [employees, setEmployees] = useState<Master[]>([]);
  const [clients, setClients] = useState<Master[]>([]);
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState("All");
  const [showNew, setShowNew] = useState(false);
  const [selected, setSelected] = useState(initialSelected || "");
  useEffect(() => { if(initialSelected) setSelected(initialSelected); }, [initialSelected]);
  const [events, setEvents] = useState<TaskEvent[]>([]);

  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [employeeId, setEmployeeId] = useState("");
  const [clientId, setClientId] = useState("");
  const [priority, setPriority] = useState("Normal");
  const [complexity, setComplexity] = useState("Moderate");
  const [due, setDue] = useState(defaultDeadline);

  const [action, setAction] = useState("");
  const [note, setNote] = useState("");
  const [newDue, setNewDue] = useState(defaultDeadline);
  const [newEmployee, setNewEmployee] = useState("");

  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    if (!director) return;

    const watch = (
      kind: string,
      setter: (value: Master[]) => void
    ) => onSnapshot(
      query(collection(db, kind), orderBy("name")),
      snapshot => setter(snapshot.docs.map(d => ({
        ...d.data(),
        id: d.id
      } as Master))),
      err => setError(err.message)
    );

    const a = watch("employees", setEmployees);
    const b = watch("clients", setClients);

    return () => { a(); b(); };
  }, [director]);

  const task = register.tasks.find(t => t.id === selected);

  useEffect(() => {
    setEvents([]);
    setAction("");
    setNote("");

    if (!selected) return;

    return onSnapshot(
      query(
        collection(db, "tasks", selected, "events"),
        orderBy("revision")
      ),
      snapshot => setEvents(snapshot.docs.map(d => ({
        ...d.data(),
        id: d.id
      } as TaskEvent))),
      err => setError(err.message)
    );
  }, [selected]);

  const activeEmployees = employees.filter(
    e => e.status === "Active" && Boolean(e.accountUid) && actionData.people.some(p => p.employeeId === e.id)
  );

  const activeClients = clients.filter(
    c => c.status === "Active"
  );

  const rows = register.tasks.filter(t => {
    const match = [
      t.title, t.employeeName, t.clientName,
      t.description, t.status, t.priority
    ].join(" ").toLowerCase().includes(search.toLowerCase());

    return match &&
      (filter === "All" ||
       (filter === "Overdue"
          ? register.overdue(t)
          : t.status === filter));
  });

  async function createTask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();setBusy(true);setError("");setMessage("");
    try { const result=await phase5aApi<{id:string}>("task/create",{title,description,employeeId,clientId,priority,complexity,due});setShowNew(false);setTitle("");setDescription("");setSelected(result.id);setMessage("Task assigned successfully."); }
    catch(e){setError((e as Error).message);}finally{setBusy(false);}
  }
  async function updateTask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();if(!task||!action)return;
    if(action==="cancel"&&!window.confirm("Cancel this assignment?"))return;
    setBusy(true);setError("");setMessage("");
    try {await phase5aApi("task/action",{taskId:task.id,action,note,due:newDue,employeeId:newEmployee});setAction("");setNote("");setMessage("Task updated successfully.");}
    catch(e){setError((e as Error).message);}finally{setBusy(false);}
  }

  const timings: Record<string, number> = {};

  events.forEach((item, index) => {
    if (!item.at || CLOSED.includes(item.toStatus)) return;

    const end = events[index + 1]?.at?.toMillis() ??
      register.now;

    timings[item.toStatus] =
      (timings[item.toStatus] ?? 0) +
      Math.max(0, end - item.at.toMillis());
  });

  return (
    <section>
      <div className="master-heading">
        <div>
          <h1>{director ? "Task Management" : "My Tasks"}</h1>
          <p className="muted">
            Allocate, track and review assignments.
          </p>
        </div>

        {director && (
          <button
            className="action-button"
            onClick={() => {
              setShowNew(true);
              setError("");
              setMessage("");
            }}
          >
            <Plus size={18} /> New task
          </button>
        )}
      </div>

      <div className="master-stats">
        <div className="stat-card">
          <ClipboardList size={22} />
          <p>Pending tasks</p>
          <h2>{register.pending}</h2>
        </div>
        <div className="stat-card">
          <AlertCircle size={22} color="#ba4545" />
          <p>Overdue tasks</p>
          <h2>{register.overdueCount}</h2>
        </div>
        <div className="stat-card">
          <CheckCircle size={22} />
          <p>Awaiting approval</p>
          <h2>{register.submitted}</h2>
        </div>
      </div>

      {message && <div className="success-box">{message}</div>}

      {(error || register.error) && (
        <div className="error">{error || register.error}</div>
      )}

      {showNew && director && (
        <section className="panel">
          <div className="master-heading">
            <h3>Allocate new task</h3>
            <button
              className="icon-button"
              disabled={busy}
              onClick={() => setShowNew(false)}
              aria-label="Close new task form"
            ><X /></button>
          </div>

          <form onSubmit={createTask}>
            <label>Task title *</label>
            <input
              required
              maxLength={180}
              value={title}
              onChange={e => setTitle(e.target.value)}
              placeholder="Example: Prepare CMA data"
            />

            <label>Work instructions</label>
            <textarea
              value={description}
              onChange={e => setDescription(e.target.value)}
              rows={4}
              maxLength={4000}
            />

            <div className="form-grid">
              <div>
                <label>Assign to *</label>
                <select required value={employeeId}
                  onChange={e => setEmployeeId(e.target.value)}>
                  <option value="">Select employee</option>
                  {activeEmployees.map(e => (
                    <option key={e.id} value={e.id}>
                      {e.name}{e.accountUid ? "" : " (no login linked)"}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label>Client</label>
                <select value={clientId}
                  onChange={e => setClientId(e.target.value)}>
                  <option value="">Internal office work</option>
                  {activeClients.map(c => (
                    <option key={c.id} value={c.id}>{c.name}</option>
                  ))}
                </select>
              </div>

              <div>
                <label>Priority</label>
                <select value={priority}
                  onChange={e => setPriority(e.target.value)}>
                  {["Low", "Normal", "High", "Urgent"].map(p =>
                    <option key={p}>{p}</option>
                  )}
                </select>
              </div>

              <div>
                <label>Complexity</label>
                <select value={complexity}
                  onChange={e => setComplexity(e.target.value)}>
                  {["Simple", "Moderate", "Complex"].map(p =>
                    <option key={p}>{p}</option>
                  )}
                </select>
              </div>

              <div>
                <label>Deadline (Indian Standard Time) *</label>
                <input type="datetime-local" required
                  value={due}
                  onChange={e => setDue(e.target.value)} />
              </div>
            </div>

            <div className="form-actions">
              <button type="button"
                className="secondary-button"
                onClick={() => setShowNew(false)}>
                Cancel
              </button>
              <button className="action-button" disabled={busy}>
                {busy ? "Saving..." : "Assign task"}
              </button>
            </div>
          </form>
        </section>
      )}

      <section className="panel">
        <div className="master-toolbar">
          <div className="search-wrap">
            <Search size={18} />
            <input
              placeholder="Search tasks, clients or employees..."
              value={search}
              onChange={e => setSearch(e.target.value)}
            />
          </div>

          <select value={filter}
            onChange={e => setFilter(e.target.value)}>
            {[
              "All", "Assigned", "Acknowledged",
              "In progress", "Awaiting information", "Ready to resume",
              "Submitted", "Rework", "Completed",
              "Cancelled", "Overdue"
            ].map(s => <option key={s}>{s}</option>)}
          </select>
        </div>

        <div className="table-scroll">
          <table className="register-table">
            <thead>
              <tr>
                <th>Task</th><th>Employee</th><th>Client</th>
                <th>Deadline</th><th>Priority</th>
                <th>Status</th><th>Action</th>
              </tr>
            </thead>
            <tbody>
              {rows.map(t => (
                <tr key={t.id}>
                  <td>
                    <strong>{t.title}</strong><br />
                    <small>TASK-{t.id.slice(0, 8).toUpperCase()}</small>
                  </td>
                  <td>{t.employeeName}</td>
                  <td>{t.clientName}</td>
                  <td>{fmt(t.dueAt)}</td>
                  <td>{t.priority}</td>
                  <td>
                    <span className="status-pill grey">{t.status}</span>
                    {register.overdue(t) &&
                      <div className="overdue-text">Overdue</div>}
                  </td>
                  <td>
                    <button className="secondary-button"
                      onClick={() => {
                        setSelected(t.id);
                        setError("");
                        setMessage("");
                      }}>
                      View
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {register.loading ? (
          <div className="empty-state">Loading tasks...</div>
        ) : rows.length === 0 ? (
          <div className="empty-state">
            <ClipboardList size={36} />
            <h3>No matching assignments</h3>
          </div>
        ) : null}
      </section>

      {task && (
        <section className="panel">
          <div className="master-heading">
            <div>
              <h3>{task.title}</h3>
              <small>TASK-{task.id.slice(0, 8).toUpperCase()}</small>
            </div>
            <button className="icon-button"
              aria-label="Close task details"
              onClick={() => setSelected("")}>
              <X />
            </button>
          </div>

          <p className="task-description">
            {task.description || "No additional instructions."}
          </p>

          <div className="task-detail-grid">
            <div><small>Employee</small><strong>{task.employeeName}</strong></div>
            <div><small>Client</small><strong>{task.clientName}</strong></div>
            <div><small>Assigned by</small><strong>{task.createdByName}</strong></div>
            <div><small>Assigned on</small><strong>{fmt(task.createdAt)}</strong></div>
            <div><small>Original deadline</small><strong>{fmt(task.originalDueAt)}</strong></div>
            <div><small>Current deadline</small><strong>{fmt(task.dueAt)}</strong></div>
            <div><small>Status</small><strong>{task.status}</strong></div>
            <div><small>Priority / Complexity</small><strong>{task.priority} / {task.complexity}</strong></div>
          </div>

          {!task.assigneeUid && director && (
            <div className="notice-box">
              This employee record has no linked login account.
              This older assignment must be reassigned to an active, linked employee before that employee can access it.
            </div>
          )}

          {availableActions(task, role).length > 0 && (
            <form onSubmit={updateTask} className="task-action-form">
              <h3>Update assignment</h3>

              <label>Action</label>
              <select required value={action}
                onChange={e => setAction(e.target.value)}>
                <option value="">Select action</option>
                {availableActions(task, role).map(a => (
                  <option key={a} value={a}>{ACTIONS[a]}</option>
                ))}
              </select>

              {action === "extend" && (
                <>
                  <label>New deadline (IST)</label>
                  <input required type="datetime-local"
                    value={newDue}
                    onChange={e => setNewDue(e.target.value)} />
                </>
              )}

              {action === "reassign" && (
                <>
                  <label>New employee</label>
                  <select required value={newEmployee}
                    onChange={e => setNewEmployee(e.target.value)}>
                    <option value="">Select employee</option>
                    {activeEmployees.filter(e =>
                      e.id !== task.employeeId
                    ).map(e => (
                      <option key={e.id} value={e.id}>{e.name}</option>
                    ))}
                  </select>
                </>
              )}

              <label>Comment / reason</label>
              <textarea rows={3} maxLength={2000}
                value={note}
                onChange={e => setNote(e.target.value)}
                required={[
                  "wait", "rework", "extend",
                  "reassign", "comment", "cancel"
                ].includes(action)}
              />

              <div className="form-actions">
                <button className="action-button"
                  disabled={busy || !action}>
                  {busy ? "Updating..." : "Confirm action"}
                </button>
              </div>
            </form>
          )}

          <TaskDependencies key={task.id} task={task} role={role} data={actionData} now={register.now} />

          <div className="task-history">
            <h3><Clock size={18} /> Time analysis</h3>

            {task.createdAt && (
              <p>
                Total elapsed time: <strong>{
                  duration(
                    (CLOSED.includes(task.status)
                      ? task.updatedAt?.toMillis() ?? register.now
                      : register.now) -
                    task.createdAt.toMillis()
                  )
                }</strong>
              </p>
            )}

            <div className="task-detail-grid">
              {Object.entries(timings).map(([label, value]) => (
                <div key={label}>
                  <small>{label === "Submitted" ? "Management review" : label}</small>
                  <strong>{duration(value)}</strong>
                </div>
              ))}
            </div>

            <small>
              Calendar elapsed time by status, including non-working
              hours. Actual working hours will be calculated after
              attendance and office schedules are integrated.
            </small>

            <h3 className="history-title">
              <History size={18} /> Complete task history
            </h3>

            {events.map(e => (
              <div className="history-entry" key={e.id}>
                <strong>{ACTIONS[e.action] ?? "Task assigned"}</strong>
                <small>{e.actorName} · {fmt(e.at)}</small>
                <p>{e.fromStatus || "New"} → {e.toStatus}</p>
                <small>Employee: {e.employeeName} · Due: {fmt(e.dueAt)}</small>
                {e.note && <p className="task-description">{e.note}</p>}
              </div>
            ))}
          </div>
        </section>
      )}
    </section>
  );
}
