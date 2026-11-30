import assert from 'node:assert/strict';
import {mkdtemp,readFile,rm} from 'node:fs/promises';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';
import {ROLES} from '../src/protocol.js';

const tools=createRequire(import.meta.url);
const {Miniflare,convertV4MiniflareOptions}=tools('miniflare');
const esbuild=tools('esbuild');
const root=path.dirname(path.dirname(fileURLToPath(import.meta.url)));
// Wrangler config is currently strict JSON despite its .jsonc suffix. Read the
// real deployed compatibility profile; do not silently substitute a test one.
const config=JSON.parse(await readFile(path.join(root,'wrangler.jsonc'),'utf8'));
const schema=await readFile(path.join(root,'schema.sql'),'utf8');
const SUMMARY='https://raw.githubusercontent.com/dawid4310-ai/DAWID/main/.evar-state/public_summary.json';
const REDIRECT='https://blocked-redirect.invalid/not-allowed';

async function nativeApp(flags) {
  const tmp=await mkdtemp(path.join(os.tmpdir(),'evar-native-fetch-'));
  let mf,mode='empty';const outbound=[];
  try {
    const out=path.join(tmp,'worker.mjs');
    await esbuild.build({entryPoints:[path.join(root,'test/native_fetch_entry.js')],outfile:out,bundle:true,format:'esm',platform:'browser',external:['node:crypto'],loader:{'.html':'text'},logLevel:'silent'});
    mf=new Miniflare(convertV4MiniflareOptions({
      modules:true,script:await readFile(out,'utf8'),compatibilityDate:config.compatibility_date,compatibilityFlags:flags,
      d1Databases:{DB:'evar-native-fixture'},cf:false,
      bindings:{FREE_PLAN_VERIFIED:'true',BUDGET_MODE:'free-only',ADMIN_SECRET:'fixture-secret-32-characters-long-only'},
      // This is a local service boundary, never a Node fetch replacement.
      // Every outbound request is intercepted; no external socket is opened.
      outboundService:request=>{
        outbound.push(request.url);
        if(request.url!==SUMMARY)return new Response('Unexpected outbound URL',{status:599});
        return mode==='redirect'?new Response(null,{status:302,headers:{Location:REDIRECT}}):Response.json({queue_count:0});
      },
    }));
    const db=await mf.getD1Database('DB');let pending=[];
    for(const line of schema.split('\n')){
      if(!line.trim())continue;pending.push(line);
      if(line.trim().endsWith(';')){await db.prepare(pending.join('\n')).run();pending=[];}
    }
    assert.equal(pending.length,0);
    await db.exec('CREATE TABLE mock_calls(id INTEGER PRIMARY KEY,model TEXT NOT NULL,request_json TEXT NOT NULL)');
    await db.exec('CREATE TABLE mock_step_calls(id INTEGER PRIMARY KEY)');
    return {mf,db,outbound,setMode(value){mode=value;},async close(){await mf.dispose();await rm(tmp,{recursive:true,force:true});}};
  }catch(error){if(mf)await mf.dispose().catch(()=>{});await rm(tmp,{recursive:true,force:true});throw error;}
}
async function completeEight(a){
  for(const role of ROLES){const response=await a.mf.dispatchFetch('http://local/test/step');const data=await response.json();assert.equal(response.status,200);assert.equal(data.role,role);assert.equal(data.state,'valid_draft');}
  assert.equal((await a.db.prepare('SELECT COUNT(*) AS n FROM mock_calls').first()).n,8);
  return (await a.db.prepare('SELECT * FROM outcomes ORDER BY reservation_id').all()).results;
}
async function unchanged(a,original){
  assert.equal((await a.db.prepare('SELECT COUNT(*) AS n FROM mock_calls').first()).n,8);
  assert.equal((await a.db.prepare('SELECT COUNT(*) AS n FROM jobs').first()).n,8);
  assert.deepEqual((await a.db.prepare('SELECT * FROM outcomes ORDER BY reservation_id').all()).results,original);
}
function errorDetails(error){const parts=[];for(let e=error;e&&parts.length<5;e=e.cause)parts.push(String(e));return parts.join('\n');}

test('deployed configuration explicitly enables native redirect:error before its default date',async()=>{
  assert.ok(config.compatibility_flags.includes('fetch_redirect_error'));
  const source=await readFile(path.join(root,'src/metadata_ingest.js'),'utf8');
  assert.match(source,/redirect:\s*['"]error['"]/);
});

test('native default metadataLoader reproduces the pre-outbound failure without its required flag',async()=>{
  const a=await nativeApp(config.compatibility_flags.filter(flag=>flag!=='fetch_redirect_error'));
  try{
    const original=await completeEight(a);
    const response=await a.mf.dispatchFetch('http://local/native/default-step');const data=await response.json();
    // The open engine's legacy message differs from the deployed runtime and
    // the public endpoint truncates it. The failure class and zero outbound
    // requests establish the native pre-network regression without inventing
    // a claim that this old engine knows the new compatibility flag.
    assert.equal(response.status,503);assert.equal(data.error,'OperationalError');assert.match(data.error_kind,/Invalid_redirect_value/);
    assert.deepEqual(a.outbound,[]);await unchanged(a,original);
  }finally{await a.close();}
});

test('native configured default metadataLoader accepts empty JSON and refuses redirects without following',async t=>{
  let a;
  try{a=await nativeApp(config.compatibility_flags);}
  catch(error){
    const detail=errorDetails(error);
    if(/No such compatibility flag:\s*fetch_redirect_error/.test(detail)){
      t.diagnostic('Native Workerd rejected the real configuration before worker startup. Production smoke is separate evidence; local positive fetch/redirect checks were NOT executed.');
      t.skip('Local Workerd does not implement fetch_redirect_error; do not substitute Node fetch or weaken redirect:error.');return;
    }
    throw error;
  }
  try{
    const original=await completeEight(a);
    const empty=await a.mf.dispatchFetch('http://local/native/default-step');const value=await empty.json();
    assert.equal(empty.status,200);assert.equal(value.state,'no_new_task');assert.equal(value.ai_called,false);assert.deepEqual(a.outbound,[SUMMARY]);
    a.setMode('redirect');const redirected=await a.mf.dispatchFetch('http://local/native/default-step');
    assert.equal(redirected.status,503);assert.equal((await redirected.json()).error,'OperationalError');
    assert.deepEqual(a.outbound,[SUMMARY,SUMMARY]);assert.ok(!a.outbound.includes(REDIRECT));await unchanged(a,original);
  }finally{await a.close();}
});
