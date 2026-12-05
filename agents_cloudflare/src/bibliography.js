// Bibliographic outputs select a next check for each frozen record. The source,
// identifiers, access and presence of measurements come exclusively from the input.
export const bibliographyPolicy = {
  instruction: 'Use each key in the supplied bibliographic register exactly once. Choose only a next identity check and a material to inspect. Access remains metadata_only. No test_plan or observed measurements are requested.',
  identity_checks: ['compare_pmid_doi_title', 'verify_missing_doi', 'compare_archive_aliases'],
  material_checks: ['methods_and_results', 'supplementary_table', 'raw_dataset', 'full_publication'],
  focuses: {
    planner: 'Prioritize the next identity check.',
    evidence_curator: 'Specify the material needed for each identifier.',
    methods_designer: 'Check the bibliographic linkage and the required material.',
    reviewer_causal: 'Check if an identity or access claim overstates the source.',
    reviewer_exposure: 'Select the material needed to verify exposure.',
    reviewer_translation: 'Select the material needed to verify population and outcome.',
    developer: 'Check which identifier and source link need verification.',
    coordinator: 'Reconcile the proposed next checks by publication.',
  },
};

function object(properties) {
  return {type: 'object', properties, required: Object.keys(properties), additionalProperties: false};
}

export function bibliographySchema(task, role) {
  const properties = {};
  for (const evidence of task.evidence) {
    const frozen = JSON.parse(evidence.text);
    properties[evidence.id] = object({
      identity_check: {type: 'string', enum: frozen.identifier_conflict ? ['resolve_conflicting_doi'] : bibliographyPolicy.identity_checks.filter(s => s !== 'verify_missing_doi' || !frozen.doi)},
      required_material: {type: 'string', enum: bibliographyPolicy.material_checks},
    });
  }
  return object({
    role: {type:'string',const:role}, status: {type:'string',const:'draft_for_review'},
    records: object(properties),
    supports_claim:{type:'boolean',const:false}, source_gate_open:{type:'boolean',const:false},
    clinical_cause_confirmed:{type:'boolean',const:false},
  });
}

export function frozenSources(task) {
  return task.evidence.map(e => {
    const base = {id:e.id,title:e.title,url:e.url,access_level:e.access_level,scope:e.scope};
    if (task.kind === 'bibliographic_review' || task.kind === 'measurement_review') return {...base,...JSON.parse(e.text)};
    if (task.task_id === 'metadata-batch-awaiting-identity') {
      // Read only the original stored packet. Earlier rows can lack PMID/DOI.
      const legacy = JSON.parse(e.text);
      return {...base, pmid:legacy.pmid || null,
        doi:legacy.doi || (legacy.work_id?.startsWith('doi:') ? legacy.work_id.slice(4) : null),
        source_file:e.url, locator:e.id, measurement:null};
    }
    return base;
  });
}
