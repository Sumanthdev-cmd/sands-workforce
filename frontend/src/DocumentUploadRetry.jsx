import {useEffect,useRef,useState} from "react";
import {apiRequest,uploadWithProgress} from "./lib/api";

export const isUploadPending = document => ["UPLOAD_PENDING","UPLOAD_FAILED","FAILED"].includes(document.status);

export function DocumentReadyActions({document}){
  const [link,setLink]=useState(null);
  const [error,setError]=useState("");
  const [busy,setBusy]=useState(false);
  async function prepare(mode){
    setError("");setLink(null);setBusy(true);
    try{
      const data=await apiRequest(`/documents/${document.id}/${mode==="View"?"preview-url":"download-url"}`);
      const url=new URL(data.preview_url||data.download_url);
      if(url.protocol!=="https:")throw new Error("Secure link unavailable.");
      setLink({url:url.href,mode});
    }catch(err){setError(err.message)}
    finally{setBusy(false)}
  }
  return <div style={{display:"flex",gap:8,flexWrap:"wrap"}}>
    <button type="button" className="secondary-button" disabled={busy} onClick={()=>prepare("View")}>View</button>
    <button type="button" className="secondary-button" disabled={busy} onClick={()=>prepare("Download")}>Download</button>
    {link&&<a href={link.url} target="_self" rel="noreferrer">{link.mode==="View"?"Open document":"Download file"}</a>}
    {error&&<small role="alert">{error}</small>}
  </div>
}

export function RetryDocument({document,onSaved}){
  const [file,setFile]=useState(null);
  const [choose,setChoose]=useState(false);
  const [busy,setBusy]=useState(false);
  const [progress,setProgress]=useState(0);
  const [message,setMessage]=useState("");
  const [error,setError]=useState("");
  const lock=useRef(false);

  async function run(reupload=false){
    if(lock.current)return;
    if(reupload&&!file){setError("Choose the original file.");return}
    lock.current=true;setBusy(true);setError("");setMessage("");setProgress(0);
    try{
      const path=`/documents/${document.id}/retry-upload`;
      const result=await apiRequest(reupload?`${path}?file_size=${file.size}`:path,{method:"POST"});
      if(result.state==="needs_file"){
        setChoose(true);setMessage(result.message);return;
      }
      if(result.state!=="complete"){
        let etag=result.etag||null;
        if(result.state==="ready")etag=await uploadWithProgress(result.upload_url,file,result.content_type,setProgress);
        await apiRequest(result.finish_path,{method:"POST",body:{etag:etag?etag.replaceAll('"',""):null}});
      }
      setChoose(false);setFile(null);setMessage("Upload completed.");
      await onSaved?.();
    }catch(err){setError(err.message||"Upload failed. Try again.");setChoose(true)}
    finally{lock.current=false;setBusy(false)}
  }

  return <div style={{minWidth:120,display:"grid",gap:8}}>
    <button type="button" className="secondary-button" disabled={busy} onClick={()=>run()}>{busy?"Checking / uploading…":"Retry upload"}</button>
    {choose&&<><label>Choose original file<input type="file" accept=".pdf,image/*" disabled={busy} onChange={e=>setFile(e.target.files?.[0]||null)}/></label>
      <button type="button" className="primary-button" disabled={busy||!file} onClick={()=>run(true)}>Re-upload file</button></>}
    {progress>0&&busy&&<progress value={progress} max="100"/>}
    {message&&<small role="status">{message}</small>}
    {error&&<small role="alert" style={{color:"#b91c1c"}}>{error}</small>}
  </div>
}

export default function PendingDocumentUploads({ownerType,ownerId,category,categories,onSaved,refreshKey=0}){
  const [rows,setRows]=useState([]);
  const [error,setError]=useState("");
  const [revision,setRevision]=useState(0);
  const categoryKey=categories?.join(",")||"";
  useEffect(()=>{
    let active=true;
    const query=new URLSearchParams();
    if(ownerType)query.set("owner_type",ownerType);
    if(ownerId)query.set("owner_id",ownerId);
    if(category)query.set("category",category);
    async function fetchPending(){
      try{
        const data=await apiRequest(`/documents?${query}`);
        if(active){setRows((Array.isArray(data)?data:[]).filter(row=>isUploadPending(row)&&(!categoryKey||categoryKey.split(",").includes(row.category))));setError("")}
      }catch(err){if(active)setError(err.message)}
    }
    fetchPending();
    const timer=setInterval(fetchPending,30000);
    window.addEventListener("focus",fetchPending);
    return()=>{active=false;clearInterval(timer);window.removeEventListener("focus",fetchPending)};
  },[ownerType,ownerId,category,categoryKey,refreshKey,revision]);
  async function refresh(){setRevision(v=>v+1);await onSaved?.()}
  if(!rows.length&&!error)return null;
  return <section className="panel">
    <h3>Pending / failed document uploads</h3>
    {error&&<p role="alert">{error} <button type="button" onClick={()=>setRevision(v=>v+1)}>Retry list</button></p>}
    {rows.map(document=><article key={document.id} className="subpanel" style={{marginTop:10}}>
      <strong>{document.title}</strong><p>{document.file_name} · {document.category} · {document.status.replaceAll("_"," ")}</p>
      <RetryDocument document={document} onSaved={refresh}/>
    </article>)}
  </section>
}
