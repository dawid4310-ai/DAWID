import {measurementPolicy,measurementSchema} from './measurement_review.js';
import {bibliographyPolicy,bibliographySchema} from './bibliography.js';
import protocol from './public_protocol.json' with { type: 'json' };

export const MODEL_ID = '@cf/meta/llama-3.3-70b-instruct-fp8-fast';
export const MAX_TOKENS = 1024;
export const SEED = 20261130;
export const ROLES = Object.freeze([...protocol.ROLES]);
export const REVIEWERS = Object.freeze([...protocol.REVIEWERS]);
export const MAX_REQUEST_BYTES = 23_000;
export const BREVITY_POLICY='\nKeep summary and next_action to one short sentence each; limitations at most two short items. In test_plan use one short sentence per narrative field and at most three measurements. Each review field must be one short sentence. Return all required fields; do not replace missing data with invented values.';
const ACCESS = new Set(['metadata_only','public_summary','project_summary','public_text','public_code','public_data']);
const ROOT_KEYS = new Set(['schema_version','task_id','title','objective','public_only','evidence','context','requirements','phase','topic','priority','kind','hypothesis_id','clinical_cause_confirmed','acceptance_criteria']);
const EVIDENCE_KEYS = new Set(['id','title','url','access_level','text','supports_claim','scope']);

export function canonical(value) {
  if (Array.isArray(value)) return '[' + value.map(canonical).join(',') + ']';
  if (value !== null && typeof value === 'object') return '{' + Object.keys(value).sort().map(k=>JSON.stringify(k)+':'+canonical(value[k])).join(',') + '}';
  return JSON.stringify(value);
}
export async function sha256(text) {
  const bytes = await crypto.subtle.digest('SHA-256',new TextEncoder().encode(text));
  return [...new Uint8Array(bytes)].map(x=>x.toString(16).padStart(2,'0')).join('');
}
function str(value,max,empty=false) {
  if(typeof value!=='string'||value.length>max||(!empty&&!value.trim())||/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/u.test(value)) throw new Error('InvalidTaskString');
  return value.trim();
}
function publicURL(value) {
  const raw=str(value,1500);const u=new URL(raw);const h=u.hostname.toLowerCase().replace(/\.$/u,'');
  if(u.protocol!=='https:'||u.username||u.password||(u.port&&u.port!=='443')||!h.includes('.')||h==='localhost'||/\.(localhost|local|internal|test|invalid)$/u.test(h)||h.startsWith('[')) throw new Error('InvalidPublicURL');
  // Declared source identifiers only; this Worker never fetches these URLs.
  if(/^\d+(\.\d+){3}$/u.test(h)) throw new Error('IPSourceURLRefused');
  return raw;
}
export function normalizeTask(input) {
  if(!input||Array.isArray(input)||typeof input!=='object'||Object.keys(input).some(k=>!ROOT_KEYS.has(k))||input.schema_version!==1||input.public_only!==true||(Object.hasOwn(input,'clinical_cause_confirmed')&&input.clinical_cause_confirmed!==false)) throw new Error('InvalidTask');
  const kind=input.kind||'research_design';
  if(!['software_contract','software_review','research_design','evidence_review','bibliographic_review','measurement_review'].includes(kind)) throw new Error('InvalidTaskKind');
  const t={schema_version:1,public_only:true,task_id:str(input.task_id,120),title:str(input.title||input.task_id,300),objective:str(input.objective,1800),context:str(input.context||'',4000,true),phase:input.phase||(['software_contract','software_review'].includes(kind)?'software_review':kind),kind,hypothesis_id:str(input.hypothesis_id||'',100,true),clinical_cause_confirmed:false,topic:str(input.topic||'EVAR',120),priority:input.priority??0};
  if(!/^[A-Za-z0-9_.-]{1,120}$/u.test(t.task_id)||!['research_design','software_review','evidence_review','bibliographic_review','measurement_review'].includes(t.phase)||!Number.isInteger(t.priority)||t.priority<0||t.priority>100) throw new Error('InvalidTaskIdentity');
  for(const key of ['requirements','acceptance_criteria']) {
    const values=input[key]||[];
    if(!Array.isArray(values)||values.length>20) throw new Error('InvalidTaskCriteria');
    t[key]=values.map(v=>str(v,500));
  }
  if(!Array.isArray(input.evidence)||input.evidence.length>12) throw new Error('InvalidEvidenceList');
  const ids=new Set();
  t.evidence=input.evidence.map(e=>{
    if(!e||Array.isArray(e)||typeof e!=='object'||Object.keys(e).some(k=>!EVIDENCE_KEYS.has(k))||(Object.hasOwn(e,'supports_claim')&&e.supports_claim!==false)||!ACCESS.has(e.access_level)) throw new Error('InvalidEvidence');
    const id=str(e.id,100);if(!/^[A-Za-z0-9_.:-]{1,100}$/u.test(id)||ids.has(id)) throw new Error('InvalidEvidenceIdentity');ids.add(id);
    return {id,title:str(e.title,500),url:publicURL(e.url),access_level:e.access_level,text:str(e.text||'',6000,true),scope:str(e.scope||'Declared public packet only; not independently retrieved',800),supports_claim:false};
  });
  if (kind === 'measurement_review') {
    if (t.phase !== kind || !t.evidence.length || t.evidence.length > 4) throw new Error('InvalidMeasurementSources');
    for (const e of t.evidence) {
      const row = JSON.parse(e.text);
      if (!/^\d{1,12}$/.test(row.pmid) || e.id !== 'PMID_' + row.pmid ||
          row.source_file !== e.url || row.title !== e.title || !row.locator?.trim() || !row.measurement?.trim() ||
          !['public_text','public_data'].includes(e.access_level)) throw new Error('MissingReviewedMeasurement');
    }
  }
  if (kind === 'bibliographic_review') {
    if (t.phase !== kind || !t.evidence.length || t.evidence.length > 4) throw new Error('InvalidBibliographicPacket');
    for (const e of t.evidence) {
      const row = JSON.parse(e.text);
      if (!/^\d{1,12}$/.test(row.pmid) || e.id !== 'PMID_' + row.pmid ||
          e.url !== 'https://pubmed.ncbi.nlm.nih.gov/' + row.pmid + '/' || e.title !== row.title ||
          e.access_level !== 'metadata_only' || row.measurement !== null || row.material !== null ||
          row.source_file !== '.evar-state/state/latest.json' || row.locator !== 'queue PMID ' + row.pmid) throw new Error('InvalidBibliographicPacket');
    }
  }
  if(new TextEncoder().encode(canonical(t)).length>18_000) throw new Error('TaskPacketTooLarge');
  return t;
}
export function responseSchema(role,ids) {
  if(!ROLES.includes(role)) throw new Error('UnknownRole');
  const schema=structuredClone(protocol.RESPONSE_SCHEMAS[role]);
  schema.properties.evidence_ids.items.enum=ids.length?ids:['__NO_EVIDENCE_ID_ALLOWED__'];
  return schema;
}
export function packet(task,role,outputs) {
  let upstream={};
  if(REVIEWERS.includes(role)) upstream={methods_designer:outputs.methods_designer};
  else if(role==='methods_designer') upstream={planner:outputs.planner,evidence_curator:outputs.evidence_curator};
  else if(role==='developer') upstream={planner:outputs.planner,evidence_curator:outputs.evidence_curator,methods_designer:outputs.methods_designer};
  else if(role==='coordinator') upstream={...outputs};
  return {frozen_task:task,prior_drafts_not_evidence:upstream,all_source_gates_remain_closed:true};
}
export function buildRequest(task,role,outputs) {
  let schema,system;
  if (task.kind === 'bibliographic_review') {
    schema=bibliographySchema(task,role);
    system=protocol.SYSTEM_RULES + '\nYour role: ' + role + '. ' + bibliographyPolicy.instruction + ' ' + bibliographyPolicy.focuses[role];
  } else if (task.kind === 'measurement_review') {
    schema=measurementSchema(task,role);
    system=protocol.SYSTEM_RULES + '\nYour role: ' + role + '. ' + measurementPolicy.instruction;
  } else {
    schema=responseSchema(role,task.evidence.map(e=>e.id));
    system=protocol.SYSTEM_RULES + BREVITY_POLICY + '\nYour role: ' + role + '. ' + protocol.ROLE_DUTIES[role];
  }
  const messages=[{role:'system',content:system}, {role:'user',content:canonical(packet(task,role,outputs))}];
  const request={messages,temperature:0,seed:SEED,max_tokens:MAX_TOKENS,stream:false,response_format:{type:'json_schema',json_schema:schema}};
  if(new TextEncoder().encode(canonical(request)).length>MAX_REQUEST_BYTES) throw new Error('RequestPacketTooLarge');
  return request;
}
export function validateSchema(value,schema) {
  if(schema.type==='object') {
    if(!value||Array.isArray(value)||typeof value!=='object'||canonical(Object.keys(value).sort())!==canonical([...schema.required].sort())) throw new Error('InvalidOutputFields');
    for(const [k,v]of Object.entries(value)) validateSchema(v,schema.properties[k]);
  } else if(schema.type==='array') {
    if(!Array.isArray(value)||value.length>schema.maxItems) throw new Error('InvalidOutputArray');
    for(const item of value) validateSchema(item,schema.items);
  } else if(schema.type==='string') {
    if(typeof value!=='string'||value.length>(schema.maxLength||2000)) throw new Error('InvalidOutputString');
  } else if(schema.type==='boolean'&&typeof value!=='boolean') throw new Error('InvalidOutputBoolean');
  if(Object.hasOwn(schema,'const')&&value!==schema.const) throw new Error('ProtectedOutputConstant');
  if(schema.enum&&!schema.enum.includes(value)) throw new Error('InvalidOutputEnum');
}
export function validateOutput(value,role,ids) {
  validateSchema(value,responseSchema(role,ids));
  if(!value.summary.trim()||!value.next_action.trim()||new Set(value.evidence_ids).size!==value.evidence_ids.length||value.evidence_ids.some(x=>!ids.includes(x))) throw new Error('InvalidOutputEvidence');
  if(role==='methods_designer') {
    for(const [key,v]of Object.entries(value.test_plan)) if((typeof v==='string'&&!v.trim())||(Array.isArray(v)&&v.length===0)) throw new Error('IncompleteTestPlan');
  }
  if(REVIEWERS.includes(role)) for(const [key,v]of Object.entries(value.review)) if(typeof v==='string'&&!v.trim()) throw new Error('IncompleteReview');
  return value;
}
export function extractOutput(raw,role,task) {
  if(!raw||typeof raw!=='object'||Array.isArray(raw)) throw new Error('InvalidProviderResponse');
  const reason=raw.finish_reason??raw.response?.finish_reason;
  if(reason&&reason!=='stop'&&reason!=='end_turn') throw new Error('IncompleteProviderOutput');
  if(raw.usage?.completion_tokens>=MAX_TOKENS) throw new Error('PossiblyTruncatedProviderOutput');
  const content=raw.response;
  const value=typeof content==='string'?JSON.parse(content):content;
  if (task.kind === 'measurement_review') {
    validateSchema(value,measurementSchema(task,role));
    return value;
  }
  if (task.kind === 'bibliographic_review') {
    validateSchema(value,bibliographySchema(task,role));
    return value;
  }
  return validateOutput(value,role,task.evidence.map(e=>e.id));
}
export { protocol };
export function profileDigest(kind) {
  if (kind === 'measurement_review') return sha256(canonical({
    policy_version:'measurement-review-v1',measurementPolicy,base_rules:protocol.SYSTEM_RULES,
    model_id:MODEL_ID,max_tokens:MAX_TOKENS,seed:SEED,max_request_bytes:MAX_REQUEST_BYTES,
    schema:measurementSchema({evidence:[{id:'PMID_example'}]},'methods_designer'),
  }));
  if (kind === 'bibliographic_review') return sha256(canonical({
    policy_version:'bibliography-v2', bibliographyPolicy, base_rules:protocol.SYSTEM_RULES,
    model_id:MODEL_ID,max_tokens:MAX_TOKENS,seed:SEED,max_request_bytes:MAX_REQUEST_BYTES,
    schema:bibliographySchema({evidence:[{id:'PMID_example',text:'{"doi":null}'}]},'methods_designer'),
  }));
  return sha256(canonical({policy_version:'cloudflare-agents-v1',protocol,model_id:MODEL_ID,
    max_tokens:MAX_TOKENS,seed:SEED,max_request_bytes:MAX_REQUEST_BYTES,brevity_policy:BREVITY_POLICY}));
}
