// document-upload-retry-v1
import PendingDocumentUploads, {RetryDocument,isUploadPending,DocumentReadyActions} from "./DocumentUploadRetry";
import {useEffect,useRef,useState} from 'react';
import {useSearchParams} from 'react-router-dom';
import {apiRequest,uploadWithProgress} from './lib/api';
import DateField from './DateField';
import {displayDate} from './lib/displayDates';
const recordTypes = {
 POLICE_COMPLAINT: 'Police complaint',
 COURT_CASE: 'Court case',
 FINE: 'Fine',
 NOTICE: 'Notice',
};
const isIssuance = kind => kind === 'FINE' || kind === 'NOTICE';
const formatAmount = new Intl.NumberFormat('en-IN', {style:'currency',currency:'INR'}).format;
const outletLabel = outlet => `${outlet.name} (${outlet.code})`;
const blank={outlet_id:'',issued_on:'',due_date:'',fine_amount:'',title:'',kind:'POLICE_COMPLAINT',reference_number:'',authority:'',parties:'',related_record:'',lawyer_name:'',lawyer_phone:'',notes:'',status:'OPEN'};
const hearingBlank={hearing_date:'',hearing_time:'09:00',venue:'',notes:'',outcome:'',status:'SCHEDULED'};
const labels={title:'Title',reference_number:'Complaint / FIR / case number',authority:'Police station / court name',parties:'Parties involved',related_record:'Related shop, vehicle or other reference',lawyer_name:'Lawyer / contact name',lawyer_phone:'Lawyer / contact phone',notes:'Notes'};
const errorText=e=>{let d=e?.data?.detail||e?.message||'Unable to complete this action.';return Array.isArray(d)?d.map(x=>x.msg).join(' '):typeof d==='object'?(d.message||'Unable to complete this action.'):d};
export default function LegalCasesWorkspace(){
 const [params,setParams]=useSearchParams();const active=params.get('case');
 const [rows,setRows]=useState([]),[total,setTotal]=useState(0),[search,setSearch]=useState(''),[query,setQuery]=useState(''),[offset,setOffset]=useState(0),[record,setRecord]=useState(null),[zone,setZone]=useState('Asia/Kolkata'),[editor,setEditor]=useState(null),[form,setForm]=useState(blank),[hf,setHf]=useState(hearingBlank),[busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState(''),[file,setFile]=useState(null),[doc,setDoc]=useState({title:'',category:'COMPLAINT_FIR',issue_date:''}),[prepared,setPrepared]=useState(null),[uploaded,setUploaded]=useState(false),[progress,setProgress]=useState(0);
 const [outlets,setOutlets]=useState([]),[outletFilter,setOutletFilter]=useState(''),[kindFilter,setKindFilter]=useState('');
 const listSeq=useRef(0);
 const dialog=useRef(null),detailPanel=useRef(null),seq=useRef(0);
 useEffect(()=>{if(record)detailPanel.current?.scrollIntoView({behavior:'smooth',block:'start'})},[record?.id]);
 async function loadList(){
  const request=++listSeq.current;
  const filters=new URLSearchParams({search:query,offset});
  if(outletFilter)filters.set('outlet_id',outletFilter);
  if(kindFilter)filters.set('kind',kindFilter);
  const r=await apiRequest(`/legal-cases?${filters}`);
  if(request===listSeq.current){
   setRows(r.items);setTotal(r.total);setZone(r.timezone);
   if(offset && offset>=r.total)setOffset(Math.max(0,Math.floor((r.total-1)/20)*20));
  }
 }
 async function loadSummary(){setOutlets(await apiRequest('/legal-cases/outlet-summary'))}
 async function loadRecord(id){const n=++seq.current;const r=await apiRequest(`/legal-cases/${id}`);if(n===seq.current)setRecord(r)}
 useEffect(()=>{loadList().catch(e=>setError(errorText(e)))},[query,offset,outletFilter,kindFilter]);
 useEffect(()=>{loadSummary().catch(e=>setError(errorText(e)))},[]);
 useEffect(()=>{setRecord(null);if(active)loadRecord(active).catch(e=>setError(errorText(e)));return()=>{seq.current++}},[active]);
 useEffect(()=>{if(editor)dialog.current?.showModal();else dialog.current?.close()},[editor]);
 function openCase(edit=false){setForm(edit?Object.fromEntries(Object.keys(blank).map(k=>[k,record[k]??blank[k]])):{...blank});setEditor({type:'case',edit,version:record?.version});setError('')}
 function openHearing(h){setHf(h?Object.fromEntries(Object.keys(hearingBlank).map(k=>[k,h[k]])):{...hearingBlank});setEditor({type:'hearing',id:h?.id,version:h?.version,timezone:h?.timezone||zone});setError('')}
 function openDocument(){setDoc({title:'',category:record?.kind==='FINE'?'FINE_RECEIPT':record?.kind==='NOTICE'?'NOTICE_SUMMONS':'COMPLAINT_FIR',issue_date:''});setFile(null);setPrepared(null);setUploaded(false);setProgress(0);setEditor({type:'document'});setError('')}
 async function save(e){e.preventDefault();setBusy(true);setError('');try{
  let result;
  if(editor.type==='case'){
   result=await apiRequest(editor.edit?`/legal-cases/${active}`:'/legal-cases',{method:editor.edit?'PATCH':'POST',body:{...form,outlet_id:isIssuance(form.kind)?form.outlet_id||null:null,issued_on:isIssuance(form.kind)?form.issued_on||null:null,
    due_date:isIssuance(form.kind)?form.due_date||null:null,
    fine_amount:form.kind==='FINE'?form.fine_amount:null,...(editor.edit?{expected_version:editor.version}:{})}});
   if(!editor.edit)setParams({case:result.id});else await loadRecord(active);
  }else if(editor.type==='hearing'){
   result=await apiRequest(`/legal-cases/${active}/hearings${editor.id?'/'+editor.id:''}`,{method:editor.id?'PATCH':'POST',body:{...hf,...(editor.id?{expected_version:editor.version}:{})}});await loadRecord(active);
  }else{
   if(!file)throw Error('Choose a PDF or image.');let p=prepared;
   if(!p){p=await apiRequest(`/legal-cases/${active}/documents/prepare`,{method:'POST',body:{...doc,issue_date:doc.issue_date||null,file_name:file.name,content_type:file.type,file_size:file.size}});setPrepared(p)}
   if(!uploaded){await uploadWithProgress(p.upload_url,file,file.type,setProgress);setUploaded(true)}
   result=await apiRequest(`/legal-cases/${active}/documents/${p.document_id}/finish`,{method:'POST',body:{}});await loadRecord(active);
  }
  setNotice(result.message);setEditor(null);await Promise.all([loadList(),loadSummary()]);
 }catch(e){setError(errorText(e))}finally{setBusy(false)}}
 async function download(d){setError('');try{const r=await apiRequest(`/documents/${d.id}/download-url`);const a=document.createElement('a');a.href=r.download_url;a.target='_blank';a.rel='noopener';a.click()}catch(e){setError(errorText(e))}}
 return <div className="page"><PendingDocumentUploads ownerType="LEGAL_CASE"/>
 <header className="page-header">
  <div><h1>Complaints & Court Cases</h1><p>Police complaints, court cases, fines, notices and supporting records.</p></div>
  <button className="primary-button" onClick={()=>openCase(false)}>Add legal record</button>
 </header>
 {!editor&&error&&<p role="alert" className="error-banner">{error}</p>}
 {notice&&<p role="status" className="success-banner">{notice}</p>}
 <section className="panel" style={{marginBottom:16}}>
  <h2>Fines & notices by outlet</h2>
  <p>Totals include closed records and show the amounts issued.</p>
  {outlets.length>0&&<div style={{overflowX:'auto'}}><table style={{width:'100%',textAlign:'left'}}>
   <thead><tr><th scope="col">Outlet</th><th scope="col">Fines</th><th scope="col">Notices</th><th scope="col">Total fines</th></tr></thead>
   <tbody>{outlets.map(o=><tr key={o.id}>
    <th scope="row"><button type="button" onClick={()=>{setOutletFilter(o.id);setKindFilter('');setSearch('');setQuery('');setOffset(0)}}>{outletLabel(o)}</button></th>
    <td>{o.fine_count}</td><td>{o.notice_count}</td><td>{formatAmount(o.fine_total)}</td>
   </tr>)}</tbody>
  </table></div>}
 </section>
 <section className="panel">
  <p>Admin and MD receive reminders seven days before and on the hearing date. Late entries within seven days are picked up on the next check (every five minutes). Fines and notices with a due date trigger reminders within seven days, on the due date, and once overdue. Closing the record stops future due-date reminders. App alerts require notification permission and a registered phone.</p>
  <form onSubmit={e=>{e.preventDefault();setOffset(0);setQuery(search.trim())}} style={{display:'flex',gap:10,flexWrap:'wrap'}}>
   <input aria-label="Search records" placeholder="Title, reference, authority or outlet" maxLength={100} value={search} onChange={e=>setSearch(e.target.value)}/>
   <select aria-label="Filter by outlet" value={outletFilter} onChange={e=>{setOffset(0);setOutletFilter(e.target.value)}}>
    <option value="">All outlets</option>{outlets.map(o=><option value={o.id} key={o.id}>{outletLabel(o)}</option>)}
   </select>
   <select aria-label="Filter by record type" value={kindFilter} onChange={e=>{setOffset(0);setKindFilter(e.target.value)}}>
    <option value="">All record types</option>{Object.entries(recordTypes).map(([kind,label])=><option value={kind} key={kind}>{label}</option>)}
   </select>
   <button>Search</button>
   <button type="button" onClick={()=>Promise.all([loadList(),loadSummary()]).catch(e=>setError(errorText(e)))}>Refresh</button>
  </form>
  <div style={{display:'grid',gap:12,marginTop:16}}>{rows.map(r=><article className="subpanel" key={r.id}>
   <strong>{r.code} — {r.title}</strong>
   <p>{recordTypes[r.kind]||r.kind} · {r.status.replaceAll('_',' ')} · {r.reference_number||'No reference number'}</p>
   {r.outlet_name&&<p>{r.outlet_name} ({r.outlet_code}){r.issued_on&&` · Issued ${displayDate(r.issued_on)}`}{r.due_date&&` · Due ${displayDate(r.due_date)}`}{r.fine_amount!=null&&` · ${formatAmount(r.fine_amount)}`}</p>}
   <button onClick={()=>setParams({case:r.id})}>Open record</button>
  </article>)}</div>
  {!rows.length&&<p>No matching records.</p>}
  <p>{total} record(s)</p>
  <button disabled={!offset} onClick={()=>setOffset(x=>Math.max(0,x-20))}>Previous</button>{' '}
  <button disabled={offset+20>=total} onClick={()=>setOffset(x=>x+20)}>Next</button>
 </section>
 {active&&!record&&<p>Loading selected case…</p>}{record&&<section ref={detailPanel} className="panel" style={{marginTop:20,scrollMarginTop:100}}><h2>{record.code} — {record.title}</h2><p><strong>Status:</strong> {record.status.replaceAll('_',' ')}</p><button onClick={()=>openCase(true)}>Edit record / status</button><dl>
 <dt><strong>Record type</strong></dt><dd>{recordTypes[record.kind]||record.kind}</dd>
 {record.outlet_name&&<><dt><strong>Issued to</strong></dt><dd>{record.outlet_name} ({record.outlet_code})</dd></>}
 {record.issued_on&&<><dt><strong>Issue date</strong></dt><dd>{displayDate(record.issued_on)}</dd></>}
 {record.due_date&&<><dt><strong>Due date</strong></dt><dd>{displayDate(record.due_date)}</dd></>}
 {record.fine_amount!=null&&<><dt><strong>Fine amount</strong></dt><dd>{formatAmount(record.fine_amount)}</dd></>}
 {Object.entries(labels).filter(([k])=>k!=='title').map(([k,label])=><div key={k} style={{marginTop:12,overflowWrap:'anywhere'}}><dt><strong>{isIssuance(record.kind)&&k==='reference_number'?'Fine / notice reference number':isIssuance(record.kind)&&k==='authority'?'Issuing authority':label}</strong></dt><dd style={{whiteSpace:'pre-wrap',margin:0}}>{record[k]||'—'}</dd></div>)}</dl><h3>Hearings</h3><p>New hearings use {zone}. Closing a case stops future hearing reminders. Past notifications remain in history.</p><button disabled={record.status==='CLOSED'} onClick={()=>openHearing(null)}>Add hearing</button>{record.hearings.map(h=><article className="subpanel" key={h.id} style={{marginTop:12}}><strong>{displayDate(h.hearing_date)} · {h.hearing_time.slice(0,5)} ({h.timezone})</strong><p>{h.status} · {h.venue||'Venue not entered'}</p><p style={{whiteSpace:'pre-wrap'}}>{h.notes}</p>{h.outcome&&<p>Outcome: {h.outcome}</p>}<button onClick={()=>openHearing(h)}>Edit / reschedule / record outcome</button></article>)}{!record.hearings.length&&<p>No hearings recorded.</p>}<h3>Case documents</h3><button onClick={openDocument}>Upload supporting document</button>{record.documents.map(d=><article className="subpanel" key={d.id} style={{marginTop:10}}><strong>{d.title}</strong><p>{d.category.replace('LEGAL_','').replaceAll('_',' ')} · {d.file_name}</p><button onClick={()=>download(d)}>View / download</button></article>)}{!record.documents.length&&<p>No supporting documents yet.</p>}<details style={{marginTop:18}}><summary>Reminder history ({record.reminders.length})</summary><p>Queued means recorded for delivery, not proof that the recipient read it.</p>{record.reminders.map((r,i)=><p key={i}>{new Date(r.created_at).toLocaleString('en-GB',{timeZone:zone})} · {r.recipient} · {r.stage==='TODAY'?'Hearing-day reminder':'One-week / upcoming reminder'} queued</p>)}</details><details style={{marginTop:18}}><summary>Change history</summary>{record.history.map((r,i)=><div key={i}><p>{new Date(r.created_at).toLocaleString('en-GB',{timeZone:zone})} · {r.actor} · {r.action.replaceAll('_',' ')}</p><pre style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{JSON.stringify(r.details,null,2)}</pre></div>)}</details></section>}
 <dialog ref={dialog} aria-labelledby="legal-editor-title" onCancel={e=>{e.preventDefault();if(!busy)setEditor(null)}} style={{width:'min(660px,calc(100vw - 32px))',maxHeight:'88vh',overflowY:'auto',padding:20,borderRadius:16,border:'1px solid #dbe3ef',boxSizing:'border-box'}}>{editor&&<form className="schema-form" onSubmit={save}><h2 id="legal-editor-title">{editor.type==='case'?(editor.edit?'Edit legal record':'Add legal record'):editor.type==='hearing'?'Hearing details':'Upload case document'}</h2>{error&&<p role="alert" className="error-banner">{error}</p>}
 {editor.type==='case'?<><label>Record type<select disabled={busy} value={form.kind} onChange={e=>setForm({...form,kind:e.target.value})}>{Object.entries(recordTypes).map(([kind,label])=><option key={kind} value={kind}>{label}</option>)}</select></label>
 {isIssuance(form.kind)&&<>
  <label>Issued to outlet / store<select required disabled={busy} value={form.outlet_id} onChange={e=>setForm({...form,outlet_id:e.target.value})}>
   <option value="">Select outlet</option>{outlets.map(o=><option key={o.id} value={o.id}>{outletLabel(o)}</option>)}
  </select></label>
  {!outlets.length&&<p>Add an outlet before recording a fine or notice.</p>}
  <label>Issue date<DateField required disabled={busy} value={form.issued_on} onChange={e=>setForm({...form,issued_on:e.target.value})}/></label>
  <label>{form.kind==='FINE'?'Payment due date':'Response due date'} (optional)
   <DateField disabled={busy} min={form.issued_on||undefined} value={form.due_date}
    onChange={e=>setForm({...form,due_date:e.target.value})}/>
  </label>
  {form.kind==='FINE'&&<label>Fine amount (₹)<input required type="number" min="0.01" max="999999999999.99" step="0.01" disabled={busy} value={form.fine_amount} onChange={e=>setForm({...form,fine_amount:e.target.value})}/></label>}
 </>}
 {Object.entries(labels).map(([k,label])=><label key={k}>{isIssuance(form.kind)&&k==='reference_number'?'Fine / notice reference number':isIssuance(form.kind)&&k==='authority'?'Issuing authority':label}{['notes','parties'].includes(k)?<textarea disabled={busy} value={form[k]} onChange={e=>setForm({...form,[k]:e.target.value})}/>:<input required={k==='title'} disabled={busy} value={form[k]} onChange={e=>setForm({...form,[k]:e.target.value})}/>}</label>)}<label>Status<select disabled={busy} value={form.status} onChange={e=>setForm({...form,status:e.target.value})}>{['OPEN','IN_PROGRESS','CLOSED'].map(x=><option key={x}>{x}</option>)}</select></label></>:editor.type==='hearing'?<><p>{record?.title} · All hearing times are in {editor.timezone}.</p><label>Hearing date<DateField required disabled={busy} value={hf.hearing_date} onChange={e=>setHf({...hf,hearing_date:e.target.value})}/></label><label>Hearing time<input type="time" required disabled={busy} value={hf.hearing_time.slice(0,5)} onChange={e=>setHf({...hf,hearing_time:e.target.value})}/></label><label>Court / venue<input disabled={busy} value={hf.venue} onChange={e=>setHf({...hf,venue:e.target.value})}/></label><label>Status<select disabled={busy} value={hf.status} onChange={e=>setHf({...hf,status:e.target.value})}>{['SCHEDULED','COMPLETED','ADJOURNED','CANCELLED'].map(x=><option key={x}>{x}</option>)}</select></label><label>Notes<textarea disabled={busy} value={hf.notes} onChange={e=>setHf({...hf,notes:e.target.value})}/></label><label>Outcome / adjournment reason<textarea disabled={busy} value={hf.outcome} onChange={e=>setHf({...hf,outcome:e.target.value})}/></label><p>To preserve the completed hearing, record its outcome and add the next hearing separately. Use rescheduling to correct a hearing that has not taken place.</p></>:<><p>{record?.title}</p><label>Document category<select disabled={busy||!!prepared} value={doc.category} onChange={e=>setDoc({...doc,category:e.target.value})}>{['COMPLAINT_FIR','NOTICE_SUMMONS','FINE_RECEIPT','EVIDENCE','COURT_ORDER','CORRESPONDENCE','OTHER'].map(x=><option key={x}>{x}</option>)}</select></label><label>Document title<input required disabled={busy||!!prepared} value={doc.title} onChange={e=>setDoc({...doc,title:e.target.value})}/></label><label>Document date (optional)<DateField disabled={busy||!!prepared} value={doc.issue_date} onChange={e=>setDoc({...doc,issue_date:e.target.value})}/></label><input type="file" required={!prepared} disabled={busy||!!prepared} accept="application/pdf,image/jpeg,image/png,image/webp" onChange={e=>setFile(e.target.files?.[0]||null)}/>{progress>0&&<p>Upload: {Math.round(progress)}%</p>}{uploaded&&<p>File uploaded; save confirmation is required.</p>}</>}
 <div style={{display:'flex',gap:10,flexWrap:'wrap'}}><button className="primary-button" disabled={busy}>{busy?'Saving…':uploaded&&editor.type==='document'?'Retry save':'Save'}</button><button type="button" disabled={busy} onClick={()=>setEditor(null)}>Cancel</button></div></form>}</dialog></div>
}
