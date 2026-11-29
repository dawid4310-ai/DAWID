#!/usr/bin/env python3
"""Child process for one cycle with a durable checkpoint before each HTTP call."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from virtual_lab.continuous_evidence import cloud_worker as worker, runtime, monitor
from run_cycle import persist_state, write_json, now
from state_git import persist


def checkpointed_fetch(payload,checkpoint,fetch):
    """No fetch if durable state cannot first be confirmed on main."""
    if not isinstance(payload,dict) or payload.get('endpoint') not in ('esearch','esummary'):
        raise ValueError('Only the planned bibliographic endpoints are allowed')
    checkpoint(payload['endpoint'])
    return fetch(payload)


def execute(repo,data_dir,context=None,*,no_network=False):
    lab=repo/'virtual_lab';persisted=repo/'.evar-state'
    with worker.service_lock(data_dir):
        worker.prepare_layout(lab,data_dir)
        failure=None;tick_succeeded=False
        try:
            result=runtime.tick(lab)
            tick_succeeded=result.get('status') in ('updated','unchanged')
            if not no_network:
                if context is None or not context.is_file():raise ValueError('Checkpoint context is required')
                def checkpoint(endpoint):
                    # poll_if_due has already written attempt_reserved, the next
                    # eligible date, PLAN, and (for esummary) its request.
                    persist_state(data_dir,persisted)
                    write_json(persisted/'checkpoint_receipt.json',{'schema_version':1,
                        'at_utc':now(),'endpoint':endpoint,'phase':'before_http_request',
                        'clinical_cause_confirmed':False,'automatic_training':False})
                    persist(repo,context)  # Must return after confirmed push.
                monitor.poll_if_due(lab,duplicate=worker.exported_identity_check,
                    fetch=lambda payload:checkpointed_fetch(payload,checkpoint,monitor.request))
        except Exception as error:
            failure=error
        worker.write_deployment_state(lab,no_network=no_network,error_kind=type(failure).__name__ if failure else None)
        worker.emit_changes(lab,data_dir,failure,tick_succeeded=tick_succeeded,no_network=no_network)
        return 1 if failure else 0


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--repo',type=Path,required=True)
    p.add_argument('--data-dir',type=Path,required=True)
    p.add_argument('--context',type=Path)
    p.add_argument('--no-network',action='store_true')
    a=p.parse_args()
    try:return execute(a.repo.resolve(),a.data_dir.resolve(),a.context.resolve() if a.context else None,no_network=a.no_network)
    except Exception as error:
        print(json.dumps({'event':'cycle_setup_error','error_kind':type(error).__name__,'clinical_cause_confirmed':False}),flush=True)
        return 1


if __name__=='__main__':raise SystemExit(main())
