import {useEffect, useState} from "react";
import {Navigate} from "react-router-dom";
import {useAuth} from "./context/AuthContext";
import {apiRequest} from "./lib/api";
import {displayDate} from "./lib/displayDates";

export const GUIDELINE_ROLES = ["ADMIN", "GM", "MD"];
const SUPPORTED_FILES = ".pdf,.png,.jpg,.jpeg,.docx,.xlsx,.pptx";

export default function GuidelinesWorkspace() {
  const {roles} = useAuth();
  if (!roles.some(role => GUIDELINE_ROLES.includes(role))) {
    return <Navigate to="/dashboard" replace/>;
  }
  return <Guidelines canDelete={roles.includes("MD")}/>;
}

function Guidelines({canDelete}) {
  const [documents, setDocuments] = useState(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [preview, setPreview] = useState(null);
  const [failedUpload, setFailedUpload] = useState(null);

  async function perform(action, operation) {
    setBusy(action);
    setError("");
    setMessage("");
    try {
      await operation();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy("");
    }
  }

  function refresh() {
    return perform("list", async () => setDocuments(await apiRequest("/guidelines")));
  }

  useEffect(() => {
    refresh();
  }, []);

  function upload(event) {
    event.preventDefault();
    if (busy || failedUpload) return;
    const form = event.currentTarget;
    const body = new FormData(form);
    if (body.get("document").size > 10 * 1024 * 1024) {
      setMessage("");
      setError("Guidelines documents must be 10 MB or smaller.");
      return;
    }
    body.set("upload_id", crypto.randomUUID());
    return sendUpload({form, body});
  }

  function sendUpload(attempt) {
    return perform("upload", async () => {
      let uploaded;
      try {
        uploaded = await apiRequest("/guidelines", {method: "POST", body: attempt.body});
      } catch (err) {
        setFailedUpload(attempt);
        throw err;
      }
      setFailedUpload(null);
      setDocuments(previous => previous && [uploaded, ...previous.filter(item => item.id !== uploaded.id)]);
      attempt.form.reset();
      setMessage("Document uploaded.");
      if (!documents) setDocuments(await apiRequest("/guidelines"));
    });
  }

  function view(document) {
    setPreview(null);
    return perform("view", async () => {
      const {url} = await apiRequest(`/guidelines/${document.id}/view`);
      setPreview({url, title: document.title, id: document.id});
    });
  }

  function remove(document) {
    if (!window.confirm(`Delete “${document.title}” from Guidelines?`)) return;
    return perform("delete", async () => {
      await apiRequest(`/guidelines/${document.id}`, {method: "DELETE"});
      setDocuments(previous => previous.filter(item => item.id !== document.id));
      setPreview(previous => previous?.id === document.id ? null : previous);
      setMessage("Document deleted.");
    });
  }

  return (
    <div className="page">
      <header className="page-header"><h1>Guidelines</h1></header>
      {error && <p className="error-banner" role="alert">{error}</p>}
      {message && <p className="success-banner" role="status">{message}</p>}
      <section className="panel">
        <h2>Upload document</h2>
        <form className="schema-form" onSubmit={upload} onChange={() => setFailedUpload(null)}>
          <label>Title <input name="title" required maxLength={180} disabled={!!busy}/></label>
          <label>
            Document
            <input name="document" type="file" accept={SUPPORTED_FILES} required disabled={!!busy}/>
            <small className="muted">PDF, PNG, JPG, DOCX, XLSX or PPTX. Maximum 10 MB.</small>
          </label>
          {failedUpload ? (
            <button type="button" className="primary-button" disabled={!!busy}
              onClick={() => sendUpload(failedUpload)}>
              {busy === "upload" ? "Retrying…" : "Retry Upload"}
            </button>
          ) : (
            <button className="primary-button" disabled={!!busy}>
              {busy === "upload" ? "Uploading…" : "Upload document"}
            </button>
          )}
        </form>
      </section>
      <section className="panel">
        <div className="panel-header">
          <h2>Uploaded guidelines</h2>
          <button type="button" className="secondary-button" onClick={refresh} disabled={!!busy}>Refresh</button>
        </div>
        {preview && (
          <p className="success-banner" role="status">
            <a className="link-button" href={preview.url} target="_blank" rel="noopener noreferrer">
              Open {preview.title}
            </a>
            {" · Link valid for 2 minutes."}
          </p>
        )}
        {documents === null && busy === "list" && <p role="status">Loading documents…</p>}
        {documents?.length === 0 && <p className="empty-state">No guidelines uploaded yet.</p>}
        {documents?.length > 0 && (
          <div className="notification-list">
            {documents.map(document => (
              <article className="notification-card" key={document.id}>
                <div style={{minWidth: 0, overflowWrap: "anywhere"}}>
                  <strong>{document.title}</strong>
                  <p>{document.file_name} · {displayDate(document.uploaded_at)}</p>
                </div>
                <div className="action-strip">
                  <button type="button" className="secondary-button" disabled={!!busy}
                    onClick={() => view(document)} aria-label={`View ${document.title}`}>
                    View
                  </button>
                  {canDelete && (
                    <button type="button" className="secondary-button" disabled={!!busy}
                      onClick={() => remove(document)} aria-label={`Delete ${document.title}`}>
                      Delete
                    </button>
                  )}
                </div>
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
