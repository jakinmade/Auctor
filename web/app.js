const $ = id => document.getElementById(id);
const pounds = minor => new Intl.NumberFormat("en-GB",{style:"currency",currency:"GBP"}).format(minor/100);
const esc = value => String(value).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
let dashboard = null;

async function api(path, options={}) {
  const response = await fetch(path,{...options,headers:{"Content-Type":"application/json",...(options.headers||{})}});
  const payload = await response.json();
  if(!response.ok) throw new Error(payload.detail || "The request could not be completed.");
  return payload;
}
function renderDecisions(rows) {
  $("decision-count").textContent = rows.length;
  if(!rows.length) { $("decision-table").innerHTML='<tr><td colspan="6" class="empty">No decisions yet. Assess an action to begin.</td></tr>'; return; }
  $("decision-table").innerHTML=rows.map(row=>{
    const agent=dashboard.agents.find(a=>a.id===row.agent_id)?.name||row.agent_id;
    const time=new Date(row.created_at).toLocaleTimeString("en-GB",{hour:"2-digit",minute:"2-digit"});
    return '<tr><td>'+time+'</td><td>'+esc(agent)+'</td><td>'+esc(row.supplier)+'</td><td>'+pounds(row.amount_minor)+'</td><td><span class="decision-chip '+row.outcome+'">'+row.outcome+'</span></td><td>'+esc(row.reason_code)+'</td></tr>';
  }).join("");
}
function renderDashboard(data) {
  dashboard=data;
  $("agent-count").textContent=data.agents.length;
  $("rule-count").textContent=data.rules.length;
  $("total-exposure").textContent=pounds(data.supplier_exposure.reduce((sum,row)=>sum+row.current_minor,0));
  $("agent-list").innerHTML=data.agents.map(agent=>{
    const active=agent.status==="ACTIVE"&&agent.mandate_status==="ACTIVE";
    return '<div class="agent-row"><div class="agent-info"><div class="agent-icon">◇</div><div><div class="agent-name">'+esc(agent.name)+'</div><div class="agent-id">'+esc(agent.id)+' · up to '+pounds(agent.max_action_minor)+' per action</div></div></div><span class="status '+(active?'active':'revoked')+'">'+(active?'Active':'Revoked')+'</span></div>';
  }).join("");
  $("exposure-list").innerHTML=data.supplier_exposure.map(row=>{
    const pct=Math.min(100,row.current_minor/row.limit_minor*100);
    return '<div><div class="exposure-row-top"><strong>'+esc(row.supplier)+'</strong><span>'+pounds(row.current_minor)+' of '+pounds(row.limit_minor)+'</span></div><div class="track"><div class="fill '+(pct>=80?'high':'')+'" style="width:'+pct+'%"></div></div><div class="exposure-caption"><span>'+pct.toFixed(0)+'% of shared supplier limit used</span><span>'+pounds(row.limit_minor-row.current_minor)+' remaining</span></div></div>';
  }).join("");
  $("agent-select").innerHTML=data.agents.map(a=>'<option value="'+esc(a.id)+'">'+esc(a.name)+'</option>').join("");
  $("supplier-select").innerHTML=data.supplier_exposure.map(s=>'<option value="'+esc(s.supplier)+'">'+esc(s.supplier)+'</option>').join("");
  $("updated-at").textContent=new Date().toLocaleTimeString("en-GB",{hour:"2-digit",minute:"2-digit"});
  renderDecisions(data.recent_decisions||[]);
}
function renderResult(result) {
  const wrap=$("result-wrap");
  wrap.hidden=false; wrap.className="result-wrap "+result.outcome.toLowerCase();
  const money=value=>value===null?"Not available":pounds(value);
  wrap.innerHTML='<div class="result-top"><span class="result-outcome">'+result.outcome+'</span><span class="result-id">Decision '+esc(result.id.slice(0,8))+'</span></div><p>'+esc(result.explanation)+'</p><div class="result-impact"><span>Current exposure <strong>'+money(result.current_exposure_minor)+'</strong></span><span>After proposed action <strong>'+money(result.proposed_exposure_minor)+'</strong></span><span>Shared limit <strong>'+money(result.limit_minor)+'</strong></span></div><div class="result-foot">'+esc(result.reason_code)+' · Simulated only. No funds have been reserved or moved.</div>';
}
$("simulation-form").addEventListener("submit",async event=>{
  event.preventDefault();
  const button=$("assess-button"), amount=Number($("amount").value);
  if(!Number.isFinite(amount)||amount<=0)return;
  button.disabled=true;button.textContent="Checking…";
  try {
    const result=await api("/api/v1/simulate",{method:"POST",body:JSON.stringify({agent_id:$("agent-select").value,supplier:$("supplier-select").value,amount_minor:Math.round(amount*100),currency:"GBP"})});
    renderResult(result);
    const history=await api("/api/v1/decisions?limit=8");renderDecisions(history.items);
  } catch(error) {
    const wrap=$("result-wrap");wrap.hidden=false;wrap.className="result-wrap hold";wrap.textContent=error.message;
  } finally {button.disabled=false;button.innerHTML='Assess action <span>→</span>';}
});
async function start(){
  try {renderDashboard(await api("/api/v1/dashboard"));}
  catch(error){document.querySelector(".main").insertAdjacentHTML("afterbegin",'<div class="demo-banner"><strong>Workspace could not load:</strong> '+esc(error.message)+'</div>');}
}
start();


async function loadAssuranceProfiles() {
  const select=$("assurance-profile");
  try {
    const data=await api("/api/v1/assurance/profiles");
    select.innerHTML=data.items.map(item =>
      '<option value="'+esc(item.id)+'">'+esc(item.name)+' — '+esc(item.basis)+'</option>'
    ).join("");
    select.dataset.loaded="true";
  } catch(error) {
    select.innerHTML='<option value="">Could not load agent examples</option>';
    select.disabled=true;
  }
}

function renderAssuranceReport(report) {
  const wrap=$("assurance-result");
  const meta=report.agent||{};
  const severity=report.severity_counts||{critical:0,high:0,medium:0};
  const findings=report.findings||[];
  let source="";
  if(report.source_repository) {
    source='<a class="source-link" href="'+esc(report.source_repository)+'/commit/'+esc(report.source_commit)+'" target="_blank" rel="noopener noreferrer">View reviewed source and commit ↗</a>';
  }
  const observations=(report.control_observations||[]);
  const observationsHtml=observations.length
    ? '<div class="observation-box"><strong>Controls Auctor recognised</strong>'+observations.map(item=>'<div class="observation-item">✓ '+esc(item.detail)+'</div>').join("")+'</div>'
    : '';
  const findingsHtml=findings.length ? findings.map(item => {
    const sev=String(item.severity||"medium").toLowerCase();
    return '<article class="finding"><div class="finding-top"><span class="finding-severity '+sev+'">'+esc(sev.toUpperCase())+'</span><span class="finding-code">'+esc(item.rule_id)+'</span><span class="finding-code">PROPOSAL ONLY</span></div><h3>'+esc(item.title)+'</h3><p>'+esc(item.explanation)+'</p><p><span class="finding-label">Potential impact:</span> '+esc(item.potential_impact)+'</p><div class="finding-action"><span class="finding-label">Recommended correction</span><p>'+esc(item.recommended_correction)+'</p></div><p><span class="finding-label">How to verify:</span> '+esc(item.verify_after_change)+'</p><div class="finding-foot">No change has been made. An authorised owner must approve any correction.</div></article>';
  }).join("") : '<div class="finding"><h3>No findings detected in the supplied snapshot</h3><p>This is not a certification or a guarantee of safety. Confirm that the snapshot is complete, current and from an authenticated source.</p></div>';

  wrap.hidden=false;
  wrap.innerHTML='<div class="assurance-summary"><div><div class="assurance-agent">'+esc(meta.name||"Agent assessment")+'</div><div class="assurance-meta">'+esc(meta.platform||"")+' · '+esc(meta.environment||"")+' · '+esc(report.assessment_basis||"")+'</div><div class="assurance-meta">'+source+'</div></div><span class="assurance-status '+esc(report.assessment_status)+'">'+esc(String(report.assessment_status||"").replaceAll("_"," "))+'</span></div>'+
    '<div class="assurance-counts"><span class="count-pill critical">'+severity.critical+' critical</span><span class="count-pill high">'+severity.high+' high</span><span class="count-pill medium">'+severity.medium+' medium</span><span class="count-pill">'+findings.length+' findings</span></div>'+
    observationsHtml+'<div class="finding-list">'+findingsHtml+'</div>'+
    '<div class="assessment-caveat">'+esc(report.message||"")+' '+esc(report.important||"")+'</div>';
}

$("assurance-form").addEventListener("submit",async event=>{
  event.preventDefault();
  const button=$("assess-agent-button");
  const profileId=$("assurance-profile").value;
  if(!profileId)return;
  button.disabled=true;
  button.textContent="Inspecting…";
  try {
    const report=await api("/api/v1/assurance/assess",{method:"POST",body:JSON.stringify({profile_id:profileId})});
    renderAssuranceReport(report);
  } catch(error) {
    const wrap=$("assurance-result");
    wrap.hidden=false;wrap.className="assurance-result result-wrap hold";
    wrap.textContent=error.message;
  } finally {
    button.disabled=false;button.innerHTML='Run health check <span>→</span>';
  }
});

loadAssuranceProfiles();


$("inspect-snapshot-button").addEventListener("click",async()=>{
  const button=$("inspect-snapshot-button");
  const file=$("snapshot-file").files[0];
  if(!file){alert("Choose a JSON snapshot first.");return;}
  button.disabled=true;button.textContent="Inspecting…";
  try{
    const raw=await file.text();
    const snapshot=JSON.parse(raw);
    const report=await api("/api/v1/assurance/inspect",{method:"POST",body:JSON.stringify(snapshot)});
    renderAssuranceReport(report);
    $("assurance-result").scrollIntoView({behavior:"smooth",block:"start"});
  }catch(error){
    const wrap=$("assurance-result");wrap.hidden=false;wrap.className="assurance-result result-wrap hold";
    wrap.textContent=error instanceof SyntaxError?"The selected file is not valid JSON.":error.message;
  }finally{
    button.disabled=false;button.innerHTML='Inspect snapshot <span>→</span>';
  }
});
