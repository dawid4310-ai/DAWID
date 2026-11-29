"""Bounded prospective metadata monitor. Never reads article pages or raw data."""
from __future__ import annotations
from datetime import datetime,timezone,timedelta,date
import json
import os
import re
from pathlib import Path
import subprocess
import sys
from zoneinfo import ZoneInfo
from . import corpus
from .runtime import write_json,now,lock,read_or

HELPER=Path(os.environ.get('EVAR_ENTREZ_HELPER',str(Path(__file__).resolve().parents[2]/'cloud/pubmed_metadata.py')))
PREFIX='((EVAR[Title/Abstract] OR "endovascular aneurysm repair"[Title/Abstract] OR endoleak*[Title/Abstract] OR "aneurysm sac"[Title/Abstract]) OR (("indoxyl sulfate"[Title/Abstract] OR "indoxyl sulphate"[Title/Abstract] OR indoxylsulfate[Title/Abstract] OR indoxylsulphate[Title/Abstract] OR indican[Title/Abstract]) AND endothelial[Title/Abstract] AND (barrier*[Title/Abstract] OR permeab*[Title/Abstract] OR repair*[Title/Abstract])))'

def initialize(lab):
    path=lab/'continuous_evidence/state/metadata_monitor.json'
    if path.exists(): return corpus.read_json(path)
    dt=datetime.now(timezone.utc)
    local=dt.astimezone(ZoneInfo('Europe/Warsaw')).date()
    legacy_path=lab/'literature_v49/monitor_state.json'
    legacy=corpus.read_json(legacy_path) if legacy_path.exists() else {}
    eligible=legacy.get('next_eligible_metadata_check_date_local',str(local+timedelta(days=7)))
    start=legacy.get('next_metadata_window_start_date_utc',str(dt.date()))
    state={'baseline_created_at_utc':dt.isoformat(),
      'next_eligible_date_local':eligible,
      'next_window_start_utc':start,'minimum_days':7,
      'last_status':'prospective_monitor_initialized_no_network_request',
      'scope':'new_Date_Entrez_EVAR_endoleak_OR_IS_endothelial_barrier_metadata_only',
      'max_queries':1,'max_records':30,
      'seen_pmids':legacy.get('new_PMIDs_reviewed',[]),'seen_dois':legacy.get('new_DOIs_reviewed',[]),
      'lineage':'literature_v49/monitor_state.json' if legacy else None,
      'supersedes_v49_weekly_query':bool(legacy),'calibration_allowed':False}
    write_json(path,state);return state

def request(payload):
    result=subprocess.run([sys.executable,str(HELPER)],input=json.dumps(payload),
      text=True,capture_output=True,timeout=45,check=False)
    if result.returncode: raise RuntimeError('NCBI helper failed: '+result.stderr[:400])
    output=json.loads(result.stdout)
    if not output.get('ok'): raise RuntimeError('NCBI request failed: '+str(output.get('error')))
    return output

def project_duplicate(lab,identifier):
    # Includes research notes and archive text. Never hashes or analyses archived data.
    # Timeout is unresolved identity, never a declaration that no duplicate exists.
    try:
        if str(identifier).isdigit():
            escaped=re.escape(str(identifier))
            pattern=(r'pubmed\.ncbi\.nlm\.nih\.gov/'+escaped+r'([^0-9]|$)|'
              r'PMID[ :]*'+escaped+r'([^0-9]|$)|"pmid"\s*:\s*"?'+escaped+r'([^0-9]|$)')
            args=['rg','-l','-i','--regexp',pattern]
        else:args=['rg','-l','-i','-F','--',str(identifier)]
        if str(identifier).isdigit():
            args+=['--glob','*.json','--glob','*.md','--glob','*.txt',
              '--glob','!virtual_lab/continuous_evidence/**','.']
        else:
            args=['rg','-l','-i','-F','--glob','*.json','--glob','*.md','--glob','*.txt',
              '--glob','!virtual_lab/continuous_evidence/**','--',str(identifier),'.']
        r=subprocess.run(args,
          cwd=lab.parent,text=True,capture_output=True,timeout=15)
        if r.returncode not in (0,1): return None
        return bool(r.stdout.strip())
    except subprocess.TimeoutExpired: return None

def poll_if_due(lab,fetch=request,duplicate=project_duplicate,dt=None):
    lab=Path(lab);store=lab/'continuous_evidence/state'
    with lock(store) as acquired:
        if not acquired: return {'status':'already_running'}
        state=initialize(lab)
        dt=dt or datetime.now(timezone.utc)
        local=dt.astimezone(ZoneInfo('Europe/Warsaw')).date()
        if state.get('last_status')=='attempt_reserved':
            state.update(last_status='interrupted_no_automatic_retry',
              last_error='Previous reserved attempt did not record completion; retained for review.')
            write_json(store/'metadata_monitor.json',state)
        if local<date.fromisoformat(state['next_eligible_date_local']): return {'status':'not_due'}
        start=date.fromisoformat(state['next_window_start_utc'])
        end=dt.date()-timedelta(days=1)
        if end<start: return {'status':'no_completed_UTC_day'}
        run_id=dt.strftime('%Y%m%dT%H%M%S%fZ')
        directory=store/'metadata'/run_id;directory.mkdir(parents=True,exist_ok=False)
        term=PREFIX+f' AND ("{start:%Y/%m/%d}"[Date - Entrez] : "{end:%Y/%m/%d}"[Date - Entrez])'
        payload={'endpoint':'esearch','params':{'db':'pubmed','term':term,'retmode':'json','retmax':30,'sort':'pub date'},
          'record_path':'esearchresult','max_items':30,'max_depth':8,'timeout_sec':30,'save_raw':False}
        write_json(directory/'PLAN.json',{'created_at_utc':now(),'window_start':str(start),'window_end':str(end),
          'request':payload,'max_search_calls':1,'max_summary_records':30,'no_article_access':True,
          'no_biological_analysis':True,'duplicate_check_before_summary':True})
        # Reserve the slot before any network call: interruptions never cause hourly retries.
        state.update(last_status='attempt_reserved',last_attempt_date_local=str(local),
          next_eligible_date_local=str(local+timedelta(days=7)),last_attempt=str(directory.relative_to(lab)))
        write_json(store/'metadata_monitor.json',state)
        try:
            response=fetch(payload);write_json(directory/'esearch_response.json',response)
            summary=response['summary'];ids=summary['idlist'];count=int(summary['count'])
            if len(ids)>30 or any(not str(i).isdigit() for i in ids): raise ValueError('Invalid PubMed IDs')
            checks=[];fresh=[];pmid_unresolved=set()
            for pmid in ids:
                known=True if pmid in state.get('seen_pmids',[]) else duplicate(lab,str(pmid))
                checks.append({'pmid':pmid,'duplicate':known,'complete':known is not None})
                if known is not True:fresh.append(str(pmid))
                if known is None:pmid_unresolved.add(str(pmid))
            write_json(directory/'pmid_duplicate_check.json',checks)
            records=[]
            pending={r['pmid']:r for r in state.get('pending_identity_checks',[])}
            for check in checks:
                if not check['complete']:
                    pending[str(check['pmid'])]={'pmid':str(check['pmid']),
                      'reason':'Nieukończona kontrola PMID w projekcie; bez odczytu artykułu i bez uznania za nową publikację.',
                      'recorded_at_utc':now()}
            if fresh:
                metadata_payload={'endpoint':'esummary','params':{'db':'pubmed','id':','.join(fresh),'retmode':'json'},
                    'record_path':'result','max_items':31,'max_depth':8,'timeout_sec':30,'save_raw':False}
                write_json(directory/'esummary_request.json',metadata_payload)
                metadata=fetch(metadata_payload);write_json(directory/'esummary_response.json',metadata)
                data=metadata['summary']
                for pmid in fresh:
                    r=data.get(pmid)
                    if not r or not isinstance(r.get('title'),str):
                        raise ValueError('Missing PubMed metadata for '+pmid)
                    doi=next((a['value'] for a in r.get('articleids',[]) if a.get('idtype')=='doi'),None)
                    known=duplicate(lab,doi) if doi else False
                    checks.append({'pmid':pmid,'doi':doi,'duplicate':known,'complete':known is not None})
                    identity_unresolved=known is None or pmid in pmid_unresolved
                    if known:
                        pending.pop(pmid,None)
                        continue
                    if identity_unresolved:
                        pending[pmid]={'pmid':pmid,'doi':doi,
                          'reason':'Nieukończona pełna kontrola tożsamości. DOI/tytuł służą jej rozstrzygnięciu i trasowaniu; rekord nie jest uznany za nową publikację.',
                          'recorded_at_utc':now()}
                    records.append({'pmid':pmid,'doi':doi,'title':r['title'],
                      'url':'https://pubmed.ncbi.nlm.nih.gov/'+pmid+'/',
                      'pubdate':r.get('pubdate'),'publication_types':r.get('pubtype',[]),
                      'title_may_be_truncated_by_helper':len(r['title'])>=237,
                      'identity_review_required':identity_unresolved,
                      'access':'metadata_only','gate_status':'not_assessed'})
            write_json(directory/'duplicate_check.json',checks)
            if records:
                write_json(lab/'continuous_evidence/incoming'/('pubmed_'+run_id+'.json'),
                   {'schema_version':1,'origin':'prospective_pubmed_metadata','records':records})
            incomplete=bool(pending)
            state.update(last_status='review_required_incomplete_duplicate_scan' if incomplete else
              ('new_metadata_requires_review' if records else 'no_new_eligible_metadata'),
              last_window_start_utc=str(start),last_window_end_utc=str(end),
              next_window_start_utc=str(end+timedelta(days=1)),last_query=term,
              last_count=count,returned_ids=ids,truncated_window=count>30,
              last_new_record_count=len(records),last_completed_at_utc=now())
            state['unread_record_count']=max(count-len(ids),0)
            if count>30:
                state['coverage_backlog']=state.get('coverage_backlog',[])+[
                  {'query':term,'window':[str(start),str(end)],'unread_record_count':count-len(ids),
                    'reason':'Limit 30; window is not a complete literature screen. No automatic extra series.'}]
            # Unresolved scans remain explicitly in the run receipt; not silently called new.
            unresolved=set(pending)
            state['pending_identity_checks']=list(pending.values())
            state['seen_pmids']=sorted(set(state.get('seen_pmids',[]))|({str(x) for x in ids}-unresolved))
            state['seen_dois']=sorted(set(state.get('seen_dois',[]))|set(r['doi'] for r in records if r.get('doi') and not r.get('identity_review_required')))
            write_json(directory/'result.json',{'status':state['last_status'],'query':term,
              'window':[str(start),str(end)],'count':count,'returned_ids':ids,'new_metadata':records,
              'duplicate_checks_complete':not incomplete,'truncated_window':count>30,
              'clinical_cause_confirmed':False,'sources':[],
              'checked_sources':[dict(s,supports_claim=False,kind='metadata_lookup') for s in response.get('sources',[])]})
            write_json(store/'metadata_monitor.json',state)
            return {'status':state['last_status'],'new_records':len(records)}
        except Exception as error:
            state.update(last_status='failed_no_automatic_retry',last_error=type(error).__name__+': '+str(error))
            write_json(directory/'error.json',{'at_utc':now(),'error':state['last_error']})
            write_json(store/'metadata_monitor.json',state)
            raise
