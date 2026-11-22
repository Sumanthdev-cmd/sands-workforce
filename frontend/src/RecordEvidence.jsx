import { useState } from "react";
import { apiRequest, uploadWithProgress } from "./lib/api";

export const evidenceCategories = {
  "/operations/vendor-issues": "VENDOR_ISSUE_EVIDENCE",
  "/asset-inventory/maintenance": "ASSET_MAINTENANCE_EVIDENCE",
};

const maxFiles = 5;
const maxBytes = 50_000_000;
const formats = {
  pdf: "application/pdf",
  jpg: "image/jpeg",
  jpeg: "image/jpeg",
  png: "image/png",
  webp: "image/webp",
};

export function evidenceContentType(file) {
  const type = formats[file.name.split(".").pop().toLowerCase()];
  if (!type || (file.type && file.type !== "application/octet-stream" && file.type !== type)) {
    throw new Error("Choose a PDF, JPEG, PNG or WebP file.");
  }
  if (!file.size || file.size > maxBytes) throw new Error("Each file must be between 1 byte and 50 MB.");
  return type;
}

export function EvidencePicker({ files, onChange, disabled }) {
  const [error, setError] = useState("");
  function select(event) {
    const selected = Array.from(event.target.files || []);
    event.target.value = "";
    try {
      if (files.length + selected.length > maxFiles) throw new Error("Attach up to five files.");
      selected.forEach(evidenceContentType);
      onChange([...files, ...selected]);
      setError("");
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div>
      <label className="file-drop">
        Evidence attachments (optional)
        <input type="file" accept=".pdf,.jpg,.jpeg,.png,.webp" multiple disabled={disabled} onChange={select} />
        <span>PDF, JPEG, PNG or WebP. Up to 5 files, 50 MB each.</span>
      </label>
      {error && <p className="error-banner" role="alert">{error}</p>}
      {files.length > 0 && (
        <ul>{files.map((file, index) => (
          <li key={index}>
            {file.name}{" "}
            <button type="button" className="secondary-button" disabled={disabled}
              onClick={() => onChange(files.filter((_, i) => i !== index))}>
              Remove
            </button>
          </li>
        ))}</ul>
      )}
    </div>
  );
}

export async function uploadRecordEvidence(file, category) {
  const contentType = evidenceContentType(file);
  const prepared = await apiRequest("/documents/presign-upload", {
    method: "POST",
    body: {
      owner_type: "GENERAL",
      category,
      title: `Evidence - ${file.name}`.slice(0, 200),
      file_name: file.name,
      content_type: contentType,
      file_size: file.size,
      is_confidential: true,
    },
  });
  const etag = await uploadWithProgress(prepared.upload_url, file, contentType);
  await apiRequest(`/documents/${prepared.document_id}/complete`, {
    method: "POST",
    body: { etag: etag?.replaceAll('"', "") || null },
  });
  return `/documents/${prepared.document_id}/download-url`;
}

const documentPath = /^\/documents\/[0-9a-f-]{36}\/download-url$/i;

export function RecordEvidence({ urls }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  if (!Array.isArray(urls) || !urls.length) return "—";

  async function download(path) {
    setError("");
    setBusy(true);
    try {
      const { download_url } = await apiRequest(path);
      window.location.assign(download_url);
    } catch (err) {
      setError(err.message || "Unable to download evidence.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      {urls.map((url, index) => (
        <div key={index}>{documentPath.test(url) ? (
          <button type="button" className="secondary-button" disabled={busy} onClick={() => download(url)}>
            Download file {index + 1}
          </button>
        ) : /^https?:\/\//i.test(url) ? (
          <a href={url} target="_blank" rel="noopener noreferrer">Evidence link {index + 1}</a>
        ) : <span>{url}</span>}</div>
      ))}
      {error && <p role="alert">{error}</p>}
    </div>
  );
}
