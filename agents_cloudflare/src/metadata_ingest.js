// Bibliographic input from the one existing monitor, never a second search.
const BASE = 'https://raw.githubusercontent.com/dawid4310-ai/DAWID/main/.evar-state/';
const SOURCE = 'https://github.com/dawid4310-ai/DAWID/blob/main/.evar-state/state/latest.json';

async function boundedJSON(url, maximum, fetcher) {
  const response = await fetcher(url, {
    headers: { Accept: 'application/json' }, redirect: 'error',
    signal: AbortSignal.timeout(10000),
  });
  if (!response.ok) throw new Error('PublicMetadataUnavailable');
  const declared = Number(response.headers.get('Content-Length'));
  if (Number.isFinite(declared) && declared > maximum) throw new Error('PublicMetadataTooLarge');
  const reader = response.body?.getReader();
  if (!reader) throw new Error('PublicMetadataMissingBody');
  const chunks = []; let length = 0;
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      length += value.byteLength;
      if (length > maximum) throw new Error('PublicMetadataTooLarge');
      chunks.push(value);
    }
  } finally { await reader.cancel(); }
  const data = new Uint8Array(length); let offset = 0;
  for (const chunk of chunks) { data.set(chunk, offset); offset += chunk.byteLength; }
  return JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(data));
}

function text(value, maximum) {
  return typeof value === 'string' ? value.replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g, '').trim().slice(0, maximum) : '';
}

export function metadataTask(latest) {
  if (!Array.isArray(latest?.queue)) throw new Error('InvalidPublicMetadataQueue');
  const records = latest.queue.slice(0, 30).map(row => ({
    work_id: text(row?.work_id, 120), title: text(row?.title, 400),
    doi: text(row?.doi, 180), pmid: text(row?.pmid, 30),
    status: text(row?.status, 100), identity_review_required: true,
  })).filter(row => row.title);
  records.sort((a, b) => JSON.stringify(a).localeCompare(JSON.stringify(b), 'en'));
  if (!records.length) return null;
  const chosen = records.slice(0, 10);
  return {
    schema_version: 1, task_id: 'metadata-batch-awaiting-identity',
    title: 'Nowe metadane do oceny tożsamości i brakujących materiałów',
    kind: 'evidence_review', phase: 'evidence_review', priority: 0,
    public_only: true, clinical_cause_confirmed: false,
    objective: 'Review bibliographic metadata supplied by the single existing PubMed monitor. Propose identity checks and the exact public measurement or supplement needed next. Do not infer a result, novelty, primary-source access or a causal mechanism from a title. Preserve unresolved identity. No new searches or article downloads.',
    context: 'Metadata only; original queue may contain duplicates and unresolved identities. This packet contains at most ten candidates from the first thirty queue entries. All remaining entries stay unreviewed: an explicit coverage gap, not absence of evidence. No automatic backfill, experiments, raw reanalysis or new publications read in this task.',
    evidence: chosen.map((row, index) => ({
      id: `META_${index + 1}`, title: row.title, url: SOURCE,
      access_level: 'metadata_only', supports_claim: false,
      scope: 'Existing public monitor metadata; no article, abstract, figure or raw data accessed. Identity remains unverified.',
      text: JSON.stringify(row),
    })),
    requirements: [
      'Keep metadata-only access and unresolved identity explicit.',
      'Do not reopen v41-v49 or create a second PubMed query owner.',
      'A proposed future test requires factor, mediator, phase, endpoint, rival, contrast, independent unit, measurements, falsifier and inconclusive result.',
      'Every output is a draft; scientific gates and clinical-cause confirmation remain false.',
    ],
  };
}

export async function fetchMetadataTask(fetcher = fetch) {
  const summary = await boundedJSON(BASE + 'public_summary.json', 6000, fetcher);
  if (!Number.isSafeInteger(summary?.queue_count) || summary.queue_count < 0) throw new Error('InvalidPublicMetadataSummary');
  if (summary.queue_count === 0) return null;
  const latest = await boundedJSON(BASE + 'state/latest.json', 180000, fetcher);
  return metadataTask(latest);
}
