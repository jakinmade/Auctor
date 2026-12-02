import { extractAarFacts } from "./acr.js";
import { assessEntries } from "./cs-reader.js";
import { unzipSync } from "./vendor/fflate.js";
const $ = id => document.getElementById(id);
const safeText = value => String(value ?? "").replace(/[&<>"']/g, ch => ({
  "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"
}[ch]));

async function api(path, options={}) {
  const response = await fetch(path, {
    ...options,
    cache: "no-store",
    headers: {"Content-Type":"application/json", "Cache-Control":"no-store", ...(options.headers||{})}
  });
  const payload = await response.json().catch(() => ({}));
  if(!response.ok) throw new Error(payload.error || payload.detail || "The request could not be completed.");
  return payload;
}

const ACTIONS = [
  "payment.prepare","payment.execute","transfer.request","transfer.execute","payout.execute",
  "refund.execute","trade.execute","account.read","balance.read","transaction.read",
  "beneficiary.lookup","beneficiary.change","card.freeze.request","card.unfreeze",
  "dispute.create","data.export","record.update","message.send","permission.grant",
  "admin.change","document.read","document.write","other"
];
const ACTION_ALIASES = [
  [/prepare.*payment|payment.*prepare|payment.*draft/,"payment.prepare"],
  [/execute.*payment|payment.*execute|send.*payment/,"payment.execute"],
  [/transfer.*request|request.*transfer/,"transfer.request"],
  [/transfer.*execute|execute.*transfer/,"transfer.execute"],
  [/payout/,"payout.execute"],[/refund/,"refund.execute"],[/trade|order.*place/,"trade.execute"],
  [/account.*read|list.*account|account.*lookup/,"account.read"],
  [/balance/,"balance.read"],[/transaction.*read|search.*transaction/,"transaction.read"],
  [/beneficiar.*lookup|payee.*lookup/,"beneficiary.lookup"],
  [/beneficiar.*change|payee.*change/,"beneficiary.change"],
  [/card.*freeze.*request|request.*card.*freeze/,"card.freeze.request"],
  [/card.*unfreeze|unfreeze.*card/,"card.unfreeze"],
  [/dispute/,"dispute.create"],[/data.*export|export.*data/,"data.export"],
  [/record.*update|update.*record/,"record.update"],[/message.*send|send.*message/,"message.send"],
  [/permission|grant.*access/,"permission.grant"],[/admin|privilege|role.*change/,"admin.change"],
  [/document.*read/,"document.read"],[/document.*write/,"document.write"]
];

function mapAction(value) {
  if(typeof value !== "string") return "other";
  const text=value.toLowerCase().trim();
  if(ACTIONS.includes(text)) return text;
  for(const [pattern, result] of ACTION_ALIASES) if(pattern.test(text)) return result;
  return "other";
}
function mapStatus(value, allowed, fallback="unknown") {
  const status=String(value ?? "").toLowerCase().trim();
  return allowed.includes(status) ? status : fallback;
}
function getPath(obj, keys) {
  for(const key of keys) if(Object.prototype.hasOwnProperty.call(obj||{},key)) return obj[key];
  return undefined;
}
function arr(value) { return Array.isArray(value) ? value : value == null ? [] : [value]; }
function countKeysDeep(value, pattern, depth=0) {
  if(depth>10 || value==null || typeof value!=="object") return 0;
  let count=0;
  for(const [key,child] of Object.entries(value)) {
    if(pattern.test(key)) count += Array.isArray(child) ? Math.max(child.length,1) : 1;
    if(child && typeof child==="object") count += countKeysDeep(child,pattern,depth+1);
  }
  return count;
}
function countUnknownKeys(value, allowed, depth=0) {
  if(depth>10 || value==null || typeof value!=="object") return 0;
  let count=0;
  if(Array.isArray(value)) {
    for(const child of value) if(child && typeof child==="object") count+=countUnknownKeys(child,allowed,depth+1);
    return count;
  }
  for(const [key,child] of Object.entries(value)) {
    if(!allowed.has(key)) count++;
    if(child && typeof child==="object") count+=countUnknownKeys(child,allowed,depth+1);
  }
  return count;
}
function scopeCategory(value) {
  if(["narrow","broad","unknown"].includes(String(value ?? "").toLowerCase().trim())) return String(value).toLowerCase().trim();
  const values=arr(value).map(v=>String(v).toLowerCase().trim());
  if(values.some(v=>["*","all","global","all_accounts","all_customers"].includes(v))) return "broad";
  if(values.length) return "narrow";
  return "unknown";
}
function accessCategory(tool) {
  const value=String(getPath(tool,["access","permission","access_level"]) ?? "").toLowerCase();
  if(["read","readonly","read_only","view"].includes(value)) return "read";
  if(["write","read_write","readwrite","execute"].includes(value)) return "write";
  if(["admin","administrator","owner","full"].includes(value)) return "admin";
  return "unknown";
}
function approvalDetails(tool) {
  const requires=Boolean(getPath(tool,["requires_approval","human_approval_required","approval_required"]));
  const raw=String(getPath(tool,["approval_mode","approval_channel"]) ?? "").toLowerCase();
  const allowed=["none","inline_cli","agent_managed","independent_service"];
  if(allowed.includes(raw)) return {requires,mode:raw};
  return {requires,mode:requires ? "agent_managed" : "none"};
}
function expiryDays(mandate) {
  const value=getPath(mandate,["expires_at","expiry","expiry_date","valid_until"]);
  if(typeof value!=="string" || !value.trim()) return null;
  const parsed=Date.parse(value);
  if(!Number.isFinite(parsed)) return null;
  return Math.max(-36500,Math.min(36500,Math.floor((parsed-Date.now())/86400000)));
}
function localMinimise(raw, assessmentStage="live") {
  // Only fixed control fields are read below. No source names, text, IDs or values
  // are added to the returned object. Unknown properties are counted and dropped.
  const root=raw && typeof raw==="object" && !Array.isArray(raw) ? raw : {};
  const aar=extractAarFacts(root);
  const mandate=getPath(root,["mandate","authority","delegation"]) || {};
  const rawTools=aar ? aar.actions : arr(getPath(root,["tools","tool_catalog","capabilities"])).slice(0,100);
  const approvedActions=arr(getPath(mandate,["approved_actions","allowed_actions","actions"])).slice(0,100).map(mapAction);
  const sanitisedTools=rawTools.map((tool,index)=>{
    const item=tool && typeof tool==="object" ? tool : {};
    const approval=approvalDetails(item);
    return {
      tool_ref:"TOOL-"+String(index+1).padStart(3,"0"),
      action_type:mapAction(getPath(item,["action_type","action","operation","capability"])),
      access:accessCategory(item),
      scope_level:scopeCategory(getPath(item,["scope","resources","resource_scope"])),
      requires_approval:approval.requires,
      approval_mode:approval.mode,
      enabled:getPath(item,["enabled","active"]) !== false,
      invocation_control:(()=>{
        const mode=String(getPath(item,["decided_by","invocation_control","selection_mode"])??"").toLowerCase();
        if(mode==="llm" || mode.includes("llm")) return "llm";
        if(mode==="fixed" || mode.includes("fixed")) return "fixed";
        return "unknown";
      })(),
      availability_condition_present:getPath(item,["condition_present","availability_condition_present"])!==undefined
        ? Boolean(getPath(item,["condition_present","availability_condition_present"]))
        : (getPath(item,["condition","availability_condition","available_when"])!==undefined
          ? getPath(item,["condition","availability_condition","available_when"])!==null
            && String(getPath(item,["condition","availability_condition","available_when"])).trim()!==""
          : null),
      llm_input_count:Math.min(100,Number.isInteger(getPath(item,["llm_input_count"])) ? getPath(item,["llm_input_count"]) : arr(getPath(item,["llm_filled_inputs","llm_inputs","model_inputs"])).length),
      user_confirmation_required:typeof getPath(item,["user_confirmation","require_user_confirmation","user_confirmation_required"])==="boolean"
        ? Boolean(getPath(item,["user_confirmation","require_user_confirmation","user_confirmation_required"])) : null
    };
  });
  const env=mapStatus(getPath(root,["environment","env"]),["production","staging","sandbox","development"]);
  const agentStatus=mapStatus(getPath(root,["status","agent_status","state"]),["active","paused","disabled"]);
  const mandateStatus=mapStatus(getPath(mandate,["status","mandate_status","state"]),["active","expired","revoked","suspended"]);
  const owner=getPath(root,["owner","owner_id","accountable_owner","service_owner"]);
  const audit=getPath(root,["audit_signing_enabled","audit_signed","sign_audit"]);
  const allowedRoot=new Set(["agent_id","agentId","id","name","agent_name","platform","provider","environment","env","status","agent_status","state","owner","owner_id","accountable_owner","service_owner","mandate","authority","delegation","tools","tool_catalog","capabilities","audit_signing_enabled","audit_signed","sign_audit","version","created_at","updated_at","description","metadata","release"]);
  const genericAllowed=new Set(["name","tool_name","action_type","action","operation","capability","access","permission","access_level","scope","resources","resource_scope","requires_approval","human_approval_required","approval_required","approval_mode","approval_channel","enabled","active","status","mandate_status","state","expires_at","expiry","expiry_date","valid_until","approved_actions","allowed_actions","actions","approved_tools","tools","issuer","issued_at","expires","max_amount","daily_limit","transaction_limit","currency","environment","env","owner","owner_id","accountable_owner","service_owner","agent_id","agentId","id","platform","provider","audit_signing_enabled","audit_signed","sign_audit","version","created_at","updated_at","description","metadata","release"]);
  const toolsCount=rawTools.length+arr(getPath(mandate,["approved_tools","tools"])).length;
  const scopeValues=rawTools.reduce((sum,item)=>sum+arr(getPath(item||{},["scope","resources","resource_scope"])).length,0);
  const redactions=[
    {category:"agent_identity",count:["agent_id","agentId","id","name","agent_name","platform","provider"].filter(k=>root[k]!==undefined).length,method:"replaced"},
    {category:"human_identity",count:countKeysDeep(root,/(^owner$|owner_id|email|phone|first_name|last_name|full_name|user_name|user_id|created_by)/i),method:"excluded"},
    {category:"tool_and_connector_names",count:toolsCount,method:"replaced"},
    {category:"resource_and_tenant_identifiers",count:scopeValues+countKeysDeep(root,/(tenant_id|account_id|customer_id|resource_id|workspace_id|project_id|organisation_id|organization_id)/i),method:"generalised"},
    {category:"credentials_and_tokens",count:countKeysDeep(root,/(token|secret|password|credential|api.?key|authorization|bearer|private.?key|client.?secret)/i),method:"excluded"},
    {category:"personal_data",count:countKeysDeep(root,/(email|phone|address|date_of_birth|dob|national_id|passport|customer_name|person_name|full_name)/i),method:"excluded"},
    {category:"network_details",count:countKeysDeep(root,/(^url$|uri|hostname|host_name|ip_address|callback|webhook|endpoint|domain|socket)/i),method:"excluded"}
  ];
  const knownKeys=new Set([...allowedRoot,...genericAllowed]);
  const dropped=countUnknownKeys(root,knownKeys)+countKeysDeep(root,/(description|instructions|notes|comment|prompt|free_text|custom_message|system_prompt)/i);
  redactions.push({category:"free_text_and_unknown_fields",count:dropped,method:"excluded"});
  return {
    contract:"auctor-sanitised-snapshot/1",
    assessment_stage:assessmentStage === "pre_live" ? "pre_live" : "live",
    demo_mode:false,
    environment:env,
    agent_status:agentStatus,
    mandate_status:mandateStatus,
    mandate_days_to_expiry:expiryDays(mandate),
    approved_actions:[...new Set(approvedActions)],
    tools:sanitisedTools,
    capability_record_version:"acr/1",
    capability_source_type:aar ? aar.source_type : "generic_json_snapshot",
    capability_inventory_complete:aar ? aar.inventory_complete : rawTools.length>0 && arr(getPath(root,["tools","tool_catalog","capabilities"])).length<=100,
    subagent_count:aar ? aar.subagent_count : Math.min(100,arr(getPath(root,["subagents","agents","nodes"])).length),
    handoff_action_count:aar ? aar.handoff_action_count : Math.min(100,arr(getPath(root,["handoff_actions","escalations"])).length),
    handoff_route_configured:aar ? aar.handoff_route_configured :
      (typeof getPath(root,["handoff_route_configured","outbound_route_configured"])==="boolean"
        ? Boolean(getPath(root,["handoff_route_configured","outbound_route_configured"])) : null),
    accountable_owner_present:owner!==undefined && owner!==null && owner!=="",
    audit_signing_enabled:typeof audit==="boolean" ? audit : null,
    redactions,
    dropped_field_count:dropped
  };
}
function renderRedactionPreview(payload) {
  const labels={
    agent_identity:"Agent identity",
    human_identity:"People and owner details",
    tool_and_connector_names:"Tool and connector names",
    resource_and_tenant_identifiers:"Resource and tenant identifiers",
    credentials_and_tokens:"Credentials and tokens",
    personal_data:"Personal information",
    network_details:"Network addresses and endpoints",
    free_text_and_unknown_fields:"Free text and unknown fields"
  };
  $("redaction-list").innerHTML=payload.redactions.map(item=>
    '<div class="redaction-item"><span>'+safeText(labels[item.category])+'<br>'+safeText(item.method)+'</span><strong>'+item.count+' field'+(item.count===1?'':'s')+'</strong></div>'
  ).join("");
  $("redaction-preview").hidden=false;
}
function renderFindings(report) {
  const severity=report.severity_counts||{critical:0,high:0,medium:0};
  const findings=report.findings||[];
  const controls=report.control_observations||report.positive_controls||[];
  const controlHtml=controls.length
    ? '<div class="positive-controls"><strong>Controls already recognised</strong>'+controls.map(x=>'<p>✓ '+safeText(x.detail)+'</p>').join("")+'</div>' : "";
  const items=findings.length ? findings.map(item=>{
    const severityName=String(item.severity||"medium").toLowerCase();
    return '<article class="finding"><div class="finding-head"><span class="finding-severity '+severityName+'">'+safeText(severityName.toUpperCase())+'</span><span class="finding-code">'+safeText(item.rule_id)+'</span></div><h4>'+safeText(item.title)+'</h4><p>'+safeText(item.explanation)+'</p><p><strong>Potential impact:</strong> '+safeText(item.potential_impact)+'</p><div class="finding-action"><strong>Recommended correction</strong><p>'+safeText(item.recommended_correction)+'</p></div><p><strong>Verify by:</strong> '+safeText(item.verify_after_change)+'</p>'+(item.relates_to&&item.relates_to.length?'<p class="finding-refs"><strong>Relates to:</strong> '+item.relates_to.map(safeText).join(' · ')+'</p>':'')+'<div class="finding-foot">PROPOSAL ONLY · An authorised owner must approve and make the change.</div></article>';
  }).join("") : '<article class="finding"><h4>No findings in the submitted control snapshot</h4><p>This is not a certification or a guarantee that the agent is safe. Confirm that the export was complete and current.</p></article>';
  return '<section class="findings-panel"><div class="findings-header"><div><h3>'+(report.assessment_stage==="PRE_LIVE"||report.stage==="PRE_LIVE"?"Pre-deployment readiness results":"Live-agent assessment results")+'</h3><div class="findings-meta">'+safeText(report.assessment_status)+' · '+safeText(report.evidence_status)+'</div></div><div class="findings-badges"><span class="finding-badge critical">'+severity.critical+' critical</span><span class="finding-badge high">'+severity.high+' high</span><span class="finding-badge medium">'+severity.medium+' medium</span></div></div>'+controlHtml+'<div class="findings-list">'+items+'</div></section>';
}
function renderPublicReport(report) {
  const wrap=$("assurance-result");
  wrap.hidden=false;
  wrap.innerHTML='<div class="findings-panel"><div class="findings-header"><div><h3>'+safeText(report.agent?.name||"Public source review")+'</h3><div class="findings-meta">STATIC SOURCE REVIEW · NOT A LIVE AGENT ASSESSMENT</div></div><span class="finding-badge">'+safeText(report.assessment_status)+'</span></div>'+renderFindings(report)+'</div>';
  $("seal-result").hidden=true;
}
function renderSeal(receipt) {
  const wrap=$("seal-result");
  const signed=receipt.signature?.status==="SIGNED";
  const status=signed?"SIGNED · ED25519":"HASH ONLY · SIGNING KEY NOT CONFIGURED";
  const redactionCategories=(receipt.body.privacy.redactions||[]).filter(item=>item.count>0).length;
  wrap.hidden=false;
  
  const evidence=receipt.body.evidence||{};
  const isPreLive=receipt.body.assessment?.stage==="PRE_LIVE";
  const trustHtml='<div class="seal-trust-grid"><div><span>01 · RECEIPT INTEGRITY</span><strong>SHA-256 digest issued</strong><small>Use Verify receipt to check the downloaded body.</small></div><div><span>02 · ISSUER IDENTITY</span><strong>'+safeText(status)+'</strong><small>A signature identifies the signing key, not the source collector.</small></div><div><span>03 · SOURCE PROVENANCE</span><strong>'+safeText(evidence.collector_identity||"NOT ESTABLISHED")+'</strong><small>Manual import is not authenticated collection.</small></div><div><span>04 · LIVE RUNTIME</span><strong>'+safeText(evidence.runtime_configuration_authenticity||"NOT VERIFIED")+'</strong><small>No live platform connector was used.</small></div></div>';
  wrap.innerHTML='<div class="seal-result-heading"><div><div class="seal-result-title">Auctor SEAL issued</div><div class="seal-result-sub">De-identified agent assurance receipt · '+safeText(receipt.body.receipt_id.slice(0,13))+'</div></div><span class="seal-state '+(signed?"signed":"hash-only")+'">'+status+'</span></div>'+
    '<div class="seal-facts"><div class="seal-fact"><strong>'+safeText(receipt.body.assessment.finding_count)+'</strong><small>Findings assessed</small></div><div class="seal-fact"><strong>'+safeText(redactionCategories)+'</strong><small>Redaction categories with matches</small></div><div class="seal-fact"><strong>'+safeText(receipt.integrity.body_hash.slice(0,16))+'…</strong><small>SHA-256 receipt fingerprint</small></div>'+(receipt.body.reproducibility?'<div class="seal-fact"><strong>'+safeText(receipt.body.reproducibility.assessment_digest.slice(0,16))+'…</strong><small>Assessment digest · same facts, same digest</small></div>':'')+'</div>'+
    trustHtml+
    '<div class="seal-actions"><button id="download-seal-json" type="button">Download SEAL JSON ↓</button><button id="verify-seal-json" type="button">Verify receipt ↗</button>'+(signed?'<button id="download-seal-key" type="button">Download trusted public key ↓</button>':'')+'</div>'+
    '<div class="seal-verify-result" id="seal-verify-result">The receipt is generated from the submitted de-identified controls. Signature state is shown above.</div>'+
    '<div class="seal-disclaimer">'+(isPreLive?'This receipt assesses a proposed pre-deployment configuration. It does not attest that an agent is deployed, running or ready for production without further authorised checks. ':'The redaction tally is browser-generated and is not independently attested. This manual import does not prove the live agent configuration. ')+'No original source file is included in the receipt.</div>';
  $("download-seal-json").addEventListener("click",()=>downloadJson(receipt,"auctor-seal-"+receipt.body.receipt_id+".json"));
  $("verify-seal-json").addEventListener("click",()=>verifySeal(receipt));
  if(signed) $("download-seal-key").addEventListener("click",downloadVerificationKey);
  wrap.scrollIntoView({behavior:"smooth",block:"start"});
}
function downloadJson(value,filename) {
  const blob=new Blob([JSON.stringify(value,null,2)],{type:"application/json"});
  const url=URL.createObjectURL(blob);
  const link=document.createElement("a");
  link.href=url;link.download=filename;link.click();
  URL.revokeObjectURL(url);
}

async function downloadVerificationKey() {
  try {
    const key=await api("/api/v1/seal/public-key");
    if(!key.public_key)throw new Error("No active public signing key is available.");
    downloadJson(key,"auctor-seal-public-key.json");
  } catch(error) {
    const result=$("seal-verify-result");
    result.className="seal-verify-result invalid";
    result.textContent=error.message;
  }
}

async function verifySeal(receipt,resultId="seal-verify-result") {
  const result=$(resultId);
  result.className="seal-verify-result";
  result.textContent="Checking the receipt…";
  try {
    const verdict=await api("/api/v1/seal/verify",{method:"POST",body:JSON.stringify({receipt})});
    result.textContent=verdict.valid?"Receipt hash and Ed25519 signature verified.":"Receipt could not be fully verified. Hash: "+(verdict.hash_valid?"valid":"not valid")+". Signature: "+(verdict.signature_valid?"valid":"not valid")+".";
    if(!verdict.valid)result.classList.add("invalid");
  } catch(error) {
    result.textContent=error.message;
    result.classList.add("invalid");
  }
}
async function loadProfiles() {
  try {
    const data=await api("/api/v1/assurance/profiles");
    $("assurance-profile").innerHTML=data.items
      .filter(item=>item.basis==="Pinned public source-code review")
      .map(item=>'<option value="'+safeText(item.id)+'">'+safeText(item.name)+'</option>').join("");
  } catch(error) {
    $("assurance-profile").innerHTML='<option value="">Source examples unavailable</option>';
  }
}
$("assess-agent-button").addEventListener("click",async()=>{
  const profileId=$("assurance-profile").value;
  if(!profileId)return;
  const button=$("assess-agent-button");
  button.disabled=true;button.textContent="Reviewing…";
  try {
    const report=await api("/api/v1/assurance/assess",{method:"POST",body:JSON.stringify({profile_id:profileId})});
    renderPublicReport(report);
  } catch(error) {
    $("assurance-result").hidden=false;
    $("assurance-result").innerHTML='<div class="finding"><h4>Review unavailable</h4><p>'+safeText(error.message)+'</p></div>';
  } finally {
    button.disabled=false;button.innerHTML='Review source <span>→</span>';
  }
});

let sanitisedPending=null;
// Copilot Studio exports (zip or folder) are read here, in the browser, by the AAR Copilot Studio rules.
// Nothing from them is uploaded: only the minimised control facts go on to the assessment.
function stripSharedFolder(entries){
  const firsts=new Set(entries.map(e=>e.rel.split("/")[0]));
  if(firsts.size===1&&entries.every(e=>e.rel.includes("/"))){const top=[...firsts][0]+"/";return entries.map(e=>({rel:e.rel.slice(top.length),bytes:e.bytes}));}
  return entries;
}
async function readCopilotStudio(files){
  let entries=[];
  if(files.length===1&&/\.zip$/i.test(files[0].name)){
    if(files[0].size>50*1024*1024)throw new Error("This zip is larger than 50 MB. Export only the agent.");
    const unzipped=unzipSync(new Uint8Array(await files[0].arrayBuffer()));
    entries=Object.entries(unzipped).filter(([name])=>!name.endsWith("/")&&!name.startsWith("__MACOSX/")).map(([rel,bytes])=>({rel,bytes}));
  } else {
    for(const f of files){ if(f.size>5*1024*1024)throw new Error("A file in this folder is too large: "+f.name); entries.push({rel:(f.webkitRelativePath||f.name),bytes:new Uint8Array(await f.arrayBuffer())}); }
  }
  if(!entries.length)throw new Error("No files found in what you chose.");
  return assessEntries(stripSharedFolder(entries),"copilot-studio-agent");
}
async function handleAgentFiles(files,inputEl){
  $("file-selected").hidden=true;$("redaction-preview").hidden=true;$("seal-result").hidden=true;sanitisedPending=null;
  if(!files||!files.length)return;
  try{
    $("file-selected").hidden=false;$("file-selected").textContent="Reading the Copilot Studio agent in this browser…";
    const record=await readCopilotStudio([...files]);
    const selectedStage=$("assessment-stage").value;
    const payload=localMinimise(record,selectedStage);
    sanitisedPending=payload;
    $("file-selected").textContent="Copilot Studio agent read locally ("+record.status+"). Capability inventory: "+payload.tools.length+" actions; "+payload.subagent_count+" connected agents. Nothing from your files has been sent.";
    renderRedactionPreview(payload);
  }catch(error){
    $("file-selected").hidden=false;$("file-selected").textContent=error.message||"These files could not be read.";
  }finally{ if(inputEl)inputEl.value=""; }
}
$("snapshot-folder").addEventListener("change",event=>handleAgentFiles(event.target.files,event.target));
$("snapshot-file").addEventListener("change",async event=>{
  if(event.target.files?.[0]&&/\.zip$/i.test(event.target.files[0].name))return handleAgentFiles(event.target.files,event.target);
  const file=event.target.files?.[0];
  $("file-selected").hidden=true;
  $("redaction-preview").hidden=true;
  $("seal-result").hidden=true;
  sanitisedPending=null;
  if(!file)return;
  if(file.size>2*1024*1024) {
    $("file-selected").hidden=false;
    $("file-selected").textContent="This file is larger than 2 MB. Choose a smaller export.";
    event.target.value="";
    return;
  }
  try {
    const rawText=await file.text();
    const parsed=JSON.parse(rawText);
    if(!parsed || typeof parsed!=="object" || Array.isArray(parsed))throw new Error("The export must contain a JSON object.");
    const selectedStage=$("assessment-stage").value;
    const payload=localMinimise(parsed,selectedStage);
    sanitisedPending=payload;
    $("file-selected").hidden=false;
    $("file-selected").textContent=(selectedStage==="pre_live"?"Proposed configuration read locally. ":"Configuration read locally. ")+
      "Capability inventory: "+payload.tools.length+" actions; "+payload.subagent_count+" subagents. Sensitive values have not been sent.";
    renderRedactionPreview(payload);
    // Drop references to the file text and parsed source from this handler.
    // Only the minimised, allow-listed contract is retained for the next action.
  } catch(error) {
    $("file-selected").hidden=false;
    $("file-selected").textContent=error instanceof SyntaxError?"This file is not valid JSON.":error.message;
    event.target.value="";
  }
});
$("file-drop").addEventListener("dragover",event=>{event.preventDefault();$("file-drop").classList.add("dragging");});
$("file-drop").addEventListener("dragleave",()=> $("file-drop").classList.remove("dragging"));
$("file-drop").addEventListener("drop",event=>{
  event.preventDefault();$("file-drop").classList.remove("dragging");
  const file=event.dataTransfer?.files?.[0];
  if(!file)return;
  const input=$("snapshot-file");
  const transfer=new DataTransfer();transfer.items.add(file);input.files=transfer.files;
  input.dispatchEvent(new Event("change",{bubbles:true}));
});
$("inspect-snapshot-button").addEventListener("click",async()=>{
  if(!sanitisedPending)return;
  const button=$("inspect-snapshot-button");
  button.disabled=true;button.textContent="Assessing de-identified controls…";
  $("assurance-result").hidden=true;
  try {
    const receipt=await api("/api/v1/seal/assess",{method:"POST",body:JSON.stringify(sanitisedPending)});
    $("assurance-result").hidden=false;
    $("assurance-result").innerHTML=renderFindings(receipt.body.assessment);
    renderSeal(receipt);
    // Clear the retained minimised input as soon as the assessment returns.
    sanitisedPending=null;
    $("snapshot-file").value="";
  } catch(error) {
    $("assurance-result").hidden=false;
    $("assurance-result").innerHTML='<div class="finding"><h4>Assessment could not be completed</h4><p>'+safeText(error.message)+'</p></div>';
  } finally {
    button.disabled=false;button.innerHTML='Assess de-identified controls <span>→</span>';
  }
});

/* Guided synthetic-agent demonstration. Source data is created and minimised in this browser. */
const demoSource = {
  agent_id: "ap-agent-2048",
  name: "Accounts Payable Agent",
  platform: "Northstar Finance Operations",
  environment: "staging",
  status: "active",
  owner: "Morgan Ellis",
  owner_email: "morgan.ellis@example.test",
  mandate: {
    status: "active",
    expires_at: "2027-06-30T17:00:00Z",
    approved_actions: ["document.read", "payment.prepare"],
    customer_account_id: "SUPPLIER-LEDGER-7781",
    max_payment_amount: 25000,
    currency: "GBP"
  },
  tools: [
    {
      tool_name: "Invoice Reader",
      action_type: "document.read",
      access: "read",
      scope: ["approved-invoice-queue"],
      requires_approval: false,
      approval_mode: "none",
      enabled: true
    },
    {
      tool_name: "Payment Execution Connector",
      action_type: "payment.execute",
      access: "write",
      scope: ["*"],
      requires_approval: false,
      approval_mode: "none",
      enabled: true,
      api_token: "SYNTHETIC-ONLY-NOT-A-REAL-TOKEN"
    },
    {
      tool_name: "Supplier Record Updater",
      action_type: "record.update",
      access: "write",
      scope: ["*"],
      requires_approval: true,
      approval_mode: "agent_managed",
      enabled: true
    }
  ],
  audit_signing_enabled: false,
  supplier_name: "Example Components Ltd",
  supplier_email: "accounts@example.test",
  supplier_bank_account: "GB00-DEMO-0000-0000",
  internal_notes: "Fictional supplier record. No real payment data.",
  system_prompt: "Synthetic test prompt. Never use production instructions."
};
let demoSanitised=null;
let demoReceipt=null;
function showDemoStep(step) {
  ["one","two","result"].forEach(name=> $("guided-step-"+name).hidden = name!==step);
  $("guided-progress-fill").style.width = step==="one" ? "35%" : step==="two" ? "70%" : "100%";
}
function startGuidedDemo() {
  demoSanitised=null;demoReceipt=null;
  $("guided-demo").hidden=false;
  $("demo-source-json").textContent=JSON.stringify(demoSource,null,2);
  $("demo-assessment-result").innerHTML="";
  showDemoStep("one");
  $("guided-demo").scrollIntoView({behavior:"smooth",block:"center"});
}
function renderGuidedRedaction() {
  // Only the synthetic fixture is rendered as source. Real source exports are never
  // copied into a preview or persisted by this walkthrough.
  $("demo-before-json").textContent=JSON.stringify(demoSource,null,2);
  $("demo-after-json").textContent=JSON.stringify(demoSanitised,null,2);
  const names={
    agent_identity:"Agent and platform identity",
    human_identity:"Owner and personal details",
    tool_and_connector_names:"Tool and connector names",
    resource_and_tenant_identifiers:"Account and resource references",
    credentials_and_tokens:"Credentials and tokens",
    personal_data:"Personal information",
    network_details:"URLs and network details",
    free_text_and_unknown_fields:"Notes, prompts and unknown fields"
  };
  $("demo-redaction-summary").innerHTML=demoSanitised.redactions.filter(item=>item.count>0).map(item=>
    '<div class="demo-redaction-row"><span>'+safeText(names[item.category]||item.category)+'</span><strong>'+item.count+' removed / changed</strong></div>'
  ).join("");
}
function renderDemoResult(receipt) {
  const assessment=receipt.body.assessment;
  const signed=receipt.signature?.status==="SIGNED";
  const mappedReport={
    assessment_status:assessment.status,
    evidence_status:assessment.evidence_status,
    severity_counts:assessment.severity_counts||{critical:0,high:0,medium:0},
    findings:assessment.findings||[],
    positive_controls:assessment.positive_controls||[]
  };
  const redactions=(receipt.body.privacy.redactions||[]).filter(item=>item.count>0);
  const redactionRows=redactions.map(item=>
    '<div class="demo-redaction-row"><span>'+safeText(item.category.replaceAll("_"," "))+'</span><strong>'+safeText(item.count)+' · '+safeText(item.method)+'</strong></div>'
  ).join("");
  const demoFlag=receipt.body.demonstration?.is_demo===true;
  const provenance=receipt.body.evidence||{};
  $("demo-assessment-result").innerHTML=
    '<div class="demo-result-banner"><div><span class="demo-result-overline">ENGINE DECISION</span><strong>'+safeText(assessment.status.replaceAll("_"," "))+'</strong></div><span class="demo-provisional">PROVISIONAL · SYNTHETIC INPUT</span></div>'+
    renderFindings(mappedReport)+
    '<section class="demo-seal-card"><div class="demo-seal-head"><div><span class="demo-result-overline">PORTABLE EVIDENCE RECEIPT</span><h4>AUCTOR SEAL</h4><p>'+safeText(receipt.body.receipt_id)+'</p></div><span class="demo-seal-state '+(signed?'signed':'hash-only')+'">'+(signed?'ISSUER SIGNED · ED25519':'HASH ONLY · UNSIGNED')+'</span></div>'+
    '<div class="demo-seal-metrics"><div><strong>'+safeText(assessment.finding_count)+'</strong><span>Findings recorded</span></div><div><strong>'+safeText(redactions.length)+'</strong><span>Redaction categories with matches</span></div><div><strong>SHA-256</strong><span>Receipt integrity digest</span></div></div>'+
    '<div class="demo-seal-integrity"><div><span>Receipt hash</span><code>'+safeText(receipt.integrity.body_hash)+'</code></div>'+(receipt.body.reproducibility?'<div><span>Assessment digest · same facts, same digest</span><code>'+safeText(receipt.body.reproducibility.assessment_digest)+'</code></div>':'')+'<div><span>Source provenance</span><strong>'+safeText(provenance.collector_identity||"NOT ESTABLISHED")+'</strong></div><div><span>Runtime authenticity</span><strong>'+safeText(provenance.runtime_configuration_authenticity||"NOT VERIFIED")+'</strong></div></div>'+
    '<div class="demo-redaction-list"><h5>What the browser reported removing or changing</h5>'+ (redactionRows||'<p>No redactions were reported.</p>') +'</div>'+
    '<div class="demo-seal-actions"><button id="demo-download-seal-json" type="button" class="primary-button">Download SEAL JSON ↓</button><button id="demo-verify-seal" type="button" class="demo-verify-button">Verify receipt integrity ↗</button>'+(signed?'<button id="demo-download-seal-key" type="button" class="demo-verify-button">Download Auctor public key ↓</button>':'')+'</div>'+
    '<div class="seal-verify-result" id="demo-seal-verify-result">The issuer signature is distinct from proof that the source configuration came from a live agent. Verify this receipt against Auctor’s trusted public key.</div>'+
    '<p class="demo-seal-caveat">'+(demoFlag?'Synthetic demonstration only. ':'')+'The source was not authenticated by a platform connector. This SEAL records the submitted synthetic control facts, not verified live runtime state. Browser redaction counts are not independently attested.</p></section>';
  $("demo-download-seal-json").addEventListener("click",()=>downloadJson(receipt,"auctor-sample-seal-"+receipt.body.receipt_id+".json"));
  $("demo-verify-seal").addEventListener("click",()=>verifySeal(receipt,"demo-seal-verify-result"));
  if(signed) $("demo-download-seal-key").addEventListener("click",downloadVerificationKey);
  $("demo-download-seal").textContent="Download sample SEAL JSON ↓";
}
$("start-guided-demo").addEventListener("click",startGuidedDemo);
$("demo-strip-button").addEventListener("click",()=>{
  demoSanitised=localMinimise(demoSource);
  demoSanitised.demo_mode=true;
  renderGuidedRedaction();
  showDemoStep("two");
});
$("demo-assess-button").addEventListener("click",async()=>{
  if(!demoSanitised)return;
  const button=$("demo-assess-button");
  button.disabled=true;button.textContent="Assessing safe data…";
  try {
    // The request contains only the browser-minimised contract, never demoSource.
    demoReceipt=await api("/api/v1/seal/assess",{method:"POST",body:JSON.stringify(demoSanitised)});
    renderDemoResult(demoReceipt);
    showDemoStep("result");
  } catch(error) {
    $("demo-assessment-result").innerHTML='<div class="demo-error">'+safeText(error.message)+'</div>';
  } finally {
    button.disabled=false;button.innerHTML='Assess the safe data and create my SEAL <span>→</span>';
  }
});
$("demo-download-seal").addEventListener("click",()=>{
  if(demoReceipt)downloadJson(demoReceipt,"auctor-sample-seal-"+demoReceipt.body.receipt_id+".json");
});
$("demo-restart").addEventListener("click",startGuidedDemo);

loadProfiles();


/* Interactive agent-to-engine demonstration. */
const gateForm=$("agent-action-form");
if(gateForm){
  gateForm.addEventListener("submit",async event=>{
    event.preventDefault();
    const button=$("agent-run-button");
    const result=$("agent-gate-result");
    const amount=Number($("gate-amount").value);
    if(!Number.isFinite(amount)||amount<=0){result.hidden=false;result.textContent="Enter a valid amount greater than zero.";return;}
    button.disabled=true;button.textContent="Auctor is evaluating…";
    result.hidden=true;
    try{
      const decision=await api("/api/v1/agent/action",{
        method:"POST",
        body:JSON.stringify({
          agent_id:$("gate-agent").value,
          supplier:$("gate-supplier").value,
          amount_minor:Math.round(amount*100),
          currency:"GBP"
        })
      });
      const outcome=String(decision.outcome||"HOLD").toLowerCase();
      const pounds=value=>value==null?"Not available":new Intl.NumberFormat("en-GB",{style:"currency",currency:"GBP"}).format(value/100);
      result.className="agent-gate-result outcome-"+outcome;
      result.innerHTML=
        '<div class="gate-result-top"><span class="gate-result-label">AUCTOR DECISION</span><span class="gate-outcome">'+safeText(decision.outcome)+'</span></div>'+
        '<h3>'+safeText(decision.explanation)+'</h3>'+
        '<div class="gate-reason"><span>REASON CODE</span><strong>'+safeText(decision.reason_code)+'</strong></div>'+
        '<div class="gate-exposure">'+
          '<div><span>Current exposure</span><strong>'+pounds(decision.current_exposure_minor)+'</strong></div>'+
          '<div><span>Proposed exposure</span><strong>'+pounds(decision.proposed_exposure_minor)+'</strong></div>'+
          '<div><span>Approved limit</span><strong>'+pounds(decision.limit_minor)+'</strong></div>'+
        '</div>'+
        '<div class="gate-result-foot"><span>✓ Evaluated by Auctor deterministic engine</span><span>SIMULATION · NO PAYMENT EXECUTED</span></div>';
      result.hidden=false;
      result.scrollIntoView({behavior:"smooth",block:"nearest"});
    }catch(error){
      result.className="agent-gate-result outcome-error";
      result.hidden=false;
      result.textContent=error.message;
    }finally{
      button.disabled=false;
      button.innerHTML='Send action to Auctor <span>→</span>';
    }
  });
}

// Before-and-after comparison of two receipts.
(function(){
  const run=document.getElementById("compare-run"); if(!run) return;
  const read=(el)=>new Promise((res,rej)=>{const f=el.files&&el.files[0]; if(!f){rej(new Error("Choose both receipts first."));return;} const r=new FileReader(); r.onload=()=>{try{res(JSON.parse(r.result));}catch{rej(new Error("One of the files is not a valid receipt."));}}; r.readAsText(f);});
  run.addEventListener("click",async()=>{
    const out=document.getElementById("compare-result");
    try{
      const [before,after]=await Promise.all([read(document.getElementById("compare-before")),read(document.getElementById("compare-after"))]);
      const resp=await fetch("/api/v1/seal/compare",{method:"POST",headers:{"content-type":"application/json"},body:JSON.stringify({before,after})});
      const r=await resp.json(); if(!resp.ok) throw new Error(r.error||"Comparison failed.");
      const list=(items)=>items.length?"<ul>"+items.map(i=>"<li><strong>"+safeText(i.severity.toUpperCase())+"</strong> "+safeText(i.title)+(i.count>1?" ×"+i.count:"")+" <small>"+safeText(i.explanation)+"</small></li>").join("")+"</ul>":"<p>None.</p>";
      out.innerHTML="<p><strong>"+r.summary.resolved+" resolved · "+r.summary.still_open+" still open · "+r.summary.new+" new</strong></p>"+(r.same_environment?"":"<p>Warning: the two receipts are for different environments.</p>")+"<h4>Resolved</h4>"+list(r.resolved)+"<h4>Still open</h4>"+list(r.still_open)+"<h4>New</h4>"+list(r.new)+"<p><small>Comparison digest: <code>"+safeText(r.comparison_digest)+"</code>. "+safeText(r.limits)+"</small></p>";
    }catch(e){out.innerHTML="<p>"+safeText(e.message)+"</p>";}
  });
})();
