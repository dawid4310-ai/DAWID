// Bibliographic input from the one existing monitor, never a second search.
const BASE = 'https://raw.githubusercontent.com/dawid4310-ai/DAWID/main/.evar-state/';
import queueReview from './queue_review.json' with { type: 'json' };

export { queueReview };
const RECORDS_PER_DRAFT = 4;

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

function uniqueID(values, pattern) {
  const unique = [...new Set(values.filter(Boolean))];
  if (unique.length > 1 || unique.some(id => !pattern.test(id))) throw new Error('PublicIdentityConflict');
  return unique[0] || '';
}

// v50 usually exports aliases, a PubMed URL and work_id, without top-level pmid/doi.
function publication(row) {
  const aliases = [...(Array.isArray(row?.aliases) ? row.aliases : []), row?.work_id].filter(v => typeof v === 'string');
  const ids = prefix => aliases.filter(v => v.startsWith(prefix)).map(v => v.slice(prefix.length));
  const pmid = uniqueID([String(row?.pmid ?? ''), ...ids('pmid:'), /^https:\/\/pubmed\.ncbi\.nlm\.nih\.gov\/(\d+)\/?$/.exec(row?.url)?.[1]], /^\d{1,12}$/);
  if (!pmid) throw new Error('PublicMetadataMissingPMID');
  const doi = uniqueID([row?.doi, ...ids('doi:')].filter(Boolean).map(v => String(v).trim().toLowerCase()), /^10\.\d{4,9}\/\S{1,250}$/);
  const title = text(row?.title, 500);
  if (!title) throw new Error('PublicMetadataMissingTitle');
  return {pmid, doi: doi || null, title,
    title_truncated: Boolean(row.title_may_be_truncated_by_helper || row.title.trim().length > 500),
    source_file: '.evar-state/state/latest.json', locator: 'queue PMID ' + pmid,
    material: null, measurement: null, identity_review_required: true};
}

function matchesPMID(row, pmid) {
  return String(row.pmid) === pmid || (row.alternate_pmids ?? []).some(id => String(id) === pmid);
}

export function projectReview(source, register = queueReview.records) {
  const pmid = source.pmid || null;
  const doi = source.doi?.toLowerCase() || null;
  if (!pmid && !doi) return null;
  const matches = register.filter(row => {
    const knownDOI = row.doi?.toLowerCase() || null;
    if (doi && knownDOI && doi !== knownDOI) return false;
    if (pmid && !matchesPMID(row, pmid)) return false;
    // Without an exact primary PMID we require agreement on the DOI.
    return (!!pmid && String(row.pmid) === pmid) || (!!doi && knownDOI === doi);
  });
  return matches.length === 1 ? matches[0] : null;
}

function identifierConflict(item, register) {
  const related = register.filter(row => matchesPMID(row,item.pmid));
  const known = [...new Set(related.map(row=>row.doi?.toLowerCase()).filter(Boolean))];
  if (!item.doi || known.length === 0 || known.includes(item.doi)) return null;
  return {registered_dois:known, queue_doi:item.doi};
}

export function metadataTask(latest, previousIDs = [], register = queueReview.records) {
  if (!Array.isArray(latest?.queue)) throw new Error('InvalidPublicMetadataQueue');
  const unavailable = new Set(previousIDs);
  const unique = new Map();
  for (const row of latest.queue) {
    const item = publication(row);
    const previous = unique.get(item.pmid);
    if (previous && (item.doi !== previous.doi || item.title !== previous.title)) throw new Error('PublicIdentityConflict');
    unique.set(item.pmid, item);
  }
  const eligible = [];
  for (const item of unique.values()) {
    if (unavailable.has(item.pmid) || projectReview(item,register)) continue;
    item.identifier_conflict = identifierConflict(item,register);
    eligible.push(item);
  }
  const chosen = eligible.sort((a,b) => Number(a.pmid) - Number(b.pmid)).slice(0, RECORDS_PER_DRAFT);
  if (!chosen.length) return null;
  return {
    schema_version: 1, task_id: 'bibliography-' + chosen.map(item => item.pmid).join('-'),
    title: 'Weryfikacja bibliografii według PMID', kind: 'bibliographic_review', phase: 'bibliographic_review',
    public_only: true, clinical_cause_confirmed: false,
    objective: 'For each frozen PubMed record, select the identity check and the public material needed for further review.',
    context: 'Bibliographic queue from the existing monitor. Only the listed identifiers belong to this task. No publication or measurement has been examined by these roles.',
    evidence: chosen.map(item => ({
      id: 'PMID_' + item.pmid, title: item.title, url: 'https://pubmed.ncbi.nlm.nih.gov/' + item.pmid + '/',
      access_level: 'metadata_only', supports_claim: false, text: JSON.stringify(item),
      scope: 'Stored queue entry. The link identifies the publication. Primary measurements require a separately inspected source and locator.',
    })),
    requirements: ['Limit the assessment to identity and retrieval of source materials.'],
  };
}

export async function fetchMetadataTask(fetcher = fetch, previousIDs = []) {
  const summary = await boundedJSON(BASE + 'public_summary.json', 6000, fetcher);
  if (!Number.isSafeInteger(summary?.queue_count) || summary.queue_count < 0) throw new Error('InvalidPublicMetadataSummary');
  if (summary.queue_count === 0) return null;
  const latest = await boundedJSON(BASE + 'state/latest.json', 180000, fetcher);
  return metadataTask(latest, previousIDs);
}
