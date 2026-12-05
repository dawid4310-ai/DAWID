#!/usr/bin/env python3
"""One bounded inference/metadata cycle; durable JSON is saved even on failure.

No training or deployment. The child process confirms a Git checkpoint before
each HTTP request; the workflow also persists final state. --no-network skips
monitor invocation and its pre-request checkpoints.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

CORE_STATE = frozenset({'latest.json', 'health.json', 'worker.json', 'metadata_monitor.json', 'deployment.json'})
SAC_MONITOR_STATE = 'sac_growth_monitor.json'
RECEIPTS = frozenset({'PLAN.json', 'esearch_response.json', 'esummary_request.json', 'esummary_response.json',
                      'pmid_duplicate_check.json', 'duplicate_check.json', 'result.json', 'error.json'})
RUN_PATTERN = re.compile(r'[0-9]{8}T[0-9]{12}Z\Z')
MAX_FILE = 2_000_000
MAX_TOTAL = 24_000_000
TIMEOUT_SECONDS = 360


def now():
    return datetime.now(timezone.utc).isoformat()


def state_path_allowed(relative):
    p = Path(relative)
    if p.is_absolute() or '..' in p.parts:
        return False
    parts = p.parts
    if len(parts)==1:
        return parts[0] in ('cloud_event_state.json', 'public_summary.json', 'cycle_receipt.json', 'checkpoint_receipt.json', 'STATUS_PL.md', SAC_MONITOR_STATE)
    if len(parts)==2 and parts[0]=='state':
        return parts[1] in CORE_STATE
    if len(parts)==2 and parts[0]=='incoming':
        return bool(re.fullmatch(r'[A-Za-z0-9_.-]+\.json', parts[1]))
    return len(parts)==4 and parts[:2]==('state','metadata') and bool(RUN_PATTERN.fullmatch(parts[2])) and parts[3] in RECEIPTS


def json_bytes(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size>MAX_FILE:
        raise ValueError('Invalid or oversized public-state file')
    data=path.read_bytes()
    json.loads(data, parse_constant=lambda _: (_ for _ in ()).throw(ValueError('Nonfinite JSON')))
    return data


def state_bytes(path):
    if path.name=='STATUS_PL.md':
        if path.is_symlink() or not path.is_file() or path.stat().st_size>MAX_FILE:
            raise ValueError('Invalid public status file')
        data=path.read_bytes();data.decode('utf-8');return data
    return json_bytes(path)


def write_bytes(path, data):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix='.'+path.name)
    try:
        with os.fdopen(fd,'wb') as f:
            f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)


def write_json(path,data):
    write_bytes(path,(json.dumps(data,ensure_ascii=False,indent=2,sort_keys=True,allow_nan=False)+'\n').encode())


def load(path,default):
    return json.loads(json_bytes(path)) if path.exists() else default


def restore_state(persisted,data_dir):
    if not persisted.exists():return
    if persisted.is_symlink():raise ValueError('State root must not be a symbolic link')
    total=0
    for source in sorted(persisted.rglob('*')):
        if source.is_symlink():raise ValueError('State contains a symbolic link')
        if not source.is_file():continue
        relative=source.relative_to(persisted)
        if not state_path_allowed(relative):raise ValueError('Unexpected committed state path')
        contents=state_bytes(source);total+=len(contents)
        if total>MAX_TOTAL:raise ValueError('State exceeds the explicit size budget')
        # Operational summaries are not worker inputs.
        if relative.parts[0] in ('public_summary.json','cycle_receipt.json','checkpoint_receipt.json','STATUS_PL.md',SAC_MONITOR_STATE):continue
        destination=data_dir/relative
        if destination.is_symlink():raise ValueError('Runtime state must not be a symbolic link')
        if not destination.exists():write_bytes(destination,contents)


def persist_state(data_dir,persisted):
    """Only allowlisted JSON; locks and duplicate inference archives stay ephemeral."""
    total=0;copied=[]
    for source in sorted(data_dir.rglob('*')):
        if source.is_symlink():raise ValueError('Runtime state contains a symbolic link')
        if not source.is_file():continue
        relative=source.relative_to(data_dir)
        if relative.parts == (SAC_MONITOR_STATE,):continue
        if not state_path_allowed(relative):continue
        contents=json_bytes(source)
        # Operational errors may contain runner paths or helper stderr. Preserve
        # the failure flag/type, never publish the original diagnostic string.
        def public_errors(value):
            if isinstance(value,dict):
                clean={}
                for key,item in value.items():
                    if key in ('error','last_error','stderr','traceback') and item:
                        match=re.match(r'([A-Za-z][A-Za-z0-9_]{0,80}):',str(item))
                        clean[key]=(match.group(1) if match else 'OperationalError')+': diagnostic details omitted from public state'
                    else:clean[key]=public_errors(item)
                return clean
            if isinstance(value,list):return [public_errors(item) for item in value]
            return value
        contents=(json.dumps(public_errors(json.loads(contents)),ensure_ascii=False,indent=2,sort_keys=True,allow_nan=False)+'\n').encode()
        total+=len(contents)
        if total>MAX_TOTAL:raise ValueError('State exceeds the explicit size budget')
        target=persisted/relative
        if target.is_symlink():raise ValueError('Committed state contains a symbolic link')
        write_bytes(target,contents);copied.append(relative.as_posix())
    return copied


def clean_links(package,data_dir):
    for name in ('state','incoming'):
        link=package/name
        if link.is_symlink():
            if link.resolve()!=(data_dir/name).resolve():
                raise ValueError('Unexpected application state link; left untouched')
            link.unlink()
        elif link.exists():
            raise ValueError('Unexpected application state directory; left untouched')


def summary_state(repo,persisted,exit_code,no_network):
    latest=load(persisted/'state/latest.json',{})
    health=load(persisted/'state/health.json',{'status':'not_started'})
    monitor=load(persisted/'state/metadata_monitor.json',{})
    model=latest.get('model',{})
    policy=model.get('report',{}).get('routing_policy',{})
    queue=latest.get('queue',[])
    return {'schema_version':1,'checked_at_utc':now(),'cycle_exit_code':exit_code,
        'model_version':model.get('version'),'hypothesis_count':len(latest.get('hypotheses',[])),
        'routing_policy_macro_f1':policy.get('all_works_metrics',{}).get('macro_f1'),
        'routing_policy_coverage':policy.get('coverage'),'queue_count':len(queue),
        'identity_review_queue_count':sum(bool(r.get('identity_review_required')) or r.get('status') in ('manual_identity_conflict','manual_duplicate_check_required') for r in queue),
        'pending_identity_count':len(monitor.get('pending_identity_checks',[])),
        'health_status':health.get('status'),'monitor_status':monitor.get('last_status'),
        'next_eligible_date_local':monitor.get('next_eligible_date_local'),
        'network_enabled':not no_network,'clinical_cause_confirmed':False,
        'calibration_allowed':False,'automatic_training':False,
        'scope':'A scheduled public-metadata cycle, not continuous availability, clinical validation or proof of a cause.'}


def write_summary(path,result):
    if not path:return
    repo=os.environ.get('GITHUB_REPOSITORY','dawid4310-ai/DAWID')
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',repo):repo='dawid4310-ai/DAWID'
    base=f'https://github.com/{repo}/blob/main/.evar-state/'
    def cell(value):return str(value if value is not None else 'nieustalone').replace('\n',' ').replace('|','\\|').replace('<','&lt;').replace('>','&gt;')
    fields=[('Wersja modelu',result['model_version']),('Hipotezy',result['hypothesis_count']),
        ('Macro F1 końcowej reguły',result['routing_policy_macro_f1']),('Coverage',result['routing_policy_coverage']),
        ('Pozycje kolejki',result['queue_count']),('Nierozstrzygnięte pozycje kolejki',result['identity_review_queue_count']),
        ('Oczekujące kontrole PMID',result['pending_identity_count']),('Zdrowie',result['health_status']),
        ('Status monitora',result['monitor_status']),('Najbliższy termin zapytania',result['next_eligible_date_local']),
        ('Kod wyjścia cyklu',result['cycle_exit_code']),('Połączenia monitora dozwolone',result['network_enabled'])]
    text='## EVAR — jeden cykl publicznych metadanych\n\n| Pole | Wynik |\n|---|---|\n'
    text+=''.join(f'| {label} | {cell(value)} |\n' for label,value in fields)
    text+='\nSugestie tematów nie są prawdopodobieństwami przyczyn. Brak automatycznego uczenia, kalibracji i walidacji klinicznej. Liczby pending i kolejki mogą odnosić się do tych samych rekordów; nie należy ich sumować.\n\n'
    text+=f'[Podsumowanie]({base}public_summary.json) · [Kolejka i model]({base}state/latest.json) · [Terminy monitora]({base}state/metadata_monitor.json)\n\n'
    text+='Odnośniki pokażą nowy stan dopiero po poprawnym kroku zapisu. Błąd lub konflikt utrwalenia jest raportowany osobno; ten opis nie potwierdza wysłania commita.\n'
    with Path(path).open('a',encoding='utf-8') as f:f.write(text)


def md_text(value):
    """Public titles are text, never active HTML or Markdown links/images."""
    value=' '.join(str(value if value is not None else 'nieustalone').split())
    value=value.replace('&','&amp;').replace('<','&lt;').replace('>','&gt;')
    return re.sub(r'([\\`*_{}\[\]()#+.!|~\-])',r'\\\1',value)


def write_public_status(persisted,result):
    latest=load(persisted/'state/latest.json',{})
    monitor=load(persisted/'state/metadata_monitor.json',{})
    lines=['# EVAR — ostatni zapis kontroli','',
        'To publiczna mapa roboczych hipotez i kolejka bibliografii. Sugestie tematów nie są prawdopodobieństwami przyczyn. Brak automatycznego treningu, kalibracji i walidacji klinicznej.','',
        '| Pole | Wartość |','|---|---|']
    for label,key in [('Zapis UTC','checked_at_utc'),('Kod zakończenia cyklu','cycle_exit_code'),
            ('Wersja modelu','model_version'),('Hipotezy','hypothesis_count'),('Zdrowie','health_status'),
            ('Status monitora','monitor_status'),('Następny dopuszczalny dzień','next_eligible_date_local'),
            ('Macro F1 reguły sugestii','routing_policy_macro_f1'),('Coverage','routing_policy_coverage'),
            ('Kolejka','queue_count'),('Nierozstrzygnięte w kolejce','identity_review_queue_count'),
            ('Oczekujące kontrole PMID','pending_identity_count')]:
        lines.append('| '+label+' | '+md_text(result.get(key))+' |')
    lines+=['','Terminy GitHub mogą być opóźnione lub pominięte. Wiek tego zapisu nie potwierdza bieżącej dostępności. Liczniki pending i kolejki mogą opisywać te same rekordy.','',
        '[Dane podsumowania](public_summary.json) · [Pełny stan kolejki](state/latest.json) · [Terminy monitora](state/metadata_monitor.json)','',
        '## Źródła i sugestie do ręcznego przeglądu','']
    queue=latest.get('queue',[])
    if not queue:lines+=['W zapisanym stanie nie ma pozycji kolejki. Nie oznacza to braku nowych publikacji lub nierozstrzygniętych pytań.','']
    for row in queue:
        lines+=['### '+md_text(row.get('title','Tytuł niepodany')),'',
            '- Identyfikator: '+md_text(row.get('work_id')),
            '- Status: '+md_text(row.get('status')),
            '- Tożsamość wymaga oceny: '+('tak' if row.get('identity_review_required') else 'brak takiej flagi; nadal wymagany przegląd źródła')]
        suggestions=row.get('suggestions',[])
        lines+=['- Sugestie tematów: '+('; '.join(md_text(s.get('topic'))+' — '+md_text(s.get('score')) for s in suggestions) if suggestions else 'brak; temat pozostaje nieustalony'), '']
    pending=monitor.get('pending_identity_checks',[])
    if pending:
        lines+=['## Oczekujące tożsamości','',
            'Identyfikatory z niepełnej kontroli, nie lista nowych niezależnych badań: '+', '.join(md_text(r.get('pmid')) for r in pending)+'.','']
    lines+=['## Hipotezy i potrzebne pomiary','',
        'Poniżej istniejąca mapa, nie nowe ustalenia tego cyklu. Kategoria nieustalona pozostaje otwarta; nie ustanawiamy nowego typu przecieku.','']
    for row in latest.get('hypotheses',[]):
        lines+=['### '+md_text(row.get('id'))+' · '+md_text(row.get('title')),'',
            '- Grupa: '+md_text(row.get('group')),
            '- Pomiar rozdzielający: '+md_text(row.get('measurement')),
            '- Warunek obalenia: '+md_text(row.get('falsifier')),
            '- Wyniki przeciwne i ograniczenia: '+md_text(row.get('counterevidence')),'']
    write_bytes(persisted/'STATUS_PL.md',('\n'.join(lines)+'\n').encode('utf-8'))


def run_cycle(repo,data_dir,*,no_network=False,summary=None,context=None,executor=subprocess.run):
    repo=repo.resolve();data_dir=data_dir.resolve();package=repo/'virtual_lab/continuous_evidence'
    persisted=repo/'.evar-state'
    if data_dir.is_relative_to(package) or package.is_relative_to(data_dir) or data_dir==persisted:
        raise ValueError('Runtime data must be separate from package and persisted snapshot')
    data_dir.mkdir(parents=True,exist_ok=True)
    restore_state(persisted,data_dir)
    helper=repo/'cloud/pubmed_metadata.py'
    if not no_network and not helper.is_file():raise ValueError('Explicit public metadata helper is missing')
    if not no_network and (context is None or not context.is_file()):
        raise ValueError('Network cycle requires a prepared durable-checkpoint context')
    env=dict(os.environ,EVAR_ENTREZ_HELPER=str(helper),PYTHONDONTWRITEBYTECODE='1',PYTHONUNBUFFERED='1',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1')
    command=[sys.executable,'-B',str(repo/'actions/execute_cycle.py'),'--repo',str(repo),'--data-dir',str(data_dir)]
    if no_network:command.append('--no-network')
    if context is not None:command.extend(['--context',str(context.resolve())])
    started=now();code=1;failure_kind=None
    try:
        code=executor(command,cwd=repo,env=env,timeout=TIMEOUT_SECONDS,check=False).returncode
    except subprocess.TimeoutExpired:
        code=124;failure_kind='cycle_timeout'
    except Exception as error:
        code=1;failure_kind=type(error).__name__
    finally:
        clean_links(package,data_dir)
        copied=persist_state(data_dir,persisted)
        receipt={'schema_version':1,'started_at_utc':started,'finished_at_utc':now(),
            'exit_code':code,'failure_kind':failure_kind,'no_network':no_network,
            'persisted_files':copied,'clinical_cause_confirmed':False,'automatic_training':False}
        write_json(persisted/'cycle_receipt.json',receipt)
        result=summary_state(repo,persisted,code,no_network)
        write_json(persisted/'public_summary.json',result)
        write_public_status(persisted,result)
        write_summary(summary,result)
    return code


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--repo',type=Path,default=Path(__file__).resolve().parents[1])
    p.add_argument('--data-dir',type=Path,required=True)
    p.add_argument('--no-network',action='store_true')
    p.add_argument('--summary',type=Path)
    p.add_argument('--context',type=Path,help='Prepared state Git context; required before any network request')
    a=p.parse_args()
    try:return run_cycle(a.repo,a.data_dir,no_network=a.no_network or os.environ.get('EVAR_NO_NETWORK')=='1',summary=a.summary,context=a.context)
    except Exception as error:
        print(json.dumps({'event':'cycle_wrapper_error','error_kind':type(error).__name__,'clinical_cause_confirmed':False}),flush=True)
        return 1


if __name__=='__main__':raise SystemExit(main())

