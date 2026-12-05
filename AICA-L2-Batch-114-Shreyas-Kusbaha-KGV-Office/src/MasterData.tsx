import { useEffect, useState } from "react";
import type { FormEvent } from "react";

import {
  collection,
  doc,
  onSnapshot,
  orderBy,
  query,
  saveMaster,
  changeMasterStatus
} from "./cloud-data";

import {
  Plus,
  Search,
  Pencil,
  X,
  Users,
  Building2,
  Archive
} from "lucide-react";

import { auth, db, cloudBuild } from "./firebase";

type Kind = "employees" | "clients";

type Fields = Record<string, string>;

type RecordItem = Fields & {
  id: string;
  name: string;
  status: string;
};

type Field = {
  key: string;
  label: string;
  type?: string;
  required?: boolean;
  options?: string[];
};

const employeeFields: Field[] = [
  { key: "name", label: "Employee name", required: true },
  { key: "designation", label: "Designation", required: true },
  {
    key: "department",
    label: "Department",
    options: [
      "Accounts",
      "Audit",
      "Taxation",
      "Finance",
      "Consulting",
      "Administration",
      "Other"
    ]
  },
  {
    key: "email",
    label: "Email address",
    type: "email",
    required: true
  },
  { key: "phone", label: "Mobile number", type: "tel" },
  { key: "joiningDate", label: "Joining date", type: "date" }
];

const clientFields: Field[] = [
  { key: "name", label: "Legal name", required: true },
  { key: "tradeName", label: "Trade name" },
  {
    key: "entityType",
    label: "Entity type",
    required: true,
    options: [
      "Private Limited Company",
      "Public Limited Company",
      "LLP",
      "Partnership",
      "Proprietorship",
      "Individual",
      "Trust",
      "Other"
    ]
  },
  { key: "contactPerson", label: "Contact person" },
  { key: "email", label: "Email address", type: "email" },
  { key: "phone", label: "Mobile number", type: "tel" },
  { key: "services", label: "Services provided" }
];

function makeBlank(fields: Field[]): Fields {
  return Object.fromEntries(
    fields.map(field => [field.key, ""])
  );
}

export function MasterData({ kind }: { kind: Kind }) {
  const isEmployee = kind === "employees";
  const singular = isEmployee ? "Employee" : "Client";
  const fields = isEmployee ? employeeFields : clientFields;

  const [records, setRecords] = useState<RecordItem[]>([]);
  const [form, setForm] = useState<Fields>(() => makeBlank(fields));
  const [editing, setEditing] = useState<string | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState("All");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    return onSnapshot(
      query(collection(db, kind), orderBy("name")),
      snapshot => {
        setRecords(
          snapshot.docs.map(item => {
            const data = item.data();

            return {
              ...Object.fromEntries(
                Object.entries(data).filter(
                  ([, value]) => typeof value === "string"
                )
              ),
              id: item.id,
              name: String(data.name ?? ""),
              status: String(data.status ?? "")
            };
          })
        );

        setLoading(false);
      },
      () => {
        setError("Unable to access this register.");
        setLoading(false);
      }
    );
  }, [kind]);

  const filtered = records.filter(record => {
    const matchesSearch = Object.values(record)
      .join(" ")
      .toLowerCase()
      .includes(search.toLowerCase().trim());

    return matchesSearch &&
      (filter === "All" || record.status === filter);
  });

  function openNew() {
    setEditing(null);
    setForm(makeBlank(fields));
    setError("");
    setMessage("");
    setShowForm(true);
  }

  function openEdit(record: RecordItem) {
    setEditing(record.id);
    setForm(
      Object.fromEntries(
        fields.map(field => [
          field.key,
          record[field.key] ?? ""
        ])
      )
    );
    setError("");
    setMessage("");
    setShowForm(true);
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    const user = auth.currentUser;
    if (!user) return;

    setBusy(true);
    setError("");

    try {
      const clean = Object.fromEntries(
        fields.map(field => [
          field.key,
          (form[field.key] ?? "").trim()
        ])
      );

      if (fields.some(field => field.required && !clean[field.key])) {
        throw new Error("Complete all required fields.");
      }

      await saveMaster(kind, editing, clean);

      setMessage(`${singular} saved successfully.`);
      setShowForm(false);
      setEditing(null);

    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to save."
      );
    } finally {
      setBusy(false);
    }
  }

  async function changeStatus(record: RecordItem) {
    const user = auth.currentUser;
    if (!user) return;

    const newStatus =
      record.status === "Active" ? "Inactive" : "Active";

    if (!window.confirm(
      `Mark ${record.name} as ${newStatus.toLowerCase()}?`
    )) return;

    setBusy(true);
    setError("");
    setMessage("");

    try {
      await changeMasterStatus(kind, record.id, newStatus);

      setMessage(`${singular} status updated.`);
    } catch {
      setError("Unable to update status.");
    } finally {
      setBusy(false);
    }
  }

  async function linkLogin(record:RecordItem) {
    if (!cloudBuild || !auth.currentUser || !window.confirm(`Link ${record.email} to ${record.name}? Create their Firebase login first.`)) return;
    setBusy(true);setError("");setMessage("");
    try {
      const token=await auth.currentUser.getIdToken();
      const response=await fetch("/api/accounts/link",{method:"POST",headers:{"Content-Type":"application/json",Authorization:"Bearer "+token},body:JSON.stringify({employeeId:record.id})});
      const data=await response.json();
      if(!response.ok||data.linked!==true)throw new Error(data.error||"Unable to link account.");
      setMessage("Login linked. The employee must sign in again.");
      window.dispatchEvent(new Event("kgv-data-refresh"));
    } catch(e) {setError(e instanceof Error?e.message:"Unable to link account.");}
    finally{setBusy(false);}
  }

  const Icon = isEmployee ? Users : Building2;

  return (
    <section>
      <div className="master-heading">
        <div>
          <h1>{singular} Master</h1>
          <p className="muted">
            Manage your {kind} and historical records.
          </p>
        </div>

        <button className="action-button" onClick={openNew}>
          <Plus size={18} /> Add {singular}
        </button>
      </div>

      <div className="master-stats">
        <div className="stat-card">
          <Icon size={24} />
          <p>Total {kind}</p>
          <h2>{records.length}</h2>
        </div>

        <div className="stat-card">
          <p>Active</p>
          <h2>{records.filter(r => r.status === "Active").length}</h2>
        </div>

        <div className="stat-card">
          <p>Inactive</p>
          <h2>{records.filter(r => r.status === "Inactive").length}</h2>
        </div>
      </div>

      {isEmployee && (
        <div className="notice-box">
          {cloudBuild ? "Create email/password logins in Firebase, then link them here by matching email. Inactive employees cannot use the office APIs; a new sign-in is required after reactivation." : "Employee records and login accounts are separate. Local testing uses synthetic logins."}
        </div>
      )}

      {message && <div className="success-box">{message}</div>}
      {error && <div className="error">{error}</div>}

      {showForm && (
        <section className="panel master-form">
          <div className="master-heading">
            <h3>
              {editing ? "Edit" : "Add new"} {singular}
            </h3>
            <button
              className="icon-button"
              onClick={() => setShowForm(false)}
              aria-label="Close form"
              disabled={busy}
            >
              <X />
            </button>
          </div>

          <form onSubmit={save}>
            <div className="form-grid">
              {fields.map(field => (
                <div key={field.key}>
                  <label htmlFor={field.key}>
                    {field.label}{field.required ? " *" : ""}
                  </label>

                  {field.options ? (
                    <select
                      id={field.key}
                      value={form[field.key]}
                      required={field.required}
                      onChange={e => setForm(old => ({
                        ...old,
                        [field.key]: e.target.value
                      }))}
                    >
                      <option value="">Select</option>
                      {field.options.map(option => (
                        <option key={option}>{option}</option>
                      ))}
                    </select>
                  ) : (
                    <input
                      id={field.key}
                      type={field.type ?? "text"}
                      value={form[field.key]}
                      required={field.required}
                      maxLength={field.key === "services" ? 500 : 160}
                      onChange={e => setForm(old => ({
                        ...old,
                        [field.key]: e.target.value
                      }))}
                    />
                  )}
                </div>
              ))}
            </div>

            <div className="form-actions">
              <button
                type="button"
                className="secondary-button"
                disabled={busy}
                onClick={() => setShowForm(false)}
              >
                Cancel
              </button>
              <button className="action-button" disabled={busy}>
                {busy ? "Saving..." : `Save ${singular}`}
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
              aria-label={`Search ${kind}`}
              placeholder={`Search ${kind}...`}
              value={search}
              onChange={e => setSearch(e.target.value)}
            />
          </div>

          <select
            aria-label="Filter by status"
            value={filter}
            onChange={e => setFilter(e.target.value)}
          >
            <option>All</option>
            <option>Active</option>
            <option>Inactive</option>
          </select>
        </div>

        <div className="table-scroll">
          <table className="register-table">
            <thead>
              <tr>
                <th>ID</th>
                <th>Name</th>
                <th>{isEmployee ? "Designation" : "Entity type"}</th>
                <th>Email</th>
                <th>Phone</th>
                <th>Status</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map(record => (
                <tr key={record.id}>
                  <td
                    className="record-id"
                    title={record.id}
                  >
                    {isEmployee ? "EMP-" : "CL-"}
                    {record.id.slice(0, 8).toUpperCase()}
                  </td>

                  <td>
                    <strong>{record.name}</strong>
                  </td>

                  <td>
                    {record[isEmployee ? "designation" : "entityType"]}
                  </td>

                  <td>{record.email || "—"}</td>
                  <td>{record.phone || "—"}</td>

                  <td>
                    <span className={`status-pill ${
                      record.status === "Active" ? "green" : "grey"
                    }`}>
                      {record.status}
                    </span>
                  </td>

                  <td>
                    <div className="table-actions">
                      {cloudBuild && isEmployee && record.status==="Active" && !record.accountUid && <button className="secondary-button" disabled={busy} onClick={()=>linkLogin(record)}>Link login</button>}
                      <button
                        className="icon-button"
                        title="Edit"
                        aria-label={`Edit ${record.name}`}
                        onClick={() => openEdit(record)}
                        disabled={busy}
                      >
                        <Pencil size={17} />
                      </button>

                      <button
                        className="icon-button"
                        title="Change status"
                        aria-label={`Change status of ${record.name}`}
                        onClick={() => changeStatus(record)}
                        disabled={busy}
                      >
                        <Archive size={17} />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {loading ? (
          <div className="empty-state">Loading register...</div>
        ) : filtered.length === 0 ? (
          <div className="empty-state">
            <Icon size={36} />
            <h3>No matching records</h3>
            <p>Add your first {cloudBuild?"": "test "}{singular.toLowerCase()}.</p>
          </div>
        ) : null}

        <small>{filtered.length} record(s) displayed</small>
      </section>
    </section>
  );
}
