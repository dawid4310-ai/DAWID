import production, {step,runScheduled} from '../src/worker.js';
import {metadataTask} from '../src/metadata_ingest.js';

function fixture(schema) {
  if(Object.hasOwn(schema,'const'))return schema.const;
  if(schema.enum)return schema.enum[0];
  if(schema.type==='object')return Object.fromEntries(Object.entries(schema.properties).map(([k,v])=>[k,fixture(v)]));
  if(schema.type==='array')return [fixture(schema.items)];
  if(schema.type==='boolean')return false;
  return 'Krótki roboczy zapis testowy wymagający pomiaru.';
}
export default {
  async fetch(request,env,ctx) {
    const u=new URL(request.url);
    env.AI={async run(model,input){
      await env.DB.prepare('INSERT INTO mock_calls(model,request_json) VALUES(?,?)').bind(model,JSON.stringify(input)).run();
      if(u.searchParams.get('mode')==='provider_error')throw new Error('FixtureProviderError');
      const output=fixture(input.response_format.json_schema);
      if(u.searchParams.get('mode')==='unknown_id')output.evidence_ids=['NOT_IN_PACKET'];
      if(u.searchParams.get('mode')==='claim')output.supports_claim=true;
      return {response:output,usage:{completion_tokens:u.searchParams.get('mode')==='truncated'?1024:100}};
    }};
    if(u.pathname==='/test/scheduled') {
      const mode=u.searchParams.get('mode');
      if(mode==='outcome_persistence_error') {
        env.DB=new Proxy(env.DB,{get(target,key){if(key==='prepare')return sql=>sql.startsWith('INSERT OR IGNORE INTO outcomes')?{bind(){return {async run(){throw new Error('OutcomeNotConfirmedPersisted');}};}}:target.prepare(sql);const value=target[key];return typeof value==='function'?value.bind(target):value;}});
      }
      const times=['2026-11-30T12:00:01.000Z','2026-11-30T12:00:02.000Z'];
      const executeStep=async observedEnv=>{
        await env.DB.prepare('INSERT INTO mock_step_calls DEFAULT VALUES').run();
        if(mode==='handler_error')throw new Error('Bearer fixture-private-value must never enter a public receipt');
        return step(observedEnv,{now:new Date('2026-11-30T12:00:01Z'),metadataLoader:async()=>null});
      };
      try {return Response.json(await runScheduled({scheduledTime:Date.parse('2026-11-30T12:00:00Z')},env,{executeStep,clock:()=>new Date(times.shift())}));}
      catch{return Response.json({test_error:'ScheduledStepFailed'},{status:500});}
    }
    if(u.pathname==='/test/step') {
      if(u.searchParams.get('mode')==='reservation_error') {
        env.DB=new Proxy(env.DB,{get(target,key){if(key==='batch')return async()=>{throw new Error('FixtureD1ReservationFailure');};const value=target[key];return typeof value==='function'?value.bind(target):value;}});
      }
      const metadataLoader=async()=>u.searchParams.get('metadata')==='1'?metadataTask({queue:[{work_id:'FIXTURE',title:'Synthetic metadata fixture for integration tests',status:'pending'}]}):null;
      try {return Response.json(await step(env,{now:new Date(u.searchParams.get('now')||'2026-11-30T12:00:00Z'),metadataLoader}));}
      catch(error){return Response.json({test_error:error.message},{status:500});}
    }
    return production.fetch(request,env,ctx);
  }
};
