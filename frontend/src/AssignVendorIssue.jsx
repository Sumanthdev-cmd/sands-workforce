import { useEffect, useId, useRef, useState } from "react";
import { apiRequest } from "./lib/api";

function SearchPicker({ label, placeholder, options, value, onChange, disabled }) {
  const searchId = useId();
  const [query, setQuery] = useState("");
  const words = query.toLowerCase().trim().split(/\s+/);
  const matches = options.filter((option) =>
    option.id === value || words.every((word) => option.search.includes(word))
  );

  return (
    <div>
      <label htmlFor={searchId}>Search {label.toLowerCase()}</label>
      <input id={searchId} type="search" placeholder={placeholder}
        value={query} disabled={disabled} onChange={(event) => setQuery(event.target.value)} />
      <label>
        {label} *
        <select required value={value} disabled={disabled} onChange={(event) => onChange(event.target.value)}>
          <option value="">{matches.length ? "Choose from the list" : "No matches"}</option>
          {matches.map((option) => <option key={option.id} value={option.id}>{option.label}</option>)}
        </select>
      </label>
    </div>
  );
}

async function loadEmployees(signal) {
  const options = [];
  const seen = new Set();
  const limit = 200;
  for (let offset = 0; ; offset += limit) {
    if (signal.aborted) return options;
    const page = await apiRequest(`/employees?offset=${offset}&limit=${limit}`);
    let newEmployees = 0;
    for (const employee of page) {
      if (!employee.user_id || seen.has(employee.user_id)) continue;
      seen.add(employee.user_id);
      newEmployees++;
      if (!employee.user_is_active || employee.employment_status !== "ACTIVE") continue;
      const name = employee.full_name || [employee.first_name, employee.last_name].filter(Boolean).join(" ");
      const label = [name, employee.employee_code].filter(Boolean).join(" — ");
      options.push({ id: employee.user_id, label, search: label.toLowerCase() });
    }
    if (page.length < limit) return options;
    if (!newEmployees) throw new Error("Employee pagination did not advance.");
  }
}

export default function AssignVendorIssue({ onSuccess }) {
  const [issues, setIssues] = useState([]);
  const [employees, setEmployees] = useState([]);
  const [issueId, setIssueId] = useState("");
  const [assigneeId, setAssigneeId] = useState("");
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [attempt, setAttempt] = useState(0);
  const [saving, setSaving] = useState(false);
  const submitLock = useRef(false);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    setLoading(true);
    setError("");
    Promise.all([
      apiRequest("/operations/vendor-issues/pending"),
      loadEmployees(signal),
    ]).then(([records, people]) => {
      if (signal.aborted) return;
      setIssues(records.map((record) => {
        const code = record.issue_number || record.reference_number || record.code || "";
        const label = [record.title, code, record.created_at?.slice(0, 10), record.status]
          .filter(Boolean).join(" — ");
        return { id: record.id, label, search: `${label} ${record.id}`.toLowerCase() };
      }));
      setEmployees(people);
    }).catch((err) => {
      if (!signal.aborted) setError(err.message || "Unable to load assignment options.");
    }).finally(() => {
      if (!signal.aborted) setLoading(false);
    });
    return () => controller.abort();
  }, [attempt]);

  async function submit(event) {
    event.preventDefault();
    if (submitLock.current || !issueId || !assigneeId) return;
    submitLock.current = true;
    setSaving(true);
    setError("");
    try {
      const result = await apiRequest(`/operations/vendor-issues/${encodeURIComponent(issueId)}/assign`, {
        method: "POST",
        body: { assigned_to_user_id: assigneeId, note: note.trim() || null },
      });
      window.dispatchEvent(new Event("action-alerts:refresh"));
      onSuccess?.(result);
    } catch (err) {
      setError(err.message || "Unable to assign this issue.");
    } finally {
      submitLock.current = false;
      setSaving(false);
    }
  }

  if (loading) return <p role="status">Loading pending issues and active employees…</p>;
  if (!issues.length || !employees.length) {
    return <div>
      <p role={error ? "alert" : "status"}>{error || (!issues.length ? "No pending vendor issues." : "No active employees found.")}</p>
      <button type="button" className="secondary-button" onClick={() => setAttempt((value) => value + 1)}>Reload options</button>
    </div>;
  }

  return (
    <form className="schema-form" onSubmit={submit}>
      {error && <div className="error-banner" role="alert">{error}</div>}
      <SearchPicker label="Issue" placeholder="Search by title or reference"
        options={issues} value={issueId} onChange={setIssueId} disabled={saving} />
      <SearchPicker label="Assign to" placeholder="Search by name or employee code"
        options={employees} value={assigneeId} onChange={setAssigneeId} disabled={saving} />
      <label>Note<textarea value={note} onChange={(event) => setNote(event.target.value)}
        maxLength={5000} disabled={saving} /></label>
      <button className="primary-button" disabled={saving || !issueId || !assigneeId}>
        {saving ? "Assigning…" : "Assign issue"}
      </button>
    </form>
  );
}
