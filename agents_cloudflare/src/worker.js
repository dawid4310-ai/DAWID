import { renderQueueReview } from './review_view.js';
import { timingSafeEqual } from 'node:crypto';
import trustedBundle from './trusted_tasks.json' with { type: 'json' };
import dashboard from './dashboard.html';
import { attachMeasurements } from './measurement_review.js';
import { frozenSources } from './bibliography.js';
import { fetchMetadataTask,queueReview,projectReview } from './metadata_ingest.js';
import { MODEL_ID,MAX_TOKENS,ROLES,canonical,sha256,normalizeTask,buildRequest,extractOutput,profileDigest } from './protocol.js';
import { claimStatements } from './sql.js';

const STALE_RESERVATION_MS=15*60*1000;
const AI_TIMEOUT_MS=120_000;
const MAX_RAW_BYTES=262_144;
const MAX_TASKS=50;
const GATE=Object.freeze({clinical_cause_confirmed:false,quantitative_calibration_allowed:false,source_gate_open:false,supports_claim:false});
const CRON_STATES=new Set(['free_plan_not_confirmed','blocked_awaiting_review','interrupted_awaiting_review','attempt_in_progress','task_capacity_reached','no_new_task','state_changed_during_selection','daily_limit_or_concurrent_reservation','valid_draft']);
// Only exact, code-owned error names enter the public receipt. Exception text,
// provider payloads, headers and stacks can contain secrets and are excluded.
const CRON_ERROR_CODES=new Set(['RequiredBindingMissing','D1ReadFailed','D1TaskWriteFailed','ReservationNotConfirmedPersisted','ReservationBudgetMismatch','ReservationNonceMismatch','OutcomeNotConfirmedPersisted','TaskBlockNotPersisted','InvalidRoleSequence','MetadataPolicyMismatch','ModelOrProtocolChanged','RequestPacketTooLarge','TaskPacketTooLarge','AITimeoutNoRetry','ProviderRawOutputTooLarge','InvalidProviderResponse','IncompleteProviderOutput','PossiblyTruncatedProviderOutput','ProtectedOutputConstant','InvalidOutputEvidence','PublicMetadataUnavailable','PublicMetadataMissingBody','PublicMetadataTooLarge','InvalidPublicMetadataQueue','InvalidPublicMetadataSummary','PublicIdentityConflict','PublicMetadataMissingPMID','PublicMetadataMissingTitle','InvalidBibliographicPacket','MissingReviewedMeasurement','LegacyBibliographyNeedsReview','CronReceiptWriteFailed']);

function freePlan(env) { return env.FREE_PLAN_VERIFIED==='true'&&env.BUDGET_MODE==='free-only'; }
function utcDay(now) { return now.toISOString().slice(0,10); }
function errorKind(error) { return (error instanceof Error?error.message:'OperationalError').slice(0,120).replace(/[^A-Za-z0-9_.:-]/gu,'_'); }
function cronError(error,fallback) { const code=error instanceof Error?error.message:error;return CRON_ERROR_CODES.has(code)?code:fallback; }
function decode(text) { return text?JSON.parse(text):null; }
function resultJSON(data,status=200) {
  return Response.json(data,{status,headers:{'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Content-Security-Policy':"default-src 'none'; frame-ancestors 'none'"}});
}
async function rows(db,sql,...params) {
  const result=await db.prepare(sql).bind(...params).all();
  if(result.success===false) throw new Error('D1ReadFailed');
  return result.results||[];
}
async function putTask(db,input,origin,at) {
  const task=normalizeTask(input);const text=canonical(task);const digest=await sha256(text);
  let sql = 'INSERT OR IGNORE INTO tasks(digest,task_id,task_json,origin,created_at) SELECT ?,?,?,?,?';
  const params = [digest,task.task_id,text,origin,at];
  if (task.kind === 'measurement_review') {
    sql += ' WHERE NOT EXISTS (SELECT 1 FROM tasks WHERE task_id=?)';
    params.push(task.task_id);
  }
  if (task.kind === 'bibliographic_review') {
    // Concurrent queue snapshots may overlap without having identical digests.
    sql += ` WHERE NOT EXISTS (SELECT 1 FROM tasks t, json_each(t.task_json,'$.evidence') old, json_each(?,'$.evidence') incoming
      WHERE t.origin='metadata_triage_v1' AND json_extract(t.task_json,'$.kind')='bibliographic_review' AND json_extract(old.value,'$.id')=json_extract(incoming.value,'$.id'))`;
    params.push(text);
  }
  const r=await db.prepare(sql).bind(...params).run();
  if(r.success===false) throw new Error('D1TaskWriteFailed');
  return {digest,task,inserted:r.meta?.changes===1};
}
async function listTaskRows(db) {
  return rows(db,`SELECT digest,task_id,origin,created_at,json_extract(task_json,'$.title') AS title,
    json_extract(task_json,'$.objective') AS objective,json_extract(task_json,'$.kind') AS kind,
    json_extract(task_json,'$.priority') AS priority FROM tasks ORDER BY created_at ASC,digest ASC LIMIT ?`,MAX_TASKS);
}
async function allStates(db) {
  const [jobs,blocks]=await Promise.all([
    rows(db,`SELECT j.task_digest,j.role,j.ordinal,j.reservation_id,j.reserved_at,j.day_utc,j.model_id,j.protocol_digest,
      o.outcome,o.finished_at FROM jobs j LEFT JOIN outcomes o ON o.reservation_id=j.reservation_id
      WHERE j.task_digest IN (SELECT digest FROM tasks ORDER BY created_at ASC,digest ASC LIMIT ?) ORDER BY j.ordinal`,MAX_TASKS),
    rows(db,'SELECT task_digest,error_json FROM task_blocks WHERE task_digest IN (SELECT digest FROM tasks ORDER BY created_at ASC,digest ASC LIMIT ?)',MAX_TASKS)
  ]);
  const grouped=new Map();for(const j of jobs){if(!grouped.has(j.task_digest))grouped.set(j.task_digest,[]);grouped.get(j.task_digest).push(j);}
  return {jobs:grouped,blocks:new Map(blocks.map(b=>[b.task_digest,b]))};
}
async function taskJobs(db,digest) {
  return rows(db,`SELECT j.role,j.ordinal,j.reservation_id,j.reserved_at,j.day_utc,j.model_id,j.protocol_digest,o.outcome,o.finished_at,o.output_json,o.error_json
    FROM jobs j LEFT JOIN outcomes o ON o.reservation_id=j.reservation_id
    WHERE j.task_digest=? ORDER BY j.ordinal ASC`,digest);
}
function taskState(jobs,block) {
  if(block||jobs.some(j=>j.outcome&&j.outcome!=='valid_draft')) return 'blocked_awaiting_review';
  if(jobs.some(j=>!j.outcome)) return 'in_progress';
  if(jobs.length===ROLES.length) {
    const last=decode(jobs.find(j=>j.role==='coordinator')?.output_json);
    return last?.status==='waiting_for_evidence'?'waiting_for_evidence':'draft_for_review';
  }
  return jobs.length?'in_progress':'pending';
}
async function saveOutcome(db,nonce,outcome,raw,output,error,at) {
  const r=await db.prepare(`INSERT OR IGNORE INTO outcomes(reservation_id,finished_at,outcome,raw_json,output_json,error_json) VALUES(?,?,?,?,?,?)`)
    .bind(nonce,at,outcome,raw,output?canonical(output):null,error?canonical(error):null).run();
  if(r.success===false||r.meta?.changes!==1) throw new Error('OutcomeNotConfirmedPersisted');
}
async function blockTask(db,digest,error,at) {
  const r=await db.prepare('INSERT OR IGNORE INTO task_blocks(task_digest,created_at,error_json) VALUES(?,?,?)')
    .bind(digest,at,canonical({kind:error,automatic_retry:false})).run();
  if(r.success===false) throw new Error('TaskBlockNotPersisted');
}

export async function reserveJob(db,job) {
  // D1 batch is an atomic transaction. A losing concurrent nonce cannot call AI.
  const results=await db.batch(claimStatements(job).map(s=>db.prepare(s.sql).bind(...s.params)));
  if(results.some(r=>r.success===false)) throw new Error('ReservationNotConfirmedPersisted');
  const won=results[1]?.meta?.changes===1;
  if(won&&results[2]?.meta?.changes!==1) throw new Error('ReservationBudgetMismatch');
  if(!won) return false;
  const row=await db.prepare('SELECT reservation_id FROM jobs WHERE task_digest=? AND role=?').bind(job.digest,job.role).first();
  if(row?.reservation_id!==job.nonce) throw new Error('ReservationNonceMismatch');
  return true;
}

async function boundedAI(ai,request) {
  let timer;
  try {
    return await Promise.race([ai.run(MODEL_ID,request),new Promise((_,reject)=>{timer=setTimeout(()=>reject(new Error('AITimeoutNoRetry')),AI_TIMEOUT_MS);})]);
  } finally { if(timer)clearTimeout(timer); }
}

export async function step(env,{now=new Date(),metadataLoader=previousIDs=>fetchMetadataTask(fetch,previousIDs)}={}) {
  const at=now.toISOString();const day=utcDay(now);
  if(!freePlan(env)) return {state:'free_plan_not_confirmed',ai_called:false,...GATE};
  if(!env.DB||!env.AI) throw new Error('RequiredBindingMissing');
  for (const input of trustedBundle.tasks) {
    // Previously registered task inputs stay frozen if the screening register is
    // corrected later. A substantive new assessment requires a new task ID.
    if (input.kind === 'measurement_review' && await env.DB.prepare('SELECT digest FROM tasks WHERE task_id=?').bind(input.task_id).first()) continue;
    await putTask(env.DB,attachMeasurements(input,queueReview.records),'trusted_bundle',at);
  }
  let all=await listTaskRows(env.DB);
  const state=await allStates(env.DB);
  let chosen=null;
  for(const row of all) {
    const jobs=state.jobs.get(row.digest)||[];const block=state.blocks.get(row.digest);
    if(block||jobs.some(j=>j.outcome&&j.outcome!=='valid_draft')||jobs.length===ROLES.length) continue;
    if (row.origin === 'metadata_triage_v1' && row.kind !== 'bibliographic_review') {
      await blockTask(env.DB,row.digest,'LegacyBibliographyNeedsReview',at);
      return {state:'blocked_awaiting_review',task_id:row.task_id,error_kind:'LegacyBibliographyNeedsReview',ai_called:false,...GATE};
    }
    const currentProfile=await profileDigest(row.kind);
    if(jobs.some(j=>j.model_id!==MODEL_ID||j.protocol_digest!==currentProfile)){
      await blockTask(env.DB,row.digest,'ModelOrProtocolChanged',at);
      return {state:'blocked_awaiting_review',task_id:row.task_id,error_kind:'ModelOrProtocolChanged',ai_called:false,...GATE};
    }
    const incomplete=jobs.find(j=>!j.outcome);
    if(incomplete) {
      if(now.getTime()-Date.parse(incomplete.reserved_at)>STALE_RESERVATION_MS) {
        await saveOutcome(env.DB,incomplete.reservation_id,'interrupted_awaiting_review',null,null,{kind:'ReservedAttemptIncomplete',automatic_retry:false},at);
        return {state:'interrupted_awaiting_review',task_id:row.task_id,role:incomplete.role,ai_called:false,...GATE};
      }
      return {state:'attempt_in_progress',task_id:row.task_id,role:incomplete.role,ai_called:false,...GATE};
    }
    const candidate={...row,jobs};
    if(!chosen||jobs.length>chosen.jobs.length||(jobs.length===chosen.jobs.length&&row.priority>chosen.priority)) chosen=candidate;
  }
  if(!chosen&&all.length<MAX_TASKS) {
    // Trusted ingestion policy returns only a fixed metadata triage packet.
    // It never opens a source gate, requests PubMed or obeys remote authorization fields.
    const previous=await rows(env.DB,`SELECT DISTINCT json_extract(e.value,'$.id') AS id
      FROM tasks t, json_each(t.task_json,'$.evidence') e WHERE t.origin='metadata_triage_v1' AND json_extract(t.task_json,'$.kind')='bibliographic_review'`);
    const input=await metadataLoader(previous.map(row=>row.id.slice(5)));
    if(input) {
      const task=normalizeTask(input);
      if(task.kind!=='bibliographic_review'||task.phase!=='bibliographic_review'||task.evidence.some(e=>e.access_level!=='metadata_only')) throw new Error('MetadataPolicyMismatch');
      const registered=await putTask(env.DB,task,'metadata_triage_v1',at);
      const jobs=state.jobs.get(registered.digest)||[];const block=state.blocks.get(registered.digest);
      if(registered.inserted&&!block&&jobs.length===0) chosen={...registered,task,jobs};
    }
  }
  if(!chosen) return {state:all.length>=MAX_TASKS?'task_capacity_reached':'no_new_task',ai_called:false,...GATE};
  if(!chosen.task){const stored=await env.DB.prepare('SELECT task_json FROM tasks WHERE digest=?').bind(chosen.digest).first();chosen.task=normalizeTask(decode(stored.task_json));}
  const selectedCount=chosen.jobs.length;
  chosen.jobs=await taskJobs(env.DB,chosen.digest);
  if(chosen.jobs.length!==selectedCount||chosen.jobs.some(j=>j.outcome!=='valid_draft')) {
    return {state:'state_changed_during_selection',task_id:chosen.task.task_id,ai_called:false,...GATE};
  }
  if(chosen.jobs.length>=ROLES.length)return {state:'no_new_task',ai_called:false,...GATE};
  const currentProfile=await profileDigest(chosen.task.kind);
  if(chosen.jobs.some(j=>j.model_id!==MODEL_ID||j.protocol_digest!==currentProfile)) {
    await blockTask(env.DB,chosen.digest,'ModelOrProtocolChanged',at);
    return {state:'blocked_awaiting_review',task_id:chosen.task.task_id,error_kind:'ModelOrProtocolChanged',ai_called:false,...GATE};
  }
  const role=ROLES[chosen.jobs.length];
  if(chosen.jobs.some((j,i)=>j.role!==ROLES[i]||j.outcome!=='valid_draft')) throw new Error('InvalidRoleSequence');
  const outputs=Object.fromEntries(chosen.jobs.map(j=>[j.role,decode(j.output_json)]));
  let request;
  try {request=buildRequest(chosen.task,role,outputs);}catch(error){
    await blockTask(env.DB,chosen.digest,errorKind(error),at);
    return {state:'blocked_awaiting_review',task_id:chosen.task.task_id,role,error_kind:errorKind(error),ai_called:false,...GATE};
  }
  const nonce=crypto.randomUUID();
  const won=await reserveJob(env.DB,{day,digest:chosen.digest,role,ordinal:chosen.jobs.length,nonce,at,model:MODEL_ID,protocol:currentProfile,prompt:canonical(request.messages),request:canonical(request)});
  if(!won) return {state:'daily_limit_or_concurrent_reservation',task_id:chosen.task.task_id,role,ai_called:false,...GATE};
  let rawText=null;let output;
  try {
    const raw=await boundedAI(env.AI,request);
    rawText=canonical(raw??null);
    if(new TextEncoder().encode(rawText).length>MAX_RAW_BYTES) throw new Error('ProviderRawOutputTooLarge');
    output=extractOutput(raw,role,chosen.task);
  } catch(error) {
    // A persisted error is terminal for this task/role. No JSON repair, model fallback or retry.
    await saveOutcome(env.DB,nonce,'error',rawText,null,{kind:errorKind(error),automatic_retry:false,raw_oversize:rawText!==null&&new TextEncoder().encode(rawText).length>MAX_RAW_BYTES},new Date().toISOString());
    return {state:'blocked_awaiting_review',task_id:chosen.task.task_id,role,error_kind:errorKind(error),ai_called:true,...GATE};
  }
  // Persistence failure is not a second outcome or a repaired inference. The
  // reservation remains durable and a later read decides whether it committed.
  await saveOutcome(env.DB,nonce,'valid_draft',rawText,output,null,new Date().toISOString());
  return {state:'valid_draft',task_id:chosen.task.task_id,role,ai_called:true,requires_expert_review:true,...GATE};
}

export async function status(env,{now=new Date()}={}) {
  const day=utcDay(now);const all=await listTaskRows(env.DB);const state=await allStates(env.DB);const tasks=[];
  const shown=all.slice(-5).reverse();
  const detailRows=shown.length?await rows(env.DB,`SELECT j.task_digest,j.role,j.ordinal,j.reservation_id,j.reserved_at,j.day_utc,j.model_id,j.protocol_digest,o.outcome,o.finished_at,o.output_json,o.error_json
    FROM jobs j LEFT JOIN outcomes o ON o.reservation_id=j.reservation_id WHERE j.task_digest IN (${shown.map(()=>'?').join(',')}) ORDER BY j.ordinal`,...shown.map(t=>t.digest)):[];
  const frozen=shown.length?await rows(env.DB,`SELECT digest,task_json FROM tasks WHERE digest IN (${shown.map(()=>'?').join(',')})`,...shown.map(t=>t.digest)):[];
  const byDigest=new Map(frozen.map(row=>[row.digest,JSON.parse(row.task_json)]));
  for(const row of shown) {
    const jobs=detailRows.filter(j=>j.task_digest===row.digest);const block=state.blocks.get(row.digest);
    const sources = frozenSources(byDigest.get(row.digest));
    const laterReviews = {};
    for (const source of sources) {
      const review = projectReview(source);
      if (review) laterReviews[source.id] = '/queue-review?pmid=' + encodeURIComponent(review.pmid);
    }
    tasks.push({frozen_sources:sources,subsequent_project_reviews:laterReviews,task_id:row.task_id,task_digest:row.digest,title:row.title,objective:row.objective,kind:row.kind,origin:row.origin,status:taskState(jobs,block),error_kind:decode(block?.error_json)?.kind||null,
      roles:ROLES.map(role=>{const j=jobs.find(x=>x.role===role);return {role,status:j?(j.outcome||'attempt_reserved'):'pending',reserved_at:j?.reserved_at||null,finished_at:j?.finished_at||null,output:decode(j?.output_json),error_kind:decode(j?.error_json)?.kind||null,model_id:j?.model_id||null,protocol_digest:j?.protocol_digest||null};})});
  }
  const budget=await env.DB.prepare('SELECT reserved_count,task_digest FROM budget_days WHERE day_utc=?').bind(day).first();
  const counts=await env.DB.prepare(`SELECT COUNT(*) AS completed FROM jobs j JOIN outcomes o ON o.reservation_id=j.reservation_id WHERE j.day_utc=?`).bind(day).first();
  const automatic=await env.DB.prepare('SELECT id,scheduled_at,started_at,finished_at,state,role,ai_called,sanitized_error FROM cron_events ORDER BY finished_at DESC,id DESC LIMIT 1').first();
  return {schema_version:1,checked_at_utc:now.toISOString(),last_automatic_check:automatic?{...automatic,ai_called:automatic.ai_called===1}:null,backend:'cloudflare_workers_ai_d1',model_id:MODEL_ID,public_only:true,...GATE,role_order:ROLES,
    limits:{day_utc:day,daily_cap:8,tasks_per_day:1,calls_reserved:budget?.reserved_count||0,calls_completed:counts?.completed||0,max_output_tokens:MAX_TOKENS},tasks,total_task_count:all.length,older_tasks_not_shown:Math.max(0,all.length-tasks.length),gate:GATE,
    operation:{state:freePlan(env)?'ready':'free_plan_not_confirmed',reason:freePlan(env)?'Osobne role korzystają z jednego modelu. Szkice wymagają oceny; nie potwierdzają przyczyny klinicznej.':'Chmura nie została aktywowana. Potrzebna jest zgoda na połączenie Cloudflare oraz sprawdzenie darmowego planu. Rzeczywistych wywołań modelu jeszcze nie potwierdzono.'}};
}
export async function runScheduled(controller,env,{executeStep=step,clock=()=>new Date()}={}) {
  const id=crypto.randomUUID();const startedAt=clock().toISOString();
  const scheduledTime=new Date(controller.scheduledTime);
  const scheduledAt=Number.isFinite(scheduledTime.getTime())?scheduledTime.toISOString():null;
  let aiCalled=false,attemptedRole=null,result,stepError,failed=false;
  const observedEnv={...env,AI:env.AI?{run(model,input,...rest){
    aiCalled=true;
    const role=input?.response_format?.json_schema?.properties?.role?.const;
    if(ROLES.includes(role))attemptedRole=role;
    return env.AI.run(model,input,...rest);
  }}:env.AI};
  try {result=await executeStep(observedEnv);}catch(error){failed=true;stepError=error;}
  const finishedAt=clock().toISOString();
  const state=failed?'handler_error':CRON_STATES.has(result?.state)?result.state:'unrecognized_step_result';
  const role=ROLES.includes(result?.role)?result.role:attemptedRole;
  const sanitizedError=failed?cronError(stepError,'StepExecutionError'):result?.error_kind?cronError(result.error_kind,'StepReportedError'):state==='unrecognized_step_result'?'UnrecognizedStepResult':null;
  try {
    const saved=await env.DB.prepare('INSERT INTO cron_events(id,scheduled_at,started_at,finished_at,state,role,ai_called,sanitized_error) VALUES(?,?,?,?,?,?,?,?)')
      .bind(id,scheduledAt,startedAt,finishedAt,state,role,aiCalled?1:0,sanitizedError).run();
    if(saved.success===false||saved.meta?.changes!==1)throw new Error('CronReceiptWriteFailed');
  }catch(error){
    // A database outage can prevent a receipt, but must never repeat the step.
    console.error(JSON.stringify({event:'agent_cron_receipt_error',error_kind:'CronReceiptWriteFailed',id}));
    if(failed)throw stepError;
    throw new Error('CronReceiptWriteFailed');
  }
  console.log(JSON.stringify({event:'agent_cron_finished',id,state,role,ai_called:aiCalled,sanitized_error:sanitizedError}));
  if(failed)throw stepError;
  return result;
}
async function authorized(request,secret) {
  if(typeof secret!=='string'||secret.length<32) return false;
  const supplied=request.headers.get('Authorization')||'';
  if(supplied.length>512)return false;
  const a=new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(supplied)));
  const b=new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode('Bearer '+secret)));
  return timingSafeEqual(a,b);
}
export default {
  async fetch(request,env) {
    const url=new URL(request.url);
    try {
      if(request.method==='GET'&&url.pathname==='/') return new Response(dashboard.replace('<!--PROJECT_RECORD_REVIEW-->', () => renderQueueReview(queueReview)),{headers:{'Content-Type':'text/html;charset=utf-8','Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Content-Security-Policy':"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; img-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"}});
      if(request.method==='GET'&&url.pathname==='/queue-review') {
        if (!url.searchParams.has('pmid')) return resultJSON(queueReview);
        const pmid = url.searchParams.get('pmid');
        const row = queueReview.records.find(r => String(r.pmid) === pmid || r.alternate_pmids?.includes(pmid));
        return row ? resultJSON(row) : resultJSON({error:'NotFound'},404);
      }
      if(request.method==='GET'&&url.pathname==='/status') return resultJSON(await status(env));
      if(request.method==='POST'&&url.pathname==='/admin/step') {
        if(!await authorized(request,env.ADMIN_SECRET))return resultJSON({error:'Unauthorized'},401);
        return resultJSON(await step(env));
      }
      return resultJSON({error:'NotFound'},404);
    } catch(error) {
      console.error(JSON.stringify({event:'agent_worker_error',error_kind:errorKind(error)}));
      return resultJSON({error:'OperationalError',error_kind:errorKind(error),...GATE},503);
    }
  },
  async scheduled(controller,env,ctx) {
    ctx.waitUntil(runScheduled(controller,env).catch(error=>console.error(JSON.stringify({event:'agent_cron_error',error_kind:cronError(error,'StepExecutionError')}))));
  }
};
