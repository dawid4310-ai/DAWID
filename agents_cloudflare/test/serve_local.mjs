// Read-only UI preview of the actual bundled production Worker. No AI binding,
// no secrets and all outbound Worker fetches are denied. Tasks are pending.
import {createRequire} from 'node:module';
import {readFile,mkdtemp,rm} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
import path from 'node:path';
import os from 'node:os';
import net from 'node:net';
import {normalizeTask,canonical,sha256} from '../src/protocol.js';
const require=createRequire(import.meta.url);
const {Miniflare,convertV4MiniflareOptions}=require('miniflare');
const esbuild=require('esbuild');
const root=path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const index=process.argv.indexOf('--port');const port=index>=0?Number(process.argv[index+1]):8767;
if(!Number.isInteger(port)||port<1024||port>65535)throw new Error('Invalid preview port');
await new Promise((resolve,reject)=>{const probe=net.createServer();probe.once('error',reject);probe.listen(port,'127.0.0.1',()=>probe.close(resolve));});
const tmp=await mkdtemp(path.join(os.tmpdir(),'evar-cf-preview-'));
const out=path.join(tmp,'worker.mjs');
await esbuild.build({entryPoints:[path.join(root,'src/worker.js')],outfile:out,bundle:true,format:'esm',platform:'browser',external:['node:crypto'],loader:{'.html':'text'},logLevel:'silent'});
const mf=new Miniflare(convertV4MiniflareOptions({modules:true,script:await readFile(out,'utf8'),compatibilityDate:'2026-11-30',compatibilityFlags:['nodejs_compat'],host:'127.0.0.1',port,d1Databases:{DB:'evar-preview-local-only'},bindings:{FREE_PLAN_VERIFIED:'false',BUDGET_MODE:'free-only',LOCAL_PREVIEW:'true'},cf:false,outboundService:()=>new Response('External network disabled in local preview',{status:503})}));
try {
  const db=await mf.getD1Database('DB');const schema=await readFile(path.join(root,'schema.sql'),'utf8');let pending=[];
  for(const line of schema.split('\n')){if(!line.trim())continue;pending.push(line);if(line.trim().endsWith(';')){await db.prepare(pending.join('\n')).run();pending=[];}}
  const bundle=JSON.parse(await readFile(path.join(root,'src/trusted_tasks.json'),'utf8'));
  for(const input of bundle.tasks){const t=normalizeTask(input);const text=canonical(t);await db.prepare('INSERT OR IGNORE INTO tasks(digest,task_id,task_json,origin,created_at) VALUES(?,?,?,?,?)').bind(await sha256(text),t.task_id,text,'trusted_bundle',new Date().toISOString()).run();}
  console.log(JSON.stringify({url:String(await mf.ready),scope:'LOCAL_PREVIEW_NOT_DEPLOYED',ai_binding:false,actual_ai_calls:0}));
  await new Promise(resolve=>{process.once('SIGINT',resolve);process.once('SIGTERM',resolve);});
} finally {await mf.dispose().catch(()=>{});await rm(tmp,{recursive:true,force:true});}
