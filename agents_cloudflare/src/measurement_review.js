// Reviewed observations enter a separately authored task via the trusted bundle.
// The cron queue contains only bibliographic metadata and cannot call this path.
export const measurementPolicy = {
  instruction: 'Review the explicitly supplied observations for each publication. For each frozen key, select the methodological limitation to check and a competing explanation. Retain the supplied measurement, access level and locator. Each choice is a question for verification. A causal conclusion requires further evidence.',
  limitations: ['verify_exposure_fraction','verify_barrier_baseline_and_repair','verify_ahr_loss_and_rescue','verify_exposure_precedes_endoleak','verify_imaging_and_leak_type','verify_independent_units','requires_expert_review'],
  alternatives: ['renal_clearance','differential_imaging','cell_injury','other_ligand_or_component','another_flow_path','insufficient_information'],
};

export function attachMeasurements(input, register) {
  if (input.kind !== 'measurement_review') return input;
  if (!Array.isArray(input.evidence) || !input.evidence.length || input.evidence.length > 4) throw new Error('InvalidMeasurementSources');
  const evidence = input.evidence.map(reference => {
    const row = register.find(r => reference.id === 'PMID_' + r.pmid);
    if (!row || row.verified_identity !== true || !['full_text','supplement','public_data'].includes(row.access_level) ||
        !row.title || !row.source_url || !row.locator?.trim() || !row.measurements?.trim())
      throw new Error('MissingReviewedMeasurement');
    const data = {pmid:String(row.pmid),doi:row.doi || null,title:row.title,
      source_file:row.source_url,locator:row.locator,measurement:row.measurements,access_level:row.access_level};
    return {id:reference.id,title:row.title,url:row.source_url,text:JSON.stringify(data),
      access_level:row.access_level === 'public_data' ? 'public_data' : 'public_text',
      scope:'Previously inspected material at the frozen locator. Direct relevance and causal interpretation require review.',supports_claim:false};
  });
  return {...input,evidence};
}

export function measurementSchema(task,role) {
  const properties=Object.fromEntries(task.evidence.map(e=>[e.id,{
    type:'object',additionalProperties:false,required:['limitation_to_check','alternative_to_check'],
    properties:{
      limitation_to_check:{type:'string',enum:measurementPolicy.limitations},
      alternative_to_check:{type:'string',enum:measurementPolicy.alternatives},
    },
  }]));
  const fields={
    role:{type:'string',const:role},status:{type:'string',const:'draft_for_review'},
    records:{type:'object',additionalProperties:false,properties,required:Object.keys(properties)},
    supports_claim:{type:'boolean',const:false},source_gate_open:{type:'boolean',const:false},clinical_cause_confirmed:{type:'boolean',const:false},
  };
  return {type:'object',properties:fields,required:Object.keys(fields),additionalProperties:false};
}
