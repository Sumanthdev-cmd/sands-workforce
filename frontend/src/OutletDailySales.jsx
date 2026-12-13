import {useEffect,useState,useRef} from "react";
import {useAuth} from "./context/AuthContext";
import {useLocation} from "react-router-dom";
import {apiRequest} from "./lib/api";
import DateField from "./DateField";
import {displayDate} from "./lib/displayDates";

function yesterday(){
  const d=new Date();d.setDate(d.getDate()-1);
  return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,"0")}-${String(d.getDate()).padStart(2,"0")}`;
}
const money=value=>new Intl.NumberFormat("en-IN",{style:"currency",currency:"INR"}).format(Number(value));

function Corrections({row,day,canEnter,canVerify,onSaved}){
  const [open,setOpen]=useState(false);
  const [pos,setPos]=useState(String(row.sale.pos_amount));
  const [parcel,setParcel]=useState(String(row.sale.parcel_amount));
  const [reason,setReason]=useState("");
  const [reviewReason,setReviewReason]=useState("");
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const lock=useRef(false);
  const history=row.corrections||[];
  const pending=history.find(c=>c.status==="PENDING");
  const endpoint=`/outlet-accounts/daily-sales/${row.id}/${day}/corrections`;
  const stamp=value=>value?new Date(value).toLocaleString("en-IN",{timeZone:"Asia/Kolkata"}):"";
  async function send(c,approve){
    if(lock.current)return;
    lock.current=true;setBusy(true);setError("");
    try{
      await apiRequest(c?`${endpoint}/${c.id}/review`:endpoint,{method:"POST",body:c?
        {approve,reason:reviewReason.trim()}:{expected_version:row.sale.version,pos_amount:pos,parcel_amount:parcel,reason:reason.trim()}});
      setOpen(false);setReason("");setReviewReason("");await onSaved();
      window.dispatchEvent(new Event("action-alerts:refresh"));
    }catch(err){setError(err.message)}
    finally{lock.current=false;setBusy(false)}
  }
  return <section style={{marginTop:16,borderTop:"1px solid #dbe3ed",paddingTop:12}}>
    {pending&&<p><strong>Correction awaiting Accounts Secretary — official amounts unchanged.</strong></p>}
    {canEnter&&!pending&&!open&&<button type="button" className="secondary-button" onClick={()=>setOpen(true)}>Request correction</button>}
    {canEnter&&!pending&&open&&<form onSubmit={e=>{e.preventDefault();send(null,false)}}>
      <h4>Request correction of confirmed sales</h4>
      <div className="form-grid">
        <label>Corrected POS sales (₹)<input type="number" min="0" max="999999999999.99" step="0.01" required value={pos} onChange={e=>setPos(e.target.value)}/></label>
        <label>Corrected parcel sales (₹)<input type="number" min="0" max="999999999999.99" step="0.01" required value={parcel} onChange={e=>setParcel(e.target.value)}/></label>
      </div>
      <label>Reason for correction *<textarea required maxLength={2000} value={reason} onChange={e=>setReason(e.target.value)}/></label>
      <button type="submit" className="primary-button" disabled={busy||!reason.trim()}>Submit correction request</button>{" "}
      <button type="button" className="secondary-button" disabled={busy} onClick={()=>setOpen(false)}>Cancel</button>
    </form>}
    {history.length>0&&<h4>Correction history</h4>}
    {history.map(c=><article key={c.id} className="subpanel" style={{marginTop:10}}>
      <p><strong>{c.status==="PENDING"?"Awaiting review":c.status==="APPROVED"?"Approved":"Rejected"}</strong></p>
      <p>Original POS: {money(c.original_pos)} · Parcel: {money(c.original_parcel)}</p>
      <p>Proposed POS: {money(c.proposed_pos)} · Parcel: {money(c.proposed_parcel)}</p>
      <p>Original confirmation: {c.original_verifier_code} · {stamp(c.original_verified_at)}</p>
      <p>Reason: {c.reason}</p>
      <p>Requested by {c.requester_name||c.requester_code} ({c.requester_code}) · {stamp(c.requested_at)}</p>
      {c.reviewed_at&&<p>Reviewed by {c.reviewer_name||c.reviewer_code} ({c.reviewer_code}) · {stamp(c.reviewed_at)}{c.review_reason&&` · ${c.review_reason}`}</p>}
      {canVerify&&c.status==="PENDING"&&!c.requested_by_me&&<>
        <label>Review remarks (required for rejection)<textarea maxLength={2000} value={reviewReason} onChange={e=>setReviewReason(e.target.value)}/></label>
        <button type="button" className="primary-button" disabled={busy} onClick={()=>send(c,true)}>Approve correction</button>{" "}
        <button type="button" className="secondary-button" disabled={busy||!reviewReason.trim()} onClick={()=>send(c,false)}>Reject correction</button>
      </>}
    </article>)}
    {error&&<p role="alert" className="error-banner">{error}</p>}
  </section>
}

function SalesRow({row,day,canEnter,canVerify,onSaved}){
  const [pos,setPos]=useState(row.sale?.pos_amount??"");
  const [parcel,setParcel]=useState(row.sale?.parcel_amount??"");
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const lock=useRef(false);
  const verified=Boolean(row.sale?.verified_at);
  async function action(confirm){
    if(lock.current)return;
    lock.current=true;setBusy(true);setError("");
    try{
      if(confirm){
        await apiRequest(`/outlet-accounts/daily-sales/${row.id}/${day}/confirm`,{method:"POST",body:{expected_version:row.sale.version}});
      }else{
        await apiRequest("/outlet-accounts/daily-sales",{method:"POST",body:{
          outlet_id:row.id,sale_date:day,pos_amount:pos,parcel_amount:parcel,expected_version:row.sale?.version||0
        }});
      }
      await onSaved();
      window.dispatchEvent(new Event("action-alerts:refresh"));
    }catch(err){setError(err.message)}
    finally{lock.current=false;setBusy(false)}
  }
  return <article className="subpanel" style={{marginTop:12}}>
    <h3>{row.name} ({row.code})</h3>
    <p>Accounts Manager: {row.manager_name}</p>
    <p><strong>{verified?"Confirmed":row.sale?"Awaiting Accounts Secretary":"Not entered"}</strong></p>
    {canEnter&&!verified?<form onSubmit={e=>{e.preventDefault();action(false)}}>
      <div className="form-grid">
        <label>POS sales (₹)<input type="number" required min="0" max="999999999999.99" step="0.01" value={pos} disabled={busy} onChange={e=>setPos(e.target.value)}/></label>
        <label>Parcel sales (₹)<input type="number" required min="0" max="999999999999.99" step="0.01" value={parcel} disabled={busy} onChange={e=>setParcel(e.target.value)}/></label>
      </div>
      <button className="primary-button" disabled={busy}>{busy?"Saving…":row.sale?"Update sales":"Submit sales"}</button>
    </form>:row.sale&&<div className="form-grid">
      <div><small>POS sales</small><p><strong>{money(row.sale.pos_amount)}</strong></p></div>
      <div><small>Parcel sales</small><p><strong>{money(row.sale.parcel_amount)}</strong></p></div>
    </div>}
    {row.sale&&<p className="muted">Entered by {row.sale.entered_by}{verified&&` · Confirmed by ${row.sale.verified_by}`}</p>}
    {canVerify&&row.sale&&!verified&&!row.sale.is_entered_by_me&&<button className="primary-button" type="button" disabled={busy} onClick={()=>action(true)}>Verify / confirm amounts</button>}
    {verified&&<Corrections row={row} day={day} canEnter={canEnter} canVerify={canVerify} onSaved={onSaved}/>}
    {error&&<p role="alert" className="error-banner">{error}</p>}
  </article>
}

export default function OutletDailySales(){
  const {roles=[]}=useAuth();
  const location=useLocation();
  const [day,setDay]=useState(()=>new URLSearchParams(location.search).get("sale_date")||yesterday());
  const [result,setResult]=useState(null);
  const [error,setError]=useState("");
  const [loading,setLoading]=useState(false);
  const request=useRef(0);
  const canEnter=roles.includes("ACCOUNTS_MANAGER");
  const canVerify=roles.includes("ACCOUNTS_SECRETARY");
  async function load(){
    const seq=++request.current;
    if(!day){setResult(null);return}
    setLoading(true);setError("");
    try{
      const data=await apiRequest(`/outlet-accounts/daily-sales?day=${encodeURIComponent(day)}`);
      if(seq===request.current)setResult(data);
    }catch(err){if(seq===request.current){setResult(null);setError(err.message)}}
    finally{if(seq===request.current)setLoading(false)}
  }
  useEffect(()=>{
    const linked=new URLSearchParams(location.search).get("sale_date");
    if(linked){
      setDay(linked);
      document.getElementById("outlet-sales-register")?.scrollIntoView({block:"start"});
    }
  },[location.search]);
  useEffect(()=>{setResult(null);load();return()=>{request.current++}},[day]);
  const deadline=day?new Date(day+"T00:00:00Z"):null;
  if(deadline)deadline.setUTCDate(deadline.getUTCDate()+1);
  return <section className="subpanel" id="outlet-sales-register" style={{marginBottom:20}}>
    <h3>Daily outlet sales register</h3>
    <p>Sale date and amounts are entered by the assigned Accounts Manager and confirmed by Accounts Secretary by the end of the following day.</p>
    <label>Sale date<DateField value={day} max={yesterday()} onChange={e=>{setResult(null);setDay(e.target.value)}}/></label>
    {deadline&&<p>Due date: {displayDate(deadline.toISOString().slice(0,10))}</p>}
    <button type="button" className="secondary-button" disabled={loading} onClick={load}>{loading?"Loading…":"Refresh sales"}</button>
    {error&&<p role="alert" className="error-banner">{error}</p>}
    {result&&result.items.length===0&&<p>No outlets assigned for this sale date.</p>}
    {result?.items.map(row=><SalesRow key={`${day}:${row.id}:${row.sale?.version||0}:${row.sale?.verified_at||""}`} row={row} day={day} canEnter={canEnter&&row.is_assigned_to_me&&day<result.today} canVerify={canVerify} onSaved={load}/>)}
  </section>
}

export function AssignedSheetName({item,disabled,onChange}){
  const [options,setOptions]=useState([]);
  const [error,setError]=useState("");
  const [loading,setLoading]=useState(true);
  useEffect(()=>{
    let active=true;setOptions([]);setError("");setLoading(true);
    if(!item.sheet_generated_on){setLoading(false);return}
    apiRequest(`/outlet-accounts/assignments?day=${item.sheet_generated_on}`).then(data=>{
      if(active)setOptions(data.filter(row=>row.is_assigned_to_me));
    }).catch(err=>{if(active)setError(err.message)}).finally(()=>{if(active)setLoading(false)});
    return()=>{active=false};
  },[item.sheet_generated_on]);
  return <>
    <label>Sheet Name *
      <select required disabled={disabled||loading} value={item.outlet_id|| (item.manual_sheet?"OTHER":"")} onChange={e=>{
        const value=e.target.value;
        const outlet=options.find(o=>o.id===value);
        onChange({outlet_id:outlet?.id||"",manual_sheet:value==="OTHER",sheet_name:outlet?`${outlet.name} (${outlet.code})`:""});
      }}>
        <option value="">Select assigned outlet</option>
        {options.map(o=><option value={o.id} key={o.id}>{o.name} ({o.code})</option>)}
        <option value="OTHER">Other sheet (manual name)</option>
      </select>
    </label>
    {item.manual_sheet&&<label>Other sheet name<input required disabled={disabled} value={item.sheet_name} onChange={e=>onChange({sheet_name:e.target.value})}/></label>}
    {error&&<p role="alert">{error}</p>}
  </>
}
