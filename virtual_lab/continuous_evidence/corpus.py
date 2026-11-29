"""Explicit public title ledgers. Review fields are never model features."""
from __future__ import annotations
import json
import hashlib
import ipaddress
import re
import unicodedata
from pathlib import Path
from urllib.parse import unquote, urlsplit
from .router import tokens

LEDGERS = [
 ('literature_v2/clinical_sources.json',2),('literature_v2/materials_sources.json',1),
 ('literature_v3/manufacturing_sources.json',1),('literature_v4/blood_models_sources.json',2),
 ('literature_v4/optical_sources.json',2),('literature_v5/transport_sources.json',2),
 ('literature_v6/contact_mechanics_sources.json',0),('literature_v7/sources.json',0),
 ('literature_v8/sources.json',0),('literature_v46/exposure_clinical_sources.json',5),
 ('literature_v46/hemostasis_sources.json',3),('literature_v46/wall_sources.json',4),
 ('literature_v48/sources.json',5),('literature_v49/sources.json',5)]

# Citations already reviewed in v49, which lacks a title field in its ledger.
# These restore bibliographic titles only, not measurements or findings.
TITLE_OVERRIDES = {
 '10.1155/2019/5847040':'Role of Resveratrol on Indoxyl Sulfate-Induced Endothelial Hyperpermeability via Aryl Hydrocarbon Receptor (AHR)/Src-Dependent Pathway',
 '10.1038/s41598-024-69124-w':'The microbial metabolite p-cresol compromises the vascular barrier and induces endothelial cytotoxicity and inflammation in a 3D human vessel-on-a-chip',
 '10.1093/ndt/gfy111':'Stabilization of cell-cell junctions by active vitamin D ameliorates uraemia-induced loss of human endothelial barrier function',
 '10.1002/jcb.23435':'Effects of indoxyl sulfate on adherens junctions of endothelial cells and the underlying signaling mechanism',
 '10.1186/s12967-024-05654-1':'Indoxyl sulfate induces retinal microvascular injury via COX-2/PGE2 activation in diabetic retinopathy',
 '10.3390/toxins18080334':'Indoxyl Sulfate-Mediated Blood-Brain Barrier Damage in Chronic Kidney Disease'}

def read_json(path):
    path = Path(path)
    if path.stat().st_size>2_000_000: raise ValueError(f'JSON exceeds 2MB: {path.name}')
    return json.loads(path.read_text(),parse_constant=lambda x: (_ for _ in ()).throw(ValueError('Nonfinite JSON')))

def public_url(url):
    if not isinstance(url,str): return False
    try:
        p=urlsplit(url)
        try:
            if not ipaddress.ip_address(p.hostname).is_global: return False
        except ValueError: pass
        return (p.scheme in ('https','http') and bool(p.hostname) and not p.username and not p.password
          and '.' in p.hostname and p.hostname not in ('localhost','127.0.0.1','0.0.0.0','::1')
          and not p.hostname.endswith(('.local','.internal')))
    except ValueError: return False

def normalized_doi(text):
    m = re.search(r'10\.\d{4,9}/[-._;()/:a-z0-9]+',unquote(str(text)).lower())
    return m.group(0).rstrip('.,;') if m else None

def aliases(record):
    result=set()
    doi = normalized_doi(record.get('doi',''))
    if doi: result.add('doi:'+doi)
    pmid = str(record.get('pmid',''))
    if pmid.isdigit(): result.add('pmid:'+pmid)
    for url in [record.get('url',''),*record.get('urls',[])]:
        if not isinstance(url,str): continue
        doi=normalized_doi(url)
        if doi: result.add('doi:'+doi)
        m=re.search(r'pubmed\.ncbi\.nlm\.nih\.gov/(\d+)',url)
        if m: result.add('pmid:'+m.group(1))
    for key in ('study_family_id',):
        if record.get(key): result.add('family:'+str(record[key]))
    # Conservative grouping prevents title duplicates entering different splits.
    title=record.get('title') or record.get('short_title') or ''
    identity_title=re.sub(r'\W+',' ',unicodedata.normalize('NFKC',title).casefold()).strip()
    if identity_title: result.add('title:'+identity_title)
    if not result and title:
        result.add('text:'+hashlib.sha256(title.encode()).hexdigest())
    return result

def merge_works(records):
    groups=[]
    for record in records:
        identity=set(record['aliases'])
        matches=[]
        conflict=False
        for g in groups:
            overlap=identity & set(g['aliases'])
            if not overlap:continue
            left={a for a in identity if not a.startswith(('title:','text:'))}
            right={a for a in g['aliases'] if not a.startswith(('title:','text:'))}
            if left and right and not left & right:
                # Matching titles with different stable IDs need identity review.
                # They are not one publication and cannot be independent training rows.
                conflict=True;g['identity_conflict']=True
            else:matches.append(g)
        merged=dict(record)
        if conflict:merged['identity_conflict']=True
        merged['labels']=list(record.get('labels',[]))
        merged['provenance']=list(record.get('provenance',[]))
        for g in matches:
            groups.remove(g)
            identity.update(g['aliases'])
            merged['labels']+=g.get('labels',[])
            merged['provenance']+=g.get('provenance',[])
            if len(g['title'])>len(merged['title']): merged['title']=g['title']
        merged['aliases']=sorted(identity)
        merged['labels']=sorted(set(merged['labels']))
        preferred=sorted(identity,key=lambda s:(not s.startswith('doi:'),not s.startswith('pmid:'),s))
        merged['work_id']=preferred[0]
        groups.append(merged)
    return sorted(groups,key=lambda r:r['work_id'])

def build_corpus(lab):
    records=[]; exclusions=[]
    for relative,topic in LEDGERS:
        d=read_json(lab/relative)
        for i,r in enumerate(d.get('sources',[])):
            if not isinstance(r,dict):
                exclusions.append({'file':relative,'row':i,'reason':'not_a_source_object'});continue
            doi=normalized_doi(r.get('doi',''))
            title=r.get('title') or r.get('short_title') or TITLE_OVERRIDES.get(doi,'')
            kind='title' if r.get('title') else ('editorial_short_title' if r.get('short_title') else 'restored_bibliographic_title')
            url=next((u for u in [r.get('url',''),*r.get('urls',[])] if public_url(u)),None)
            if not title or len(tokens(title))<3 or not url:
                exclusions.append({'file':relative,'row':i,'reason':'missing_usable_public_title_or_url'});continue
            identity=aliases(dict(r,title=title))
            records.append({'title':title,'url':url,'aliases':sorted(identity),'labels':[topic],
                'provenance':[{'ledger':relative,'row':i,'input_kind':kind,
                'label_origin':'weak_collection_context','access':r.get('access',r.get('access_depth',r.get('access_scope','unverified')))}]})
    groups=merge_works(records)
    quarantined=[r for r in groups if r.get('identity_conflict')]
    merged=[r for r in groups if not r.get('identity_conflict')]
    return merged,{'input_entries':len(records),'unique_work_groups':len(merged),
                   'merged_entries':len(records)-len(groups),'excluded_entries':exclusions,
                   'quarantined_identity_conflicts':quarantined,
                   'unknown_shared_cohort_independence':True}

def incoming(lab):
    records=[]; errors=[]
    files=sorted((lab/'continuous_evidence'/'incoming').glob('*.json'))
    if len(files)>500: raise ValueError('More than 500 feed files; explicit curation required')
    for path in files:
        try:
            pending=[]
            data=read_json(path)
            if not isinstance(data,dict) or data.get('schema_version')!=1 or not isinstance(data.get('records'),list):
                raise ValueError('Expected schema_version=1 and records array')
            if len(data['records'])>100: raise ValueError('More than 100 records in one feed')
            for row,r in enumerate(data['records']):
                if not isinstance(r,dict) or not isinstance(r.get('title'),str) or not r['title'].strip():
                    raise ValueError(f'Row {row}: missing title')
                if len(r['title'])>4000 or not public_url(r.get('url')):
                    raise ValueError(f'Row {row}: invalid public URL or title')
                # External fields named labels, cause, approved, etc. are deliberately ignored.
                clean_identity={k:r[k] for k in ('title','url','doi','pmid') if k in r}
                pending.append({'title':r['title'],'url':r['url'],'aliases':sorted(aliases(clean_identity)),
                    'identity_review_required':bool(r.get('identity_review_required',False)),
                    'publication_date':r.get('pubdate'), 'publication_types':r.get('publication_types',[]),
                    'title_may_be_truncated_by_helper':bool(r.get('title_may_be_truncated_by_helper',False)),
                    'labels':[],'provenance':[{'file':path.name,'row':row,'access':'metadata_only_unless_separately_reviewed'}]})
            records.extend(pending)
        except (ValueError,OSError,TypeError) as error:
            errors.append({'file':path.name,'error':str(error)})
    return merge_works(records),errors
