export const INSERT_BUDGET_SQL = `INSERT OR IGNORE INTO budget_days(day_utc,task_digest,reserved_count) VALUES(?,?,0)`;
export const INSERT_JOB_SQL = `INSERT OR IGNORE INTO jobs(task_digest,role,ordinal,reservation_id,day_utc,reserved_at,model_id,protocol_digest,prompt_json,request_json)
 SELECT ?,?,?,?,?,?,?,?,?,? FROM budget_days
 WHERE day_utc=? AND task_digest=? AND reserved_count<8
 AND NOT EXISTS(SELECT 1 FROM jobs WHERE task_digest=? AND role=?)`;
export const INCREMENT_BUDGET_SQL = `UPDATE budget_days SET reserved_count=reserved_count+1
 WHERE day_utc=? AND task_digest=? AND EXISTS(SELECT 1 FROM jobs WHERE reservation_id=?)`;

export function claimStatements(j) {
  return [
    {sql:INSERT_BUDGET_SQL,params:[j.day,j.digest]},
    {sql:INSERT_JOB_SQL,params:[j.digest,j.role,j.ordinal,j.nonce,j.day,j.at,j.model,j.protocol,j.prompt,j.request,j.day,j.digest,j.digest,j.role]},
    {sql:INCREMENT_BUDGET_SQL,params:[j.day,j.digest,j.nonce]}
  ];
}
