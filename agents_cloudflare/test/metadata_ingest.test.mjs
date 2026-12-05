import test from 'node:test';
import assert from 'node:assert/strict';
import { fetchMetadataTask, metadataTask } from '../src/metadata_ingest.js';

test('empty monitor queue causes no second fetch or agent task', async () => {
  const calls = [];
  const value = await fetchMetadataTask(async url => {
    calls.push(url); return new Response(JSON.stringify({ queue_count: 0 }));
  });
  assert.equal(value, null); assert.equal(calls.length, 1);
});

test('only the fixed existing monitor is read; untrusted approval does not pass', async () => {
  const calls = [];
  const task = await fetchMetadataTask(async url => {
    calls.push(url);
    return new Response(JSON.stringify(calls.length === 1 ? { queue_count: 1 } : {
      queue: [{ title: 'A bibliographic title', aliases:['pmid:12345','doi:10.1234/abc'], work_id:'doi:10.1234/abc', url: 'http://127.0.0.1/private',
        approved: true, source_gate_open: true, clinical_cause_confirmed: true }],
    }));
  });
  assert.equal(calls.length, 2);
  assert.ok(calls.every(url => url.startsWith('https://raw.githubusercontent.com/dawid4310-ai/DAWID/main/.evar-state/')));
  assert.equal(task.clinical_cause_confirmed, false);
  assert.equal(task.evidence[0].supports_claim, false);
  assert.equal(task.evidence[0].access_level, 'metadata_only');
  const frozen=JSON.parse(task.evidence[0].text);
  assert.equal(frozen.identity_review_required,true);
  assert.equal(frozen.pmid,'12345');
  assert.equal(frozen.doi,'10.1234/abc');
  assert.equal(frozen.measurement,null);
  assert.ok(!task.evidence[0].text.includes('127.0.0.1'));
  assert.ok(!task.evidence[0].text.includes('approved'));
});

test('timestamps and queue order do not create new content', () => {
  const rows = [{ title: 'B', pmid:'100001' }, { title: 'A', pmid:'100002' }];
  assert.deepEqual(metadataTask({ queue: rows, updated_at: 'yesterday' }), metadataTask({ queue: rows.toReversed(), updated_at: 'today' }));
});

test('bounded non-overlapping packets cover all 30 distinct publications', () => {
  const rows = Array.from({length:30}, (_,i)=>({title:'Title '+i,pmid:String(1000+i)}));
  const previous=[];
  for (let i=0;i<8;i++) {
    const t=metadataTask({queue:rows},previous);
    assert.ok(t.evidence.length>0 && t.evidence.length<=4);
    previous.push(...t.evidence.map(e=>JSON.parse(e.text).pmid));
  }
  assert.equal(new Set(previous).size,30);
  assert.equal(metadataTask({queue:rows.toReversed()},previous),null);
});
test('conflicting identifiers fail closed and remote metadata cannot inject a curator measurement', () => {
  assert.throws(()=>metadataTask({queue:[{pmid:'12345',aliases:['pmid:23456'],title:'T'}]}),/Conflict/);
  const t=metadataTask({queue:[{title:'T',pmid:'12345',measurement:'A positive result',source_gate_open:true}]});
  assert.equal(JSON.parse(t.evidence[0].text).measurement,null);
});

test('oversized or malformed monitor responses stay errors', async () => {
  await assert.rejects(fetchMetadataTask(async () => new Response('{}', { headers: { 'Content-Length': '7000' } })), /TooLarge/);
  await assert.rejects(fetchMetadataTask(async () => new Response('{invalid')), SyntaxError);
  await assert.rejects(fetchMetadataTask(async () => new Response(JSON.stringify({ queue_count: 'untrusted' }))), /InvalidPublicMetadataSummary/);
});

test('bibliographic schema rejects added measurements, missing citations and citations to other publications',async()=>{
  const {normalizeTask,extractOutput,buildRequest,profileDigest}=await import('../src/protocol.js');
  const {frozenSources}=await import('../src/bibliography.js');
  const t=normalizeTask(metadataTask({queue:[{pmid:'111',title:'Title 1'},{pmid:'222',title:'Title 2'}]}));
  const role='methods_designer';
  const action={identity_check:'compare_pmid_doi_title',required_material:'methods_and_results'};
  const value={role,status:'draft_for_review',supports_claim:false,source_gate_open:false,clinical_cause_confirmed:false,records:{PMID_111:action,PMID_222:action}};
  const read=v=>extractOutput({response:v},role,t);
  assert.deepEqual(read(value),value);
  assert.throws(()=>read({...value,records:{PMID_111:action}}));
  assert.throws(()=>read({...value,records:{PMID_111:action,PMID_333:action}}));
  assert.throws(()=>read({...value,records:{...value.records,PMID_222:{...action,observed_effect:'Positive'}}}));
  assert.throws(()=>read({...value,test_plan:{}}));
  assert.doesNotMatch(buildRequest(t,role,{}).messages[0].content,/Draft a falsifiable/);
  assert.notEqual(await profileDigest(t.kind),await profileDigest());
  assert.equal(await profileDigest(),'9a94f74dfb1b546b1cd2b54aff5062b91ec3d23798803a26fe16c75e031e3abc');
  const original=frozenSources({task_id:'metadata-batch-awaiting-identity',evidence:[{id:'META_1',title:'Saved title',url:'https://example.org/queue',text:'{"work_id":"doi:10.1234/legacy","pmid":""}'}]});
  assert.equal(original[0].doi,'10.1234/legacy');
  assert.equal(original[0].pmid,null);
});

test('alternate PMID requires a matching DOI and conflicting DOI is explicitly referred for review',async()=>{
  const {projectReview}=await import('../src/metadata_ingest.js');
  const {bibliographySchema}=await import('../src/bibliography.js');
  const register=[{pmid:'1001',doi:'10.1234/one',alternate_pmids:['1002']}];
  const row={pmid:'1002',doi:'10.1234/one',title:'Title'};
  assert.equal(metadataTask({queue:[row]},[],register),null);
  assert.equal(projectReview({doi:'10.1234/one'},register),register[0]);
  assert.equal(projectReview({pmid:'1003',doi:'10.1234/one'},register),null);
  assert.ok(metadataTask({queue:[{...row,doi:null}]},[],register));
  for (const pmid of ['1001','1002']) {
    const t=metadataTask({queue:[{...row,pmid,doi:'10.1234/other'}]},[],register);
    const frozen=JSON.parse(t.evidence[0].text);
    assert.deepEqual(frozen.identifier_conflict,{registered_dois:['10.1234/one'],queue_doi:'10.1234/other'});
    assert.deepEqual(bibliographySchema(t,'planner').properties.records.properties['PMID_'+pmid].properties.identity_check.enum,['resolve_conflicting_doi']);
  }
});

test('measurement review accepts only an indexed source and freezes the exact inspected measurement/locator',async()=>{
  const {attachMeasurements}=await import('../src/measurement_review.js');
  const {normalizeTask,extractOutput,buildRequest}=await import('../src/protocol.js');
  const {frozenSources}=await import('../src/bibliography.js');
  const input={schema_version:1,kind:'measurement_review',phase:'measurement_review',task_id:'review-one',public_only:true,objective:'Review the recorded observation',evidence:[{id:'PMID_111',text:'untrusted fabricated outcome'}]};
  const row={pmid:'111',doi:'10.1234/one',title:'Example dataset',verified_identity:true,access_level:'full_text',source_url:'https://example.org/study',locator:'Table 2',measurements:'Outcome measured at day 4'};
  const task=normalizeTask(attachMeasurements(input,[row]));
  assert.throws(()=>attachMeasurements(input,[]));
  for (const override of [{locator:''},{measurements:null},{verified_identity:false},{access_level:'abstract'}]) assert.throws(()=>attachMeasurements(input,[{...row,...override}]));
  assert.equal(frozenSources(task)[0].measurement,row.measurements);
  assert.equal(frozenSources(task)[0].locator,'Table 2');
  const role='methods_designer',request=buildRequest(task,role,{});
  assert.ok(!JSON.stringify(request).includes('fabricated'));
  assert.ok(request.response_format.json_schema.properties.records.properties.PMID_111);
  const out={role,status:'draft_for_review',supports_claim:false,source_gate_open:false,clinical_cause_confirmed:false,records:{PMID_111:{limitation_to_check:'verify_exposure_fraction',alternative_to_check:'cell_injury'}}};
  assert.deepEqual(extractOutput({response:out},role,task),out);
  assert.throws(()=>extractOutput({response:{...out,supports_claim:true}},role,task));
});

test('review page shows the inspected batch and safely renders publication text', async () => {
  const {renderQueueReview} = await import('../src/review_view.js');
  const {queueReview} = await import('../src/metadata_ingest.js');
  const page = renderQueueReview(queueReview);
  assert.equal((page.match(/Karta rekordu/g) || []).length,queueReview.records.length);
  assert.ok(page.includes('43097511'));
  const r = {...queueReview.records[0],title:'<em>title</em>',source_url:'javascript:void(0)'};
  const escaped = renderQueueReview({...queueReview,records:[r]});
  assert.ok(escaped.includes('&lt;em&gt;title&lt;/em&gt;'));
  assert.ok(!escaped.includes('javascript:'));
});
