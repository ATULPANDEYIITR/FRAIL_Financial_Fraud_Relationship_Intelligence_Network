"use strict";
const $ = (id) => document.getElementById(id);
const state = { view: "overview", summary: null, transactions: [], network: {nodes:[],edges:[],component_count:0}, cases: [], audit: [], settings: {}, advanced: null, auth: null };
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const fmt = (v) => new Intl.NumberFormat(undefined,{maximumFractionDigits:0}).format(v || 0);
const cash = (v,c="INR") => { try { return new Intl.NumberFormat(undefined,{style:"currency",currency:c,maximumFractionDigits:0}).format(v || 0); } catch { return `${c} ${fmt(v)}`; } };
const when = (v) => { const d = new Date(v); return Number.isNaN(d.getTime()) ? "—" : new Intl.DateTimeFormat(undefined,{month:"short",day:"2-digit",hour:"2-digit",minute:"2-digit"}).format(d); };
const riskClass = (v) => v >= 70 ? "risk-high" : v >= 40 ? "risk-medium" : "risk-low";
function readCookie(name) {
  const prefix = encodeURIComponent(name) + "=";
  const entry = document.cookie.split(";").map(value => value.trim()).find(value => value.startsWith(prefix));
  return entry ? decodeURIComponent(entry.slice(prefix.length)) : "";
}
const keyHeaders = (method="GET") => {
  const headers = {};
  const key = sessionStorage.getItem("frail_api_key");
  if (key) headers["X-API-Key"] = key;
  if (!["GET","HEAD","OPTIONS"].includes(String(method).toUpperCase())) {
    const csrf = readCookie("frail_csrf");
    if (csrf) headers["X-CSRF-Token"] = csrf;
  }
  return headers;
};
async function api(path, options={}) {
  const res = await fetch(path,{credentials:state.settings.auth_enabled?"include":"same-origin",...options,headers:{"Content-Type":"application/json",...keyHeaders(options.method || "GET"),...(options.headers || {})}});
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
    const settings = state.settings.auth_enabled !== undefined
      ? state.settings
      : await api("/api/settings");
    const permissions=state.auth?.permissions || [];
    const canReadAudit=!settings.auth_enabled || permissions.includes("audit.read");
    const [summary,tx,network,cases,audit,advanced] = await Promise.all([
      api("/api/summary"),
      api("/api/transactions?limit=1000"),
      api("/api/network?limit=500"),
      api("/api/cases"),
      canReadAudit ? api("/api/audit?limit=100") : Promise.resolve({items:[]}),
      api("/api/analytics?days="+($("analytics-days")?.value || 30))
    ]);
    Object.assign(state,{summary,transactions:tx.items,network,cases:cases.items,audit:audit.items,settings,advanced});
    renderAuthorization();
    status(true,"All systems operational"); $("environment").textContent=settings.environment.toUpperCase()+ (settings.auth_enabled?" · NAMED USERS":settings.api_key_required?" · KEY PROTECTED":" · LOCAL MODE");
    render();
  } catch (e) { status(false,"Connection issue"); toast(e.message || "Unable to load workspace data.",true); }
  finally { $("refresh").disabled=false; }
}
function render() { renderSummary(); renderTables(); renderNetwork(); renderCases(); renderAudit(); renderAdvanced(); }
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

function renderObservedPath(result) {
  if (!result.found) {
    $("path-results").innerHTML = `<div class="path-empty"><b>No path returned</b><span>${esc(result.reason)}</span></div>`;
    return;
  }
  const chain = result.path.map(account => `<span>${esc(account)}</span>`).join('<i>→</i>');
  const edges = result.edges.map((edge,index) => {
    const volume = Object.entries(edge.volume_by_currency || {}).map(([currency,value]) => cash(value,currency)).join(" · ") || "—";
    const transactions = (edge.transaction_ids || []).map(id => `<button class="related-ref" type="button" data-details="${esc(id)}" title="Inspect transaction">${esc(id.slice(0,8))}</button>`).join("");
    return `<article class="path-edge"><div class="path-edge-head"><b>${index+1}. ${esc(edge.source)} <span>→</span> ${esc(edge.target)}</b><span class="risk-pill ${riskClass(edge.max_risk_score)}">Max risk ${edge.max_risk_score}/100</span></div><div class="path-edge-meta"><span>${fmt(edge.transaction_count)} transfer(s)</span><span>${esc(volume)}</span><span>Avg risk ${edge.average_risk_score}/100</span></div><div class="related-transactions"><small>RECORDS</small>${transactions || '<span class="muted">No transaction references</span>'}${edge.transaction_ids_truncated?'<small>Additional records omitted</small>':''}</div></article>`;
  }).join("");
  $("path-results").innerHTML = `<div class="path-result-head"><div><b>${result.hop_count} hop shortest path</b><span>${fmt(result.accounts_explored)} accounts explored · BFS</span></div><span class="tag">OBSERVED ONLY</span></div><div class="path-chain">${chain}</div><div class="path-edge-list">${edges}</div><p class="path-disclaimer">${esc(result.interpretation)}</p>`;
}
async function findObservedPath(event) {
  event.preventDefault();
  const source=$("path-source").value.trim(), target=$("path-target").value.trim(), depth=$("path-depth").value;
  if (source.toLowerCase()===target.toLowerCase()) { $("path-results").textContent="Source and target must be different accounts."; return; }
  $("find-path").disabled=true;
  $("path-results").textContent="Searching observed account relationships…";
  try {
    const query=new URLSearchParams({source,target,max_depth:depth});
    const result=await api("/api/network/path?"+query.toString());
    renderObservedPath(result);
  } catch(error) { $("path-results").textContent=error.message; }
  finally { $("find-path").disabled=false; }
}
function accountDetail(n) {
  const inbound=state.transactions.filter(x=>x.receiver_account===n.id),outbound=state.transactions.filter(x=>x.sender_account===n.id),vol=Object.entries(n.volume_by_currency||{});
  const volume=vol.length===1?cash(vol[0][1],vol[0][0]):`${vol.length} currencies`;
  $("account-detail").innerHTML=`<div class="account-card"><div class="account-name"><b>${esc(n.id)}</b><small>Observed in current transaction dataset</small></div><div class="account-stat"><b>${fmt(n.connections)}</b><span>Connected accounts</span></div><div class="account-stat"><b>${fmt(n.transaction_count)}</b><span>Linked transactions</span></div><div class="account-stat"><b>${esc(volume)}</b><span>Observed volume</span></div><div class="account-stat"><b>${n.max_risk}/100</b><span>Maximum linked risk</span></div><div class="account-stat"><b>${inbound.length} / ${outbound.length}</b><span>Inbound / outbound</span></div></div>`;
}
function renderAdvanced() {
  const a=state.advanced;
  if(!a)return;
  $("adv-accounts").textContent=fmt(a.network_intelligence.unique_account_count);
  $("adv-pagerank").textContent=fmt(a.network_intelligence.centrality.length);
  $("adv-pass-through").textContent=fmt(a.flow_patterns.rapid_pass_through_count);
  $("adv-hhi").textContent=fmt(a.concentration.sender_count_hhi);
  $("adv-window").textContent=`Last ${a.lookback_days} days`;
  renderTrend(a.trends);
  $("driver-rows").innerHTML=a.risk_drivers.length?a.risk_drivers.slice(0,10).map(d=>`<tr><td><b>${esc(d.label)}</b><br><span class="ref">${esc(d.code)}</span></td><td>${fmt(d.occurrences)}</td><td>${fmt(d.point_contribution)}</td><td>${fmt(d.share_percent)}%</td></tr>`).join(""):'<tr><td colspan="4" class="muted">No signals in this dataset.</td></tr>';
  $("centrality-rows").innerHTML=a.network_intelligence.centrality.slice(0,12).map(n=>`<tr><td><button class="account-link" data-account="${esc(n.account_id)}">${esc(n.account_id)}</button></td><td>${fmt(n.inbound_transactions)}</td><td>${fmt(n.outbound_transactions)}</td><td>${(n.pagerank*100).toFixed(2)}%</td></tr>`).join("")||'<tr><td colspan="4" class="muted">No account relationships found.</td></tr>';
  $("pattern-grid").innerHTML=[
    ["Rapid pass-through",a.flow_patterns.rapid_pass_through_count,"Comparable funds received and re-sent within 30 minutes."],
    ["Fan-in bursts",a.flow_patterns.fan_in_burst_count,"Several distinct senders transfer to one recipient within an hour."],
    ["Fan-out bursts",a.flow_patterns.fan_out_burst_count,"One sender transfers to several recipients within an hour."],
    ["Circular paths",a.flow_patterns.circular_flow_count,"Transactions close a previously observed short directed path."]
  ].map(([label,value,description])=>`<article class="pattern-card"><b>${fmt(value)}</b><strong>${esc(label)}</strong><p>${esc(description)}</p></article>`).join("");
  const concentration=a.concentration;
  $("concentration-content").innerHTML=`<div class="concentration-score"><b>${fmt(concentration.sender_count_hhi)}</b><span>Sender count HHI</span><small>0–10,000 descriptive index</small></div><div class="currency-hhi">${Object.entries(concentration.sender_volume_hhi_by_currency||{}).map(([currency,value])=>`<div><b>${esc(currency)}</b><span>${fmt(value)} HHI</span></div>`).join("")||'<span class="muted">No volume data.</span>'}</div>`;
  $("top-senders").innerHTML=concentration.top_senders.map(n=>`<div class="top-sender"><button class="account-link" data-account="${esc(n.account_id)}">${esc(n.account_id)}</button><span>${fmt(n.transaction_count)} transfers</span><b>${fmt(n.share_percent)}%</b></div>`).join("")||'<span class="muted">No sender data.</span>';
  $("analytics-method").textContent=a.network_intelligence.centrality_method+" · UTC daily buckets · amounts separated by currency";
}
function renderTrend(rows) {
  const target=$("trend-chart");
  if(!rows.length){target.innerHTML='<div class="empty">No transactions in this time window.</div>';return;}
  const width=920,height=235,pad={left:35,right:20,top:18,bottom:34};
  const max=Math.max(...rows.map(x=>x.transaction_count),1);
  const x=i=>pad.left+(rows.length===1?0:i*(width-pad.left-pad.right)/(rows.length-1));
  const y=v=>height-pad.bottom-(v/max)*(height-pad.top-pad.bottom);
  const points=rows.map((d,i)=>`${x(i)},${y(d.transaction_count)}`).join(" ");
  const flagged=rows.map((d,i)=>`${x(i)},${y(d.flagged_count)}`).join(" ");
  const labels=rows.filter((_,i)=>i===0||i===rows.length-1||i%Math.max(1,Math.floor(rows.length/5))===0).map(d=>`<text x="${x(rows.indexOf(d))}" y="${height-8}" text-anchor="middle" fill="#7f91af" font-size="10">${esc(d.date.slice(5))}</text>`).join("");
  target.innerHTML=`<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="Daily transaction and flagged transaction counts"><line x1="${pad.left}" y1="${y(max)}" x2="${width-pad.right}" y2="${y(max)}" stroke="#30415e" stroke-dasharray="4 5"/><line x1="${pad.left}" y1="${y(max/2)}" x2="${width-pad.right}" y2="${y(max/2)}" stroke="#253651" stroke-dasharray="4 5"/><polyline points="${points}" fill="none" stroke="#78a9ff" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/><polyline points="${flagged}" fill="none" stroke="#ed6370" stroke-width="2" stroke-dasharray="5 4" stroke-linejoin="round" stroke-linecap="round"/>${rows.map((d,i)=>`<circle cx="${x(i)}" cy="${y(d.transaction_count)}" r="3.2" fill="#78a9ff"><title>${esc(d.date)}: ${d.transaction_count} transactions</title></circle>`).join("")}${labels}</svg>`;
}
async function showDossier(accountId) {
  $("dossier-content").innerHTML='<span class="muted">Loading account dossier…</span>';
  try {
    const p=await api("/api/accounts/"+encodeURIComponent(accountId));
    const a=p.account;
    const currencies=(items)=>Object.entries(items||{}).map(([c,v])=>`${esc(c)} ${fmt(v)}`).join(" · ")||"—";
    $("dossier-content").innerHTML=`<div class="dossier-head"><div><small>ACCOUNT ID</small><b>${esc(a.id)}</b></div><div><small>MAX LINKED RISK</small><b><span class="risk-pill ${riskClass(a.max_linked_risk)}">${a.max_linked_risk}/100</span></b></div><div><small>AVERAGE LINKED RISK</small><b>${a.average_linked_risk}/100</b></div><div><small>UNIQUE COUNTERPARTIES</small><b>${fmt(a.unique_counterparties)}</b></div></div><div class="dossier-volumes"><div><small>INBOUND VOLUME BY CURRENCY</small><b>${currencies(a.inbound_volume_by_currency)}</b></div><div><small>OUTBOUND VOLUME BY CURRENCY</small><b>${currencies(a.outbound_volume_by_currency)}</b></div></div><div class="dossier-subhead">COUNTERPARTY EXPOSURE</div><div class="counterparty-list">${p.counterparties.map(c=>`<div><button class="account-link" data-account="${esc(c.account_id)}">${esc(c.account_id)}</button><span>${fmt(c.transaction_count)} links</span><b>${c.risk_max}/100</b></div>`).join("")||'<span class="muted">No counterparties.</span>'}</div><div class="dossier-subhead">RECENT LINKED TRANSACTIONS</div><div class="dossier-transactions">${p.recent_transactions.slice(0,8).map(t=>`<div><span>${esc(t.sender_account)} → ${esc(t.receiver_account)}</span><b>${esc(cash(t.amount,t.currency))}</b><small>${esc(when(t.occurred_at))}</small></div>`).join("")}</div>`;
    $("dossier-panel").scrollIntoView({behavior:matchMedia("(prefers-reduced-motion: reduce)").matches?"auto":"smooth",block:"nearest"});
  } catch(e) { $("dossier-content").textContent=e.message; }
}
function renderCases() {
  const counts={open:0,investigating:0,closed:0};state.cases.forEach(c=>counts[c.status]=(counts[c.status]||0)+1);
  $("case-summary").innerHTML=[["Open cases",counts.open],["Under investigation",counts.investigating],["Closed cases",counts.closed]].map(([l,n])=>`<div class="case-card"><b>${fmt(n)}</b><span>${l}</span></div>`).join("");
  const role=state.auth?.role || "admin", userId=state.auth?.id;
  const canSetStatus=["admin","investigator"].includes(role);
  const canEditNotes=["admin","investigator"].includes(role) || (!state.settings.auth_enabled) ||
    (role==="analyst" && state.cases.some(c=>c.created_by===userId));
  $("case-rows").innerHTML=state.cases.length?state.cases.map(c=>{
    const ownNote=role==="analyst" && c.created_by===userId;
    const canNote=canEditNotes && (role!=="analyst" || ownNote);
    const statusControl=canSetStatus
      ? `<label class="sr-only" for="status-${esc(c.id)}">Case status</label><select class="action-select" id="status-${esc(c.id)}" data-case="${esc(c.id)}"><option value="open" ${c.status==="open"?"selected":""}>Open</option><option value="investigating" ${c.status==="investigating"?"selected":""}>Investigating</option><option value="closed" ${c.status==="closed"?"selected":""}>Closed</option></select>`
      : "";
    const notesButton=canNote?`<button class="link-btn" type="button" data-case-notes="${esc(c.id)}">Notes</button>`:"";
    return `<tr><td><b>${esc(c.title)}</b><br><span class="ref">${esc(c.id.slice(0,8))}</span><br><small>By ${esc(c.created_by_username || "legacy analyst")}</small></td><td><span class="risk-pill ${riskClass(c.risk_score)}">${c.risk_score}/100</span></td><td>${c.transaction_ids.length} linked</td><td><span class="status-pill status-${esc(c.status)}">${esc(c.status)}</span></td><td class="time">${esc(when(c.updated_at))}</td><td>${statusControl}${notesButton}<button class="link-btn" type="button" data-case-export="${esc(c.id)}">Evidence pack</button></td></tr>`;
  }).join(""):'<tr><td colspan="6" class="muted">No investigations yet. Create a case to start tracking review activity.</td></tr>';
}
function renderAudit() {
  $("recent-audit").innerHTML=state.audit.slice(0,5).map(a=>`<div class="activity-item"><span class="activity-icon">${a.action.includes("case")?"▤":"⇄"}</span><div><b>${esc(a.action.replaceAll("."," "))}</b><p>${esc(a.entity_type)} · ${esc(a.entity_id.slice(0,8))}</p><small>${esc(when(a.created_at))}</small></div></div>`).join("")||'<span class="muted">No activity recorded.</span>';
  $("audit-rows").innerHTML=state.audit.map(a=>`<tr><td><b>${esc(a.action)}</b></td><td>${esc(a.entity_type)} <span class="ref">${esc(a.entity_id.slice(0,8))}</span></td><td>${esc(a.actor)}</td><td>${esc(JSON.stringify(a.detail))}</td><td class="time">${esc(when(a.created_at))}</td><td class="ref" title="${esc(a.event_hash||"")}">${esc((a.event_hash||"").slice(0,12))}</td></tr>`).join("")||'<tr><td colspan="5" class="muted">No audit events.</td></tr>';
}
const copy={overview:["Overview","See the connections.<br><em>Understand the risk.</em>","A connected view of transaction activity, explainable risk signals, and investigative context."],transactions:["Transactions","Transaction <em>intelligence.</em>","Search the activity, understand why a record was prioritised, and preserve the evidence trail."],network:["Relationship network","Follow the <em>relationships.</em>","Explore observed account-to-account links and identify connected activity for analyst review."],intelligence:["Advanced intelligence","See the <em>patterns.</em>","Analyse temporal behaviours, network influence, sender concentration, and linked-account evidence."],cases:["Investigations","Move from signal <em>to context.</em>","Group related activity, track case status, and maintain an investigative record."],audit:["Audit trail","Every change, <em>traceable.</em>","Review the sequence of recorded workspace writes and investigation updates."]}
function navigate(view) {if(!copy[view])return;state.view=view;document.querySelectorAll(".view").forEach(p=>p.hidden=p.id!==`view-${view}`);document.querySelectorAll(".nav-link").forEach(b=>{b.classList.toggle("active",b.dataset.view===view);if(b.dataset.view===view)b.setAttribute("aria-current","page");else b.removeAttribute("aria-current");});$("crumb").textContent=copy[view][0];$("headline").innerHTML=copy[view][1];$("subhead").textContent=copy[view][2];window.scrollTo({top:0,behavior:matchMedia("(prefers-reduced-motion: reduce)").matches?"auto":"smooth"});}
function openDialog(id){const dialog=$(id);if(!dialog.open)dialog.showModal();}function closeDialog(id){const dialog=$(id);if(dialog.open)dialog.close();}
async function saveTransaction(e){e.preventDefault();const f=e.currentTarget,d=Object.fromEntries(new FormData(f).entries());d.amount=Number(d.amount);d.occurred_at=new Date().toISOString();$("transaction-error").textContent="";try{await api("/api/transactions",{method:"POST",body:JSON.stringify(d)});f.reset();closeDialog("transaction-dialog");toast("Transaction saved and risk-scored.");await load();}catch(err){$("transaction-error").textContent=err.message;}}
async function saveCase(e){e.preventDefault();const f=e.currentTarget,d=Object.fromEntries(new FormData(f).entries());d.transaction_ids=[...new Set(d.transaction_ids.split(",").map(x=>x.trim()).filter(Boolean))];d.risk_score=Number(d.risk_score);$("case-error").textContent="";try{await api("/api/cases",{method:"POST",body:JSON.stringify(d)});f.reset();closeDialog("case-dialog");toast("Investigation case created.");await load();navigate("cases");}catch(err){$("case-error").textContent=err.message;}}
async function showTransactionDetails(transactionId) {
  let item = state.transactions.find(x => x.id === transactionId);
  if (!item) {
    try {
      const response = await api("/api/transactions?q=" + encodeURIComponent(transactionId) + "&limit=5");
      item = response.items.find(x => x.id === transactionId);
    } catch (error) { toast(error.message, true); return; }
  }
  if (!item) { toast("The linked transaction is not available in the current analysis window.", true); return; }
  const signals = item.signals?.length ? item.signals.map(signal => {
    const related = (signal.related_transaction_ids || []).map(id => `<button type="button" class="related-ref" data-details="${esc(id)}">${esc(id.slice(0, 8))}</button>`).join(" ");
    return `<li><div><b>${esc(signal.label)}</b><span class="signal-points">+${signal.points} pts</span></div><p>${esc(signal.explanation)}</p>${related ? `<div class="related-transactions"><small>LINKED EVIDENCE</small>${related}</div>` : ""}</li>`;
  }).join("") : '<li class="no-signals">No configured risk rule matched this transaction.</li>';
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
async function exportCsv(){try{const r=await fetch("/api/export.csv",{headers:keyHeaders("GET")});if(!r.ok)throw new Error(r.status===401?"A valid API key is required.":"Unable to export data.");const url=URL.createObjectURL(await r.blob()),a=document.createElement("a");a.href=url;a.download="frail-transactions.csv";document.body.append(a);a.click();a.remove();URL.revokeObjectURL(url);}catch(e){toast(e.message,true);}}
document.querySelectorAll("[data-view]").forEach(b=>b.addEventListener("click",()=>navigate(b.dataset.view)));
$("verify-audit").addEventListener("click",async()=>{
  $("audit-integrity").textContent="Verifying…";
  $("audit-integrity").className="integrity-status";
  try{
    const result=await api("/api/audit/verify");
    $("audit-integrity").textContent=result.valid?`Chain valid · ${fmt(result.events_checked)} events`:`Integrity mismatch · ${esc(result.first_invalid_event_id||"unknown")}`;
    $("audit-integrity").className="integrity-status "+(result.valid?"valid":"invalid");
  }catch(error){$("audit-integrity").textContent=error.message;$("audit-integrity").className="integrity-status invalid";}
});
async function downloadCaseEvidence(caseId){
  try{
    const pack=await api(`/api/cases/${encodeURIComponent(caseId)}/evidence.json`);
    const blob=new Blob([JSON.stringify(pack,null,2)],{type:"application/json"});
    const url=URL.createObjectURL(blob),link=document.createElement("a");
    link.href=url;link.download=`FRAIL-case-${caseId.slice(0,8)}-evidence.json`;
    document.body.append(link);link.click();link.remove();URL.revokeObjectURL(url);
    toast("Case evidence pack downloaded. Verify its SHA-256 digest before relying on the snapshot.");
  }catch(error){toast(error.message,true);}
}
$("refresh").addEventListener("click",load);$("export").addEventListener("click",exportCsv);$("analytics-days").addEventListener("change",async()=>{try{state.advanced=await api("/api/analytics?days="+$("analytics-days").value);renderAdvanced();}catch(e){toast(e.message,true);}});$("add-transaction").addEventListener("click",()=>openDialog("transaction-dialog"));$("new-case").addEventListener("click",()=>openDialog("case-dialog"));$("transaction-form").addEventListener("submit",saveTransaction);$("case-form").addEventListener("submit",saveCase);$("case-notes-form").addEventListener("submit",saveCaseNotes);
$("path-form").addEventListener("submit",findObservedPath);
$("search").addEventListener("input",filterTransactions);$("risk-filter").addEventListener("change",filterTransactions);
$("csv-file").addEventListener("change",async event=>{
  const file=event.target.files?.[0]; if(!file)return;
  if(file.size>2_000_000){toast("CSV file exceeds the 2 MB limit.",true);event.target.value="";return;}
  try{
    const content=await file.text();
    const result=await api("/api/transactions/import.csv",{method:"POST",headers:{"Content-Type":"text/csv"},body:content});
    toast(`Imported ${fmt(result.created_count)} transactions.`);
    await load();navigate("transactions");
  }catch(error){toast(error.message,true);}
  finally{event.target.value="";}
});
document.querySelectorAll("[data-close]").forEach(b=>b.addEventListener("click",()=>closeDialog(b.dataset.close)));
$("case-rows").addEventListener("change",async e=>{const s=e.target.closest("[data-case]");if(!s)return;try{await api(`/api/cases/${encodeURIComponent(s.dataset.case)}`,{method:"PATCH",body:JSON.stringify({status:s.value})});toast("Case status updated.");await load();navigate("cases");}catch(err){toast(err.message,true);}});
document.addEventListener("click",async e=>{
  const dossier=e.target.closest("[data-account]"); if(dossier){showDossier(dossier.dataset.account);return;}
  const detail=e.target.closest("[data-details]"); if(detail){showTransactionDetails(detail.dataset.details);return;}
  const exportButton=e.target.closest("[data-case-export]"); if(exportButton){downloadCaseEvidence(exportButton.dataset.caseExport);return;}
  const notes=e.target.closest("[data-case-notes]"); if(notes){editCaseNotes(notes.dataset.caseNotes);return;}
  const b=e.target.closest("[data-copy]"); if(!b)return;
  try{await navigator.clipboard.writeText(b.dataset.copy);toast("Full transaction ID copied.");}catch{toast("Clipboard access is unavailable.",true);}
});
$("apply-key").addEventListener("click",async()=>{const value=$("api-key").value.trim();if(value)sessionStorage.setItem("frail_api_key",value);else sessionStorage.removeItem("frail_api_key");$("api-key").value="";toast("API key updated for this browser session.");await load();});
$("api-key").addEventListener("keydown",e=>{if(e.key==="Enter"){e.preventDefault();$("apply-key").click();}});
function renderAuthorization() {
  const enabled=Boolean(state.settings.auth_enabled);
  $("key-entry").hidden=enabled;
  $("auth-user-area").hidden=!enabled || !state.auth;
  $("admin-users-button").hidden=!enabled || state.auth?.role!=="admin";
  $("auth-display-name").textContent=state.auth?.display_name || state.auth?.username || "User";
  $("auth-role").textContent=(state.auth?.role || "").toUpperCase();
  const permissions=state.auth?.permissions || [];
  $("add-transaction").hidden=enabled && !permissions.includes("transaction.create");
  $("new-case").hidden=enabled && !permissions.includes("case.create");
  $("export").hidden=enabled && !permissions.includes("transaction.export");
  $("verify-audit").hidden=enabled && !permissions.includes("audit.verify");
  const csvInput=$("csv-file");
  const uploadLabel=document.querySelector('.upload-label[for="csv-file"]');
  if(uploadLabel) uploadLabel.hidden=enabled && !permissions.includes("transaction.create");
  if(csvInput) csvInput.disabled=enabled && !permissions.includes("transaction.create");
  document.querySelectorAll('.nav-link[data-view="audit"]').forEach(button=>{
    button.hidden=enabled && !permissions.includes("audit.read");
  });
}
async function initializeAuthentication() {
  try {
    state.settings=await api("/api/settings");
    if (state.settings.auth_enabled) {
      try {
        const session=await api("/api/auth/me");
        state.auth=session.user;
        renderAuthorization();
        await load();
      } catch {
        state.auth=null;
        renderAuthorization();
        status(false,"Sign in required");
        if(!$("login-dialog").open)$("login-dialog").showModal();
      }
    } else {
      renderAuthorization();
      if(sessionStorage.getItem("frail_api_key"))$("api-key").value=sessionStorage.getItem("frail_api_key");
      await load();
    }
  } catch(error) {
    status(false,"Connection issue");
    toast(error.message || "Unable to connect to FRAIL.",true);
  }
}
$("login-form").addEventListener("submit",async event=>{
  event.preventDefault();
  const form=event.currentTarget, values=Object.fromEntries(new FormData(form).entries());
  $("login-error").textContent="";
  try {
    const result=await api("/api/auth/login",{method:"POST",body:JSON.stringify(values)});
    state.auth=result.user;
    form.reset();
    closeDialog("login-dialog");
    renderAuthorization();
    toast("Signed in as "+result.user.username+".");
    await load();
  } catch(error) { $("login-error").textContent=error.message; }
});
$("logout-button").addEventListener("click",async()=>{
  try {
    await api("/api/auth/logout",{method:"POST",body:"{}"});
  } catch(error) { toast(error.message,true); return; }
  state.auth=null;
  state.cases=[];state.audit=[];state.transactions=[];state.summary=null;
  renderAuthorization();
  status(false,"Signed out");
  if(!$("login-dialog").open)$("login-dialog").showModal();
});
$("change-password-button").addEventListener("click",()=>openDialog("change-password-dialog"));
$("change-password-form").addEventListener("submit",async event=>{
  event.preventDefault();
  const form=event.currentTarget,values=Object.fromEntries(new FormData(form).entries());
  $("password-change-error").textContent="";
  try {
    await api("/api/auth/change-password",{method:"POST",body:JSON.stringify(values)});
    form.reset();closeDialog("change-password-dialog");toast("Password updated. Other sessions were signed out.");
  } catch(error) {$("password-change-error").textContent=error.message;}
});
async function refreshAdminUsers() {
  const data=await api("/api/admin/users");
  $("admin-user-rows").innerHTML=data.items.map(user=>`<tr>
    <td><b>${esc(user.display_name)}</b><br><span class="ref">${esc(user.username)}</span></td>
    <td><select data-user-role="${esc(user.id)}" aria-label="Role for ${esc(user.username)}">
      <option value="admin" ${user.role==="admin"?"selected":""}>Admin</option>
      <option value="investigator" ${user.role==="investigator"?"selected":""}>Investigator</option>
      <option value="analyst" ${user.role==="analyst"?"selected":""}>Analyst</option>
      <option value="viewer" ${user.role==="viewer"?"selected":""}>Viewer</option>
    </select></td>
    <td>${user.is_active?"Active":"Disabled"}</td>
    <td>${esc(user.last_login_at?when(user.last_login_at):"Never")}</td>
    <td><button class="link-btn" data-user-save="${esc(user.id)}" type="button">Save</button>
      <button class="link-btn" data-user-toggle="${esc(user.id)}" data-active="${user.is_active}" type="button">${user.is_active?"Disable":"Enable"}</button></td>
  </tr>`).join("") || '<tr><td colspan="5" class="muted">No users found.</td></tr>';
}
$("admin-users-button").addEventListener("click",async()=>{
  try { await refreshAdminUsers();openDialog("admin-users-dialog"); }
  catch(error){toast(error.message,true);}
});
$("admin-user-form").addEventListener("submit",async event=>{
  event.preventDefault();
  const form=event.currentTarget,values=Object.fromEntries(new FormData(form).entries());
  $("admin-user-error").textContent="";
  try {
    await api("/api/admin/users",{method:"POST",body:JSON.stringify(values)});
    form.reset();toast("Named user created.");await refreshAdminUsers();
  } catch(error) {$("admin-user-error").textContent=error.message;}
});
$("admin-user-rows").addEventListener("click",async event=>{
  const save=event.target.closest("[data-user-save]");
  const toggle=event.target.closest("[data-user-toggle]");
  if(save){
    const id=save.dataset.userSave,role=document.querySelector(`[data-user-role="${CSS.escape(id)}"]`)?.value;
    try { await api("/api/admin/users/"+encodeURIComponent(id),{method:"PATCH",body:JSON.stringify({role})});toast("User role updated.");await refreshAdminUsers(); }
    catch(error){toast(error.message,true);}
  } else if(toggle){
    const id=toggle.dataset.userToggle,active=toggle.dataset.active!=="true";
    try { await api("/api/admin/users/"+encodeURIComponent(id),{method:"PATCH",body:JSON.stringify({is_active:active})});toast("User access updated.");await refreshAdminUsers(); }
    catch(error){toast(error.message,true);}
  }
});
initializeAuthentication();
