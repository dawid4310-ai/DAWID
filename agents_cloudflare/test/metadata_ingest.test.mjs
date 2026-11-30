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
      queue: [{ title: 'A bibliographic title', doi: '10.x/abc', url: 'http://127.0.0.1/private',
        approved: true, source_gate_open: true, clinical_cause_confirmed: true }],
    }));
  });
  assert.equal(calls.length, 2);
  assert.ok(calls.every(url => url.startsWith('https://raw.githubusercontent.com/dawid4310-ai/DAWID/main/.evar-state/')));
  assert.equal(task.clinical_cause_confirmed, false);
  assert.equal(task.evidence[0].supports_claim, false);
  assert.equal(task.evidence[0].access_level, 'metadata_only');
  assert.equal(JSON.parse(task.evidence[0].text).identity_review_required, true);
  assert.ok(!task.evidence[0].text.includes('127.0.0.1'));
  assert.ok(!task.evidence[0].text.includes('approved'));
});

test('timestamps and queue order do not create new content', () => {
  const rows = [{ title: 'B', work_id: 'b' }, { title: 'A', work_id: 'a' }];
  assert.deepEqual(metadataTask({ queue: rows, updated_at: 'yesterday' }), metadataTask({ queue: rows.toReversed(), updated_at: 'today' }));
});

test('coverage is bounded and changes outside the chosen packet do not repeat it', () => {
  const rows = Array.from({ length: 15 }, (_, i) => ({ title: 'Title ' + String(i).padStart(2, '0'), work_id: String(i).padStart(2, '0') }));
  const first = metadataTask({ queue: rows });
  const next = metadataTask({ queue: [...rows, { title: 'Z', work_id: 'zz' }] });
  assert.equal(first.evidence.length, 10);
  assert.deepEqual(first, next);
  assert.match(first.context, /coverage gap/);
});

test('oversized or malformed monitor responses stay errors', async () => {
  await assert.rejects(fetchMetadataTask(async () => new Response('{}', { headers: { 'Content-Length': '7000' } })), /TooLarge/);
  await assert.rejects(fetchMetadataTask(async () => new Response('{invalid')), SyntaxError);
  await assert.rejects(fetchMetadataTask(async () => new Response(JSON.stringify({ queue_count: 'untrusted' }))), /InvalidPublicMetadataSummary/);
});
