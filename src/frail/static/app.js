"use strict";
const $ = (id) => document.getElementById(id);
const state = { view: "overview", summary: null, transactions: [], network: {nodes:[],edges:[],component_count:0}, cases: [], audit: [], settings: {} };
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const fmt = (v) => new Intl.NumberFormat(undefined,{maximumFractionDigits:0}).format(v || 0);
const cash = (v,c="INR") => { try { return new Intl.NumberFormat(undefined,{style:"currency",currency:c,maximumFractionDigits:0}).format(v || 0); } catch { return `${c} ${fmt(v)}`; } };
const when = (v) => { const d = new Date(v); return Number.isNaN(d.getTime()) ? "—" : new Intl.DateTimeFormat(undefined,{month:"short",day:"2-digit",hour:"2-digit",minute:"2-digit"}).format(d); };
const riskClass = (v) => v >= 70 ? "risk-high" : v >= 40 ? "risk-medium" : "risk-low";
const keyHeaders = () => { const key = sessionStorage.getItem("frail_api_key"); return key ? {"X-API-Key":key} : {}; };
async function api(path, options={}) {
  const res = await fetch(path,{...options,headers:{"Content-Type":"application/json",...keyHeaders(),...(options.headers || {})}});
  const type = res.headers.get("content-type") || "";
  const body = type.includes("json") ? await res.json() : await res.text();
  if (!res.ok) { const detail = typeof body === "object" ? (body.detail?.message || body.detail || body.message) : body; throw new Error(typeof detail === "string" ? detail : `Request failed (${res.status})`); }
  return body;
}
function toast(message,error=false) { const el=document.createElement("div"); el.className=`toast${error?" error":""}`; el.textContent=message; $("toasts").append(el); setTimeout(()=>el.remove(),4200); }
function status(healthy,label) { $("health-label").textContent=label; $("health-dot").style.background=healthy?"var(--green)":"var(--red)"; }
async function load() {
  $("refresh").disabled=true;
  try {
    const [summary,tx,network,cases,audit,settings] = await Promise.all([api("/api/summary"),api("/api/transactions?limit=1000"),api("/api/network?limit=500"),api("/api/cases"),api("/api/audit?limit=100"),api("/api/settings")]);
    Object.assign(state,{summary,transactions:tx.items,network,cases:cases.items,audit:audit.items,settings});
    status(true,"All systems operational"); $("environment").textContent=settings.environment.toUpperCase()+ (settings.api_key_required?" · KEY PROTECTED":"");
    render();
  } catch (e) { status(false,"Connection issue"); toast(e.message || "Unable to load workspace data.",true); }
  finally { $("refresh").disabled=false; }
}
function render() { renderSummary(); renderTables(); renderNetwork(); renderCases(); renderAudit(); }
function renderSummary() {
  const s=state.summary || {}, d=s.risk_distribution || {};
  $("m-transactions").textContent=fmt(s.total_transactions); $("m-flagged").textContent=fmt(s.flagged_transactions); $("m-accounts").textContent=fmt(s.accounts_observed); $("m-components").textContent=`${fmt(s.network_components)} network components`;
  const exposure=Object.entries(s.high_risk_exposure_by_currency || {});
  $("m-exposure").textContent=exposure.length===1?cash(exposure[0][1],exposure[0][0]):exposure.length?`${exposure.length} currencies`:"—";
  $("risk-total").textContent=fmt(s.total_transactions);
  const total=Math.max(s.total_transactions || 0,1);
  for (const level of ["low","medium","high"]) { $("risk-"+level).textContent=fmt(d[level]); $("bar-"+level).style.width=`${(d[level] || 0)/total*100}%`; }
}
function row(item,compact=false) {
  const id=esc(item.id), ref=`<span class="ref" title="${id}">${id.slice(0,8)}</span>`;
  const risk=`<span class="risk-pill ${riskClass(item.risk_score)}">${fmt(item.risk_score)}/100</span>`;
  const copy=`<button class="copy-ref" data-copy="${id}" aria-label="Copy transaction ID" title="Copy ID">⧉</button>`;
  if (compact) return `<tr><td>${ref}${copy}</td><td class="flow">${esc(item.sender_account)} <span>→</span> ${esc(item.receiver_account)}</td><td class="amount">${esc(cash(item.amount,item.currency))}</td><td>${risk}</td></tr>`;
  return `<tr><td>${ref}${copy}</td><td>${esc(item.sender_account)}</td><td>${esc(item.receiver_account)}</td><td class="amount">${esc(cash(item.amount,item.currency))}</td><td>${esc(item.channel)}</td><td>${risk}</td><td class="time">${esc(when(item.occurred_at))}</td><td><button class="link-btn" type="button" data-details="${id}">Inspect signals</button></td></tr>`;
}
function renderTables() {
  const priority=[...state.transactions].sort((a,b)=>b.risk_score-a.risk_score).slice(0,6);
  $("priority-rows").innerHTML=priority.length?priority.map(x=>row(x,true)).join(""):'<tr><td colspan="4" class="muted">No transactions available.</td></tr>';
  filterTransactions();
}
function filterTransactions() {
  const query=( $("search")?.value || "").trim().toLowerCase(), risk=$("risk-filter")?.value || "all";
  let items=state.transactions.filter(x=>{
    const matches=!query || [x.id,x.sender_account,x.receiver_account,x.channel].some(v=>String(v).toLowerCase().includes(query));
    const matchesRisk=risk==="all" || (risk==="flagged"?x.risk_score>=Number(state.settings.alert_threshold||40):x.risk_level===risk);
    return matches && matchesRisk;
  });
  $("transaction-rows").innerHTML=items.length?items.slice(0,100).map(x=>row(x)).join(""):'<tr><td colspan="7" class="muted">No matching transactions.</td></tr>';
  $("transaction-count").textContent=`${fmt(items.length)} matching records · showing up to 100`;
}
function drawGraph(target,data,compact=false) {
  target.replaceChildren();
  if (!data.nodes?.length) { const empty=document.createElement("div"); empty.className="empty"; empty.textContent="Add transactions to build the relationship map."; target.append(empty); return; }
  const width=compact?650:1100,height=compact?174:470,nodes=data.nodes.slice(0,compact?13:55),known=new Set(nodes.map(n=>n.id));
  const points=new Map(),cx=width/2,cy=height/2,r=Math.min(width*.39,height*.39);
  nodes.forEach((n,i)=>{const a=-Math.PI/2+2*Math.PI*i/nodes.length;points.set(n.id,{x:cx+Math.cos(a)*(nodes.length===1?0:r),y:cy+Math.sin(a)*(nodes.length===1?0:r)});});
  const svg=document.createElementNS("http://www.w3.org/2000/svg","svg"); svg.setAttribute("viewBox",`0 0 ${width} ${height}`); svg.setAttribute("role","img"); svg.setAttribute("aria-label","Directed account relationship graph");
  for (const e of data.edges) { if(!known.has(e.source)||!known.has(e.target))continue;const a=points.get(e.source),b=points.get(e.target);const line=document.createElementNS(svg.namespaceURI,"line");for(const [k,v] of Object.entries({x1:a.x,y1:a.y,x2:b.x,y2:b.y,stroke:e.max_risk>=70?"#ed6473":e.max_risk>=40?"#e8b65f":"#5479ad","stroke-width":Math.max(1,Math.min(5,1+Math.log2(e.count+1))),"stroke-opacity":".58"}))line.setAttribute(k,v);svg.append(line); }
  for (const n of nodes) {const p=points.get(n.id),g=document.createElementNS(svg.namespaceURI,"g");g.setAttribute("class","graph-node");g.setAttribute("tabindex","0");g.setAttribute("role","button");g.setAttribute("aria-label",`${n.id}; ${n.connections} connected accounts; maximum risk ${n.max_risk}`);const c=document.createElementNS(svg.namespaceURI,"circle");c.setAttribute("cx",p.x);c.setAttribute("cy",p.y);c.setAttribute("r",compact?6:9);c.setAttribute("fill",n.max_risk>=70?"#ed6473":n.max_risk>=40?"#e8b65f":"#78a9ff");c.setAttribute("stroke","#c5d9fb");c.setAttribute("stroke-opacity",".35");const t=document.createElementNS(svg.namespaceURI,"text");t.setAttribute("x",p.x);t.setAttribute("y",p.y+(compact?17:23));t.setAttribute("text-anchor","middle");t.setAttribute("fill","#aebfda");t.setAttribute("font-size",compact?8:10);t.textContent=n.id;g.append(c,t);const select=()=>accountDetail(n);g.addEventListener("click",select);g.addEventListener("keydown",e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();select();}});svg.append(g);}
  target.append(svg);
}
function renderNetwork() { $("n-accounts").textContent=fmt(state.network.nodes.length); $("n-edges").textContent=fmt(state.network.edges.length); $("n-components").textContent=fmt(state.network.component_count); drawGraph($("graph-mini"),state.network,true); drawGraph($("graph-full"),state.network,false); }
function accountDetail(n) {
  const inbound=state.transactions.filter(x=>x.receiver_account===n.id),outbound=state.transactions.filter(x=>x.sender_account===n.id),vol=Object.entries(n.volume_by_currency||{});
  const volume=vol.length===1?cash(vol[0][1],vol[0][0]):`${vol.length} currencies`;
  $("account-detail").innerHTML=`<div class="account-card"><div class="account-name"><b>${esc(n.id)}</b><small>Observed in current transaction dataset</small></div><div class="account-stat"><b>${fmt(n.connections)}</b><span>Connected accounts</span></div><div class="account-stat"><b>${fmt(n.transaction_count)}</b><span>Linked transactions</span></div><div class="account-stat"><b>${esc(volume)}</b><span>Observed volume</span></div><div class="account-stat"><b>${n.max_risk}/100</b><span>Maximum linked risk</span></div><div class="account-stat"><b>${inbound.length} / ${outbound.length}</b><span>Inbound / outbound</span></div></div>`;
}
function renderCases() {
  const counts={open:0,investigating:0,closed:0};state.cases.forEach(c=>counts[c.status]=(counts[c.status]||0)+1);
  $("case-summary").innerHTML=[["Open cases",counts.open],["Under investigation",counts.investigating],["Closed cases",counts.closed]].map(([l,n])=>`<div class="case-card"><b>${fmt(n)}</b><span>${l}</span></div>`).join("");
  $("case-rows").innerHTML=state.cases.length?state.cases.map(c=>`<tr><td><b>${esc(c.title)}</b><br><span class="ref">${esc(c.id.slice(0,8))}</span></td><td><span class="risk-pill ${riskClass(c.risk_score)}">${c.risk_score}/100</span></td><td>${c.transaction_ids.length} linked</td><td><span class="status-pill status-${esc(c.status)}">${esc(c.status)}</span></td><td class="time">${esc(when(c.updated_at))}</td><td><label class="sr-only" for="status-${esc(c.id)}">Case status</label><select class="action-select" id="status-${esc(c.id)}" data-case="${esc(c.id)}"><option value="open" ${c.status==="open"?"selected":""}>Open</option><option value="investigating" ${c.status==="investigating"?"selected":""}>Investigating</option><option value="closed" ${c.status==="closed"?"selected":""}>Closed</option></select><button class="link-btn" type="button" data-case-notes="${esc(c.id)}">Notes</button></td></tr>`).join(""):'<tr><td colspan="6" class="muted">No investigations yet. Create a case to start tracking review activity.</td></tr>';
}
function renderAudit() {
  $("recent-audit").innerHTML=state.audit.slice(0,5).map(a=>`<div class="activity-item"><span class="activity-icon">${a.action.includes("case")?"▤":"⇄"}</span><div><b>${esc(a.action.replaceAll("."," "))}</b><p>${esc(a.entity_type)} · ${esc(a.entity_id.slice(0,8))}</p><small>${esc(when(a.created_at))}</small></div></div>`).join("")||'<span class="muted">No activity recorded.</span>';
  $("audit-rows").innerHTML=state.audit.map(a=>`<tr><td><b>${esc(a.action)}</b></td><td>${esc(a.entity_type)} <span class="ref">${esc(a.entity_id.slice(0,8))}</span></td><td>${esc(a.actor)}</td><td>${esc(JSON.stringify(a.detail))}</td><td class="time">${esc(when(a.created_at))}</td></tr>`).join("")||'<tr><td colspan="5" class="muted">No audit events.</td></tr>';
}
const copy={overview:["Overview","See the connections.<br><em>Understand the risk.</em>","A connected view of transaction activity, explainable risk signals, and investigative context."],transactions:["Transactions","Transaction <em>intelligence.</em>","Search the activity, understand why a record was prioritised, and preserve the evidence trail."],network:["Relationship network","Follow the <em>relationships.</em>","Explore observed account-to-account links and identify connected activity for analyst review."],cases:["Investigations","Move from signal <em>to context.</em>","Group related activity, track case status, and maintain an investigative record."],audit:["Audit trail","Every change, <em>traceable.</em>","Review the sequence of recorded workspace writes and investigation updates."]};
function navigate(view) {if(!copy[view])return;state.view=view;document.querySelectorAll(".view").forEach(p=>p.hidden=p.id!==`view-${view}`);document.querySelectorAll(".nav-link").forEach(b=>{b.classList.toggle("active",b.dataset.view===view);if(b.dataset.view===view)b.setAttribute("aria-current","page");else b.removeAttribute("aria-current");});$("crumb").textContent=copy[view][0];$("headline").innerHTML=copy[view][1];$("subhead").textContent=copy[view][2];window.scrollTo({top:0,behavior:matchMedia("(prefers-reduced-motion: reduce)").matches?"auto":"smooth"});}
function openDialog(id){$(id).showModal();}function closeDialog(id){$(id).close();}
async function saveTransaction(e){e.preventDefault();const f=e.currentTarget,d=Object.fromEntries(new FormData(f).entries());d.amount=Number(d.amount);d.occurred_at=new Date().toISOString();$("transaction-error").textContent="";try{await api("/api/transactions",{method:"POST",body:JSON.stringify(d)});f.reset();closeDialog("transaction-dialog");toast("Transaction saved and risk-scored.");await load();}catch(err){$("transaction-error").textContent=err.message;}}
async function saveCase(e){e.preventDefault();const f=e.currentTarget,d=Object.fromEntries(new FormData(f).entries());d.transaction_ids=[...new Set(d.transaction_ids.split(",").map(x=>x.trim()).filter(Boolean))];d.risk_score=Number(d.risk_score);$("case-error").textContent="";try{await api("/api/cases",{method:"POST",body:JSON.stringify(d)});f.reset();closeDialog("case-dialog");toast("Investigation case created.");await load();navigate("cases");}catch(err){$("case-error").textContent=err.message;}}
function showTransactionDetails(transactionId) {
  const item = state.transactions.find(x => x.id === transactionId);
  if (!item) return;
  const signals = item.signals?.length ? item.signals.map(signal => `<li><div><b>${esc(signal.label)}</b><span class="signal-points">+${signal.points} pts</span></div><p>${esc(signal.explanation)}</p></li>`).join("") : '<li class="no-signals">No configured risk rule matched this transaction.</li>';
  $("transaction-detail-content").innerHTML = `<div class="detail-grid"><div><small>TRANSACTION REFERENCE</small><b>${esc(item.id)}</b></div><div><small>AMOUNT</small><b>${esc(cash(item.amount,item.currency))}</b></div><div><small>SENDER</small><b>${esc(item.sender_account)}</b></div><div><small>RECEIVER</small><b>${esc(item.receiver_account)}</b></div><div><small>CHANNEL</small><b>${esc(item.channel)}</b></div><div><small>OCCURRED AT</small><b>${esc(when(item.occurred_at))}</b></div><div><small>RISK SCORE</small><b><span class="risk-pill ${riskClass(item.risk_score)}">${item.risk_score}/100 · ${esc(item.risk_level)}</span></b></div></div><div class="signal-heading">EXPLAINABLE RISK SIGNALS</div><ul class="signal-list">${signals}</ul><p class="detail-disclaimer">These are rule contributions from the available dataset. They prioritise review and do not establish fraud.</p>`;
  openDialog("transaction-detail-dialog");
}
function editCaseNotes(caseId) {
  const item = state.cases.find(x => x.id === caseId);
  if (!item) return;
  $("notes-case-id").value = item.id;
  $("case-notes").value = item.notes || "";
  $("notes-error").textContent = "";
  openDialog("case-notes-dialog");
}
async function saveCaseNotes(event) {
  event.preventDefault();
  const id = $("notes-case-id").value;
  try {
    await api(`/api/cases/${encodeURIComponent(id)}`, {method:"PATCH", body:JSON.stringify({notes:$("case-notes").value})});
    closeDialog("case-notes-dialog"); toast("Investigation notes updated."); await load(); navigate("cases");
  } catch (error) { $("notes-error").textContent = error.message; }
}
async function exportCsv(){try{const r=await fetch("/api/export.csv",{headers:keyHeaders()});if(!r.ok)throw new Error(r.status===401?"A valid API key is required.":"Unable to export data.");const url=URL.createObjectURL(await r.blob()),a=document.createElement("a");a.href=url;a.download="frail-transactions.csv";document.body.append(a);a.click();a.remove();URL.revokeObjectURL(url);}catch(e){toast(e.message,true);}}
document.querySelectorAll("[data-view]").forEach(b=>b.addEventListener("click",()=>navigate(b.dataset.view)));
$("refresh").addEventListener("click",load);$("export").addEventListener("click",exportCsv);$("add-transaction").addEventListener("click",()=>openDialog("transaction-dialog"));$("new-case").addEventListener("click",()=>openDialog("case-dialog"));$("transaction-form").addEventListener("submit",saveTransaction);$("case-form").addEventListener("submit",saveCase);$("case-notes-form").addEventListener("submit",saveCaseNotes);
$("search").addEventListener("input",filterTransactions);$("risk-filter").addEventListener("change",filterTransactions);
document.querySelectorAll("[data-close]").forEach(b=>b.addEventListener("click",()=>closeDialog(b.dataset.close)));
$("case-rows").addEventListener("change",async e=>{const s=e.target.closest("[data-case]");if(!s)return;try{await api(`/api/cases/${encodeURIComponent(s.dataset.case)}`,{method:"PATCH",body:JSON.stringify({status:s.value})});toast("Case status updated.");await load();navigate("cases");}catch(err){toast(err.message,true);}});
document.addEventListener("click",async e=>{
  const detail=e.target.closest("[data-details]"); if(detail){showTransactionDetails(detail.dataset.details);return;}
  const notes=e.target.closest("[data-case-notes]"); if(notes){editCaseNotes(notes.dataset.caseNotes);return;}
  const b=e.target.closest("[data-copy]"); if(!b)return;
  try{await navigator.clipboard.writeText(b.dataset.copy);toast("Full transaction ID copied.");}catch{toast("Clipboard access is unavailable.",true);}
});
$("apply-key").addEventListener("click",async()=>{const value=$("api-key").value.trim();if(value)sessionStorage.setItem("frail_api_key",value);else sessionStorage.removeItem("frail_api_key");$("api-key").value="";toast("API key updated for this browser session.");await load();});
$("api-key").addEventListener("keydown",e=>{if(e.key==="Enter"){e.preventDefault();$("apply-key").click();}});
if(sessionStorage.getItem("frail_api_key"))$("api-key").value=sessionStorage.getItem("frail_api_key");load();
