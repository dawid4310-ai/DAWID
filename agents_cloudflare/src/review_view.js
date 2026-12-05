function html(value) {
  const entities = {'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'};
  return String(value).replace(/[&<>"']/g, c => entities[c]);
}

export function renderQueueReview(register) {
  const rows = register.records;
  const full = rows.filter(r => r.access_level === 'full_text').length;
  const abstracts = rows.filter(r => r.access_level === 'abstract').length;
  const metadata = rows.filter(r => r.access_level === 'metadata_only').length;
  const barrier = rows.filter(r => r.barrier_pair_verified).length;
  const clinical = rows.filter(r => r.clinical_pair_verified).length;
  const entries = rows.map(r => {
    const url = new URL(r.source_url);
    const link = url.protocol === 'https:' ? `<a href="${html(url.href)}">Odczytane źródło</a>` : '';
    return `<details><summary>${html(r.position)}. ${html(r.title)}</summary><div class="draft">
      <p>PMID ${html(r.pmid)} · DOI ${html(r.doi)}</p><p>${html(r.access)}. ${html(r.locator)}</p>
      <p>${html(r.measurements)}</p><p>${html(r.barrier)}</p><p>${html(r.evar)}</p>
      <p>${html(r.limitations)}</p>${link} · <a href="/queue-review?pmid=${encodeURIComponent(r.pmid)}">Karta rekordu</a></div></details>`;
  });
  return `<p>Ocena z ${html(register.screened_on)} objęła ${rows.length} rekordów. Pełne teksty: ${full}. Wyłącznie abstrakty: ${abstracts}. Wyłącznie metadane: ${metadata}.</p>
    <p>Rekordy z potwierdzonymi pomiarami IS, AHR i naprawy bariery: ${barrier}. Rekordy z oznaczeniem IS poprzedzającym przeciek po EVAR u tej samej osoby: ${clinical}.</p>
    <details><summary>Sprawdź publikacje i zakres odczytu</summary>${entries.join('')}</details>`;
}
