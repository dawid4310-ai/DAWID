import assert from 'node:assert/strict';
import {mkdtemp,readFile,rm} from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import {createRequire} from 'node:module';
import {test} from 'node:test';
import {fileURLToPath} from 'node:url';
import {normalizeTask,buildRequest,packet,ROLES,REVIEWERS,MAX_REQUEST_BYTES,MODEL_ID,profileDigest} from '../src/protocol.js';

const tools=createRequire(import.meta.url);
const {Miniflare,convertV4MiniflareOptions}=tools('miniflare');
const esbuild=tools('esbuild');
const root=path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const bundle=JSON.parse(await readFile(path.join(root,'src/trusted_tasks.json'),'utf8'));
const schema=await readFile(path.join(root,'schema.sql'),'utf8');

async function app(free=true) {
  const tmp=await mkdtemp(path.join(os.tmpdir(),'evar-cf-mock-'));
  const out=path.join(tmp,'worker.mjs');
  await esbuild.build({entryPoints:[path.join(root,'test/mock_entry.js')],outfile:out,bundle:true,format:'esm',platform:'browser',external:['node:crypto'],loader:{'.html':'text'},logLevel:'silent'});
  // Miniflare5 V4 adapter scriptPath produced an internal startup error here;
  // the exact same esbuild bytes passed as script start correctly. No code is
  // replaced by this loader workaround, and both observations are preserved.
  const script=await readFile(out,'utf8');
  const mf=new Miniflare(convertV4MiniflareOptions({modules:true,script,compatibilityDate:'2026-11-30',compatibilityFlags:['nodejs_compat'],d1Databases:{DB:'evar-local-fixture'},bindings:{FREE_PLAN_VERIFIED:free?'true':'false',BUDGET_MODE:'free-only',ADMIN_SECRET:'fixture-secret-32-characters-long-only'},cf:false,outboundService:()=>new Response('External network disabled in test',{status:503})}));
  let db;
  try {db=await mf.getD1Database('DB');
  // SQLite schema and immutable triggers run in the real local D1 emulator.
  // D1 exec is line-oriented. Feed complete original statements individually;
  // trigger bodies remain a single statement, including their inner semicolon.
  let pending=[];
  for(const line of schema.split('\n')) {
    if(!line.trim())continue;
    pending.push(line);
    if(line.trim().endsWith(';')){await db.prepare(pending.join('\n')).run();pending=[];}
  }
  assert.equal(pending.length,0);
  await db.exec('CREATE TABLE mock_calls(id INTEGER PRIMARY KEY,model TEXT NOT NULL,request_json TEXT NOT NULL)');
  await db.exec('CREATE TABLE mock_step_calls(id INTEGER PRIMARY KEY)');
  }catch(error){await mf.dispose().catch(()=>{});await rm(tmp,{recursive:true,force:true});throw error;}
  return {mf,db,async close(){await mf.dispose();await rm(tmp,{recursive:true,force:true});},async invoke(query=''){const r=await mf.dispatchFetch('http://local/test/step'+query);return {http:r.status,data:await r.json()};}};
}
async function count(db,table){return (await db.prepare('SELECT COUNT(*) AS n FROM '+table).first()).n;}

test('Free plan guard prevents all reservations and model calls',async()=>{
  const a=await app(false);try{const r=await a.invoke();assert.equal(r.data.state,'free_plan_not_confirmed');assert.equal(await count(a.db,'jobs'),0);assert.equal(await count(a.db,'mock_calls'),0);}finally{await a.close();}
});
test('eight actual D1 reservations and mock roles; GET and repeated step cannot infer',async()=>{
  const a=await app();try{
    for(const role of ROLES){const r=await a.invoke();assert.equal(r.http,200);assert.equal(r.data.role,role);assert.equal(r.data.state,'valid_draft');assert.equal(r.data.supports_claim,false);}
    assert.equal(await count(a.db,'jobs'),8);assert.equal(await count(a.db,'outcomes'),8);assert.equal(await count(a.db,'mock_calls'),8);
    const calls=(await a.db.prepare('SELECT model,request_json FROM mock_calls ORDER BY id').all()).results;
    assert.ok(calls.every(x=>x.model===MODEL_ID));
    const review=calls.filter((_,i)=>REVIEWERS.includes(ROLES[i])).map(x=>JSON.parse(x.request_json).messages[1].content);
    assert.equal(new Set(review).size,1);
    const status=await a.mf.dispatchFetch('http://local/status');const s=await status.json();assert.equal(s.tasks[0].status,'draft_for_review');assert.equal(s.gate.source_gate_open,false);
    const again=await a.invoke();assert.equal(again.data.state,'no_new_task');
    await a.mf.dispatchFetch('http://local/');assert.equal(await count(a.db,'mock_calls'),8);
    await assert.rejects(a.db.prepare("UPDATE outcomes SET raw_json='{}'").run());
  }finally{await a.close();}
});
test('concurrent steps never double-execute a role',async()=>{
  const a=await app();try{
    const r=await Promise.all([a.invoke(),a.invoke()]);
    const calls=(await a.db.prepare('SELECT request_json FROM mock_calls ORDER BY id').all()).results;
    // If the first call finishes before the second selection, the second
    // invocation may legitimately advance the next role. Each role is once.
    assert.ok(calls.length>=1&&calls.length<=2);
    const roles=calls.map(x=>JSON.parse(x.request_json).response_format.json_schema.properties.role.const);
    assert.equal(new Set(roles).size,calls.length);
    assert.equal(await count(a.db,'jobs'),calls.length);
    assert.ok(r.some(x=>x.data.state==='valid_draft'));
  }finally{await a.close();}
});
test('D1 reservation error prevents the model call',async()=>{
  const a=await app();try{const r=await a.invoke('?mode=reservation_error');assert.equal(r.http,500);assert.equal(await count(a.db,'mock_calls'),0);assert.equal(await count(a.db,'jobs'),0);}finally{await a.close();}
});
for(const mode of ['provider_error','unknown_id','claim','truncated'])test('terminal error is preserved without retry: '+mode,async()=>{
  const a=await app();try{const r=await a.invoke('?mode='+mode);assert.equal(r.data.state,'blocked_awaiting_review');assert.equal(await count(a.db,'jobs'),1);assert.equal(await count(a.db,'outcomes'),1);const o=await a.db.prepare('SELECT * FROM outcomes').first();assert.equal(o.outcome,'error');if(mode!=='provider_error')assert.ok(o.raw_json);await a.invoke();assert.equal(await count(a.db,'mock_calls'),1);}finally{await a.close();}
});
test('a second task cannot consume another call in the same UTC day',async()=>{
  const a=await app();try{for(const _ of ROLES)await a.invoke();const r=await a.invoke('?metadata=1');assert.equal(r.data.ai_called,false);assert.equal(await count(a.db,'mock_calls'),8);assert.equal(await count(a.db,'tasks'),2);const next=await a.invoke('?now=2026-12-01T01:00:00Z');assert.equal(next.data.state,'valid_draft');assert.equal(await count(a.db,'mock_calls'),9);}finally{await a.close();}
});
test('reserved crash becomes interrupted without a repeated model call',async()=>{
  const a=await app();try{
    await a.invoke('?mode=reservation_error');const t=await a.db.prepare('SELECT digest FROM tasks').first();
    await a.db.prepare('INSERT INTO budget_days VALUES(?,?,?)').bind('2026-11-30',t.digest,1).run();
    await a.db.prepare('INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?,?,?)').bind(t.digest,'planner',0,'fixture-crash','2026-11-30','2026-11-30T10:00:00Z',MODEL_ID,await profileDigest(),'[]','{}').run();
    const r=await a.invoke();assert.equal(r.data.state,'interrupted_awaiting_review');assert.equal(await count(a.db,'mock_calls'),0);assert.equal((await a.db.prepare('SELECT outcome FROM outcomes').first()).outcome,'interrupted_awaiting_review');
  }finally{await a.close();}
});
test('protocol rejects authority fields, unknown identifiers and oversized complete requests',()=>{
  const t=normalizeTask(bundle.tasks[0]);assert.throws(()=>normalizeTask({...t,clinical_cause_confirmed:'yes'}));
  assert.throws(()=>normalizeTask({...t,evidence:t.evidence.map(e=>({...e,supports_claim:1}))}));
  const outputs=Object.fromEntries(ROLES.slice(0,7).map(r=>[r,{summary:'x'.repeat(5000)}]));
  assert.throws(()=>buildRequest(t,'coordinator',outputs),/RequestPacketTooLarge/);
  assert.equal(MAX_REQUEST_BYTES,23000);
  const base={methods_designer:{example:'same method draft'},planner:{excluded:true},reviewer_causal:{excluded:true}};
  assert.equal(new Set(REVIEWERS.map(r=>JSON.stringify(packet(t,r,base)))).size,1);
});

test('scheduled no-new-task receipts are immutable, indexed and independent of GET time',async()=>{
  const a=await app();try{
    for(const _ of ROLES)await a.invoke();
    const before=(await a.db.prepare('SELECT * FROM outcomes ORDER BY reservation_id').all()).results;
    const result=await a.mf.dispatchFetch('http://local/test/scheduled');assert.equal((await result.json()).state,'no_new_task');
    const receipt=await a.db.prepare('SELECT * FROM cron_events').first();
    assert.equal(receipt.scheduled_at,'2026-11-30T12:00:00.000Z');assert.equal(receipt.started_at,'2026-11-30T12:00:01.000Z');assert.equal(receipt.finished_at,'2026-11-30T12:00:02.000Z');
    assert.equal(receipt.state,'no_new_task');assert.equal(receipt.role,null);assert.equal(receipt.ai_called,0);assert.equal(receipt.sanitized_error,null);
    for(let i=0;i<2;i++){
      const response=await a.mf.dispatchFetch('http://local/status');const data=await response.json();
      assert.equal(data.last_automatic_check.id,receipt.id);assert.equal(data.last_automatic_check.finished_at,receipt.finished_at);assert.equal(data.last_automatic_check.ai_called,false);
      assert.notEqual(data.checked_at_utc,receipt.finished_at);
    }
    await a.mf.dispatchFetch('http://local/');assert.equal(await count(a.db,'cron_events'),1);assert.equal(await count(a.db,'mock_step_calls'),1);assert.equal(await count(a.db,'mock_calls'),8);
    assert.deepEqual((await a.db.prepare('SELECT * FROM outcomes ORDER BY reservation_id').all()).results,before);
    await assert.rejects(a.db.prepare("UPDATE cron_events SET state='changed'").run());await assert.rejects(a.db.prepare('DELETE FROM cron_events').run());
    await assert.rejects(a.db.prepare('INSERT OR REPLACE INTO cron_events SELECT * FROM cron_events').run());
    const query=(await a.db.prepare('EXPLAIN QUERY PLAN SELECT id FROM cron_events ORDER BY finished_at DESC,id DESC LIMIT 1').all()).results;
    assert.ok(query.some(row=>row.detail.includes('cron_events_latest')));
  }finally{await a.close();}
});
test('scheduled step exception gets one sanitized durable receipt without retry',async()=>{
  const a=await app();try{
    const response=await a.mf.dispatchFetch('http://local/test/scheduled?mode=handler_error');assert.equal(response.status,500);
    const receipt=await a.db.prepare('SELECT * FROM cron_events').first();
    assert.equal(receipt.state,'handler_error');assert.equal(receipt.sanitized_error,'StepExecutionError');assert.equal(receipt.ai_called,0);assert.equal(receipt.role,null);
    const status=await (await a.mf.dispatchFetch('http://local/status')).json();assert.equal(status.last_automatic_check.id,receipt.id);assert.ok(!JSON.stringify(status).includes('fixture-private-value'));
    assert.equal(await count(a.db,'mock_step_calls'),1);assert.equal(await count(a.db,'jobs'),0);assert.equal(await count(a.db,'mock_calls'),0);assert.equal(await count(a.db,'cron_events'),1);
  }finally{await a.close();}
});
test('scheduled receipt preserves the actual AI attempt when outcome persistence fails',async()=>{
  const a=await app();try{
    const response=await a.mf.dispatchFetch('http://local/test/scheduled?mode=outcome_persistence_error');assert.equal(response.status,500);
    const receipt=await a.db.prepare('SELECT * FROM cron_events').first();
    assert.equal(receipt.state,'handler_error');assert.equal(receipt.sanitized_error,'OutcomeNotConfirmedPersisted');assert.equal(receipt.ai_called,1);assert.equal(receipt.role,'planner');
    assert.equal(await count(a.db,'mock_step_calls'),1);assert.equal(await count(a.db,'mock_calls'),1);assert.equal(await count(a.db,'jobs'),1);assert.equal(await count(a.db,'outcomes'),0);
    await a.invoke();await a.mf.dispatchFetch('http://local/status');
    assert.equal(await count(a.db,'mock_calls'),1);assert.equal(await count(a.db,'cron_events'),1);
  }finally{await a.close();}
});

test('bibliographic roles use only per-publication actions; frozen mappings survive GET and midnight',async()=>{
  const a=await app();try {
    for(const _ of ROLES) await a.invoke();
    await a.invoke('?metadata=1');
    const next='?metadata=1&now=2026-12-01T10:00:00Z';
    for (const role of ROLES) {
      const r=await a.invoke(next);
      assert.equal(r.data.role,role);assert.equal(r.data.state,'valid_draft');
    }
    const s=await (await a.mf.dispatchFetch('http://local/status')).json();
    const t=s.tasks.find(t=>t.kind==='bibliographic_review');
    assert.equal(t.frozen_sources[0].pmid,'100001');
    assert.equal(t.frozen_sources[0].measurement,null);
    assert.equal(t.frozen_sources[0].locator,'queue PMID 100001');
    for (const r of t.roles) {
      assert.deepEqual(Object.keys(r.output.records),['PMID_100001']);
      assert.equal(r.output.supports_claim,false);
      assert.equal(r.output.test_plan,undefined);
    }
    const again=await a.invoke('?metadata=1&now=2026-12-02T10:00:00Z');
    assert.equal(again.data.state,'no_new_task');
    assert.equal(await count(a.db,'mock_calls'),16);
  }finally{await a.close();}
});
