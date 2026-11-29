"""Incremental, single-writer evidence queue; no automatic medical conclusions."""
from __future__ import annotations
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import tempfile
import time
from datetime import datetime,timezone
from . import corpus,router

PACKAGE=Path(__file__).resolve().parent
LAB=PACKAGE.parent

def now(): return datetime.now(timezone.utc).isoformat()

def write_json(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    fd,temp=tempfile.mkstemp(dir=path.parent,prefix='.'+path.name)
    try:
        with os.fdopen(fd,'w') as stream:
            json.dump(data,stream,ensure_ascii=False,indent=2,allow_nan=False)
            stream.flush();os.fsync(stream.fileno())
        os.replace(temp,path)
    finally:
        if os.path.exists(temp): os.unlink(temp)

@contextlib.contextmanager
def lock(store):
    store.mkdir(parents=True,exist_ok=True)
    with (store/'worker.lock').open('a') as stream:
        try: fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            yield False;return
        try: yield True
        finally: fcntl.flock(stream,fcntl.LOCK_UN)

def read_or(path,default):
    return corpus.read_json(path) if path.exists() else default

def source_paths(lab):
    p=lab/'continuous_evidence'
    return [lab/n for n,_ in corpus.LEDGERS]+[
      p/'hypotheses.json',p/'active_model.json',
      lab/'literature_v48/measurement_gate.json',lab/'literature_v49/measurement_gate.json'
      ]+sorted((p/'incoming').glob('*.json'))

def signature(path):
    stat=path.stat()
    return [stat.st_mtime_ns,stat.st_size]

def tick(lab=LAB,store=None):
    lab=Path(lab);package=lab/'continuous_evidence'
    store=Path(store or package/'state')
    with lock(store) as acquired:
        if not acquired: return {'status':'already_running'}
        try:
            state=read_or(store/'worker.json',{})
            paths=source_paths(lab)
            previous=state.get('files',{})
            current={}; changed=[]
            for path in paths:
                key=str(path.relative_to(lab));stat=signature(path)
                prior=previous.get(key,{})
                digest=prior.get('sha256') if prior.get('stat')==stat else hashlib.sha256(path.read_bytes()).hexdigest()
                current[key]={'stat':stat,'sha256':digest}
                if digest!=prior.get('sha256'): changed.append(key)
            removed=sorted(set(previous)-set(current))
            if not changed and not removed:
                write_json(store/'health.json',{'status':'ok' if not state.get('input_errors') else 'input_error',
                  'last_check_utc':now(),'last_analysis_utc':state.get('last_analysis_utc'),
                  'input_errors':state.get('input_errors',[]),'error':None})
                return {'status':'unchanged','trained':False,'analysis_created':False}
            active=corpus.read_json(package/'active_model.json')
            version=active['version']
            if not isinstance(version,str) or not version or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in version):
                raise ValueError('Invalid model version')
            model=router.load(package/'models'/version)
            seed=corpus.read_json(package/'models'/version/'corpus.json')
            existing=set(a for r in seed for a in r['aliases'])
            # The current identity registry is separate from frozen training data.
            # A new source ledger can add a known work without retraining the model.
            ledger_names={n for n,_ in corpus.LEDGERS}
            if not previous or any(k in ledger_names for k in changed):
                for relative,_ in corpus.LEDGERS:
                    for r in corpus.read_json(lab/relative).get('sources',[]):
                        if isinstance(r,dict): existing.update(corpus.aliases(r))
            existing.update(state.get('known_aliases',[]))
            new_records,errors=corpus.incoming(lab)
            run_id=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
            analysis_dir=store/'analyses'/run_id;analysis_dir.mkdir(parents=True,exist_ok=False)
            when=now()
            write_json(analysis_dir/'protocol.json',{'created_before_inference_utc':when,
              'model_version':version,'files':current,'purpose':'title_topic_routing_only',
              'medical_simulations':0,'calibration_allowed':False})
            queue=[]
            for r in new_records:
                if r.get('identity_conflict'):
                    queue.append(dict(r,status='manual_identity_conflict',suggestions=[],
                      reason='Zbieżny tytuł przy różnych identyfikatorach: wymaga rozstrzygnięcia tożsamości.',
                      clinical_cause_confirmed=False,calibration_allowed=False));continue
                if set(r['aliases']) & existing:
                    queue.append(dict(r,status='duplicate_known_work',suggestions=[],
                       reason='Publikacja już obecna w korpusie; nie stanowi niezależnej replikacji.',
                       clinical_cause_confirmed=False,calibration_allowed=False));continue
                suggestions,reason,coverage=router.suggest(model,r['title'])
                if r.get('identity_review_required'):
                    reason='Pełna tożsamość nierozstrzygnięta; nie uznano rekordu za nową publikację. '+reason
                queue.append(dict(r,status='manual_identity_review_required' if r.get('identity_review_required') else 'manual_review_required',suggestions=suggestions,
                  reason=reason,vocabulary_coverage=coverage,clinical_cause_confirmed=False,
                  calibration_allowed=False,gate_status='not_assessed',input_kind='title_only'))
            hypotheses=corpus.read_json(package/'hypotheses.json')
            if not isinstance(hypotheses,list) or any(not all(r.get(k) for k in
               ('id','group','title','factor','mediator','endpoint','rival','measurement','falsifier','reports')) for r in hypotheses):
                raise ValueError('Incomplete hypothesis map')
            retrain=(state.get('model_retraining_required',False) if state.get('model_version')==version else False)
            retrain=retrain or (any(k in {n for n,_ in corpus.LEDGERS} for k in changed) and bool(previous))
            report={'schema_version':1,'updated_at_utc':when,'run_id':run_id,
              'clinical_cause_confirmed':False,'calibration_allowed':False,
              'model':{'status':'experimental_topic_router','version':version,'report':model[2]},
              'hypotheses':hypotheses,'queue':queue,'input_errors':errors,
              'changed_files':changed,'removed_files':removed,
              'model_retraining_required':retrain,
              'new_medical_simulations':0,'new_biological_experiments':0,
              'network_training_this_tick':False,'no_automatic_promotion':True}
            write_json(analysis_dir/'result.json',report)
            write_json(store/'latest.json',report)
            write_json(store/'worker.json',{'files':current,'last_analysis_utc':when,
              'latest_run':run_id,'input_errors':errors,'model_version':version,
              'known_aliases':sorted(existing),'model_retraining_required':retrain})
            write_json(store/'health.json',{'status':'input_error' if errors else 'ok',
              'last_check_utc':now(),'last_analysis_utc':when,'input_errors':errors,'error':None})
            return {'status':'updated','run_id':run_id,'queued':len(queue),'input_errors':len(errors),'trained':False}
        except Exception as error:
            write_json(store/'health.json',{'status':'error','last_check_utc':now(),
              'error':type(error).__name__+': '+str(error)})
            raise

def public_state(lab=LAB):
    lab=Path(lab);p=lab/'continuous_evidence';store=p/'state'
    data=read_or(store/'latest.json',{'schema_version':1,'model':{'status':'not_initialized'},'hypotheses':[],'queue':[]})
    data['health']=read_or(store/'health.json',{'status':'not_started'})
    data['monitor']=read_or(store/'metadata_monitor.json',{'next_eligible_date_local':None,'last_status':'not_initialized'})
    data['deployment']=read_or(store/'deployment.json',read_or(p/'deployment.json',{'cloud_status':'not_deployed','cloud_required':True}))
    queued_aliases={a for r in data.get('queue',[]) for a in r.get('aliases',[])}
    for record in data['monitor'].get('pending_identity_checks',[]):
        if 'pmid:'+record['pmid'] in queued_aliases:continue
        data.setdefault('queue',[]).append({'work_id':'pmid:'+record['pmid'],
          'title':'Rekord PubMed '+record['pmid']+' — tożsamość wymaga sprawdzenia',
          'url':'https://pubmed.ncbi.nlm.nih.gov/'+record['pmid']+'/',
          'status':'manual_duplicate_check_required','suggestions':[],
          'reason':record.get('reason','Nieukończona kontrola duplikatów; nie uznano rekordu za nowe badanie.'),
          'clinical_cause_confirmed':False,'calibration_allowed':False})
    h=data['health']
    if h.get('last_check_utc'):
        age=(datetime.now(timezone.utc)-datetime.fromisoformat(h['last_check_utc'])).total_seconds()
        h['age_seconds']=age
        if age>180: h['status']='stale'
    data['clinical_cause_confirmed']=False;data['calibration_allowed']=False
    return data

def ingest(record,lab=LAB):
    if not isinstance(record,dict): raise ValueError('Wymagany obiekt źródła.')
    title=record.get('title');url=record.get('url')
    if not isinstance(title,str) or not title.strip() or len(title)>4000 or not corpus.public_url(url):
        raise ValueError('Podaj tytuł i publiczny adres http/https. Lokalny adres nie jest źródłem publicznym.')
    clean={'title':title.strip(),'url':url}
    for field in ('doi','pmid'):
        value=record.get(field)
        if value:
            if not isinstance(value,str) or len(value)>300: raise ValueError('Nieprawidłowy identyfikator.')
            if field=='doi' and not corpus.normalized_doi(value): raise ValueError('Nieprawidłowy DOI.')
            if field=='pmid' and not value.isdigit(): raise ValueError('Nieprawidłowy PMID.')
            clean[field]=value
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    path=Path(lab)/'continuous_evidence/incoming'/('manual_'+stamp+'.json')
    if path.exists(): raise ValueError('Kolizja zapisu źródła; nic nie nadpisano.')
    write_json(path,{'schema_version':1,'origin':'manual_public_title','records':[clean]})
    return {'status':'accepted','file':path.name}

def read_report(relative,lab=LAB):
    lab=Path(lab)
    allowed={r for h in corpus.read_json(lab/'continuous_evidence/hypotheses.json') for r in h['reports']}
    allowed.update({'continuous_evidence/README_PL.md','continuous_evidence/REPORT_PL.md'})
    if relative not in allowed: raise FileNotFoundError('Report is not on the explicit public report list')
    path=(lab/relative).resolve()
    if not path.is_relative_to(lab.resolve()) or path.suffix not in ('.md','.json'):
        raise ValueError('Invalid report path')
    return path.read_bytes()

def run_loop(stop,lab=LAB,interval=60,poll=True):
    # A wake is an incremental file check. Unchanged corpus never retrains.
    while not stop.is_set():
        try:
            tick(lab)
            if poll:
                from .monitor import poll_if_due
                poll_if_due(Path(lab))
        except Exception as error:
            print(now(),type(error).__name__,str(error),flush=True)
        stop.wait(interval)
