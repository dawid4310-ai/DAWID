#!/usr/bin/env python3
"""EVAR's own bounded bibliographic client. No article or abstract endpoint.

CLI: one JSON request on stdin, one JSON response on stdout. This file is newly
written application code; it does not redistribute a plugin's implementation.
"""
from __future__ import annotations

import json
import re
import sys
import requests

BASE = 'https://eutils.ncbi.nlm.nih.gov/entrez/eutils/'
MAX_RESPONSE_BYTES = 1_500_000


def validate(payload):
    if not isinstance(payload, dict):
        raise ValueError('A JSON object is required')
    endpoint = payload.get('endpoint')
    if endpoint not in ('esearch', 'esummary'):
        raise ValueError('Only bibliographic esearch/esummary are allowed')
    params = payload.get('params')
    if not isinstance(params, dict) or params.get('db') != 'pubmed' or params.get('retmode') != 'json':
        raise ValueError('Only PubMed JSON metadata are allowed')
    allowed = {'db', 'retmode', 'term', 'retmax', 'sort'} if endpoint == 'esearch' else {'db', 'retmode', 'id'}
    if set(params) - allowed:
        raise ValueError('Unexpected parameters; credentials and other endpoints are not accepted')
    if endpoint == 'esearch':
        if type(params.get('retmax')) is not int or not 1 <= params['retmax'] <= 30:
            raise ValueError('The search limit is 30 records')
        term = params.get('term')
        if not isinstance(term, str) or not term.strip() or len(term) > 6000:
            raise ValueError('A bounded query is required')
        if params.get('sort', 'pub date') != 'pub date':
            raise ValueError('Only the planned publication-date ordering is supported')
    else:
        ids = params.get('id', '')
        if not isinstance(ids, str):
            raise ValueError('PMIDs must be comma-separated text')
        parts = ids.split(',')
        if not 1 <= len(parts) <= 30 or any(not re.fullmatch(r'[0-9]{1,20}', v) for v in parts):
            raise ValueError('Between one and thirty PMIDs are required')
        if len(parts) != len(set(parts)):
            raise ValueError('Duplicate PMIDs are not accepted')
    if payload.get('save_raw') is not False:
        raise ValueError('Raw response saving is disabled')
    return endpoint, dict(params)


def execute(payload, http_get=requests.get):
    endpoint, params = validate(payload)
    # One request, verified TLS, bounded connect/read timeout, no retry adapter.
    response = http_get(BASE + endpoint + '.fcgi', params=params,
                        timeout=(10, 30), stream=True,
                        headers={'User-Agent': 'EVAR-public-bibliographic-monitor/1.0'})
    try:
        if response.status_code != 200:
            raise ValueError('NCBI returned HTTP ' + str(response.status_code))
        chunks = []
        size = 0
        for chunk in response.iter_content(65536):
            size += len(chunk)
            if size > MAX_RESPONSE_BYTES:
                raise ValueError('Metadata response exceeded the size limit')
            chunks.append(chunk)
        data = json.loads(b''.join(chunks))
        key = 'esearchresult' if endpoint == 'esearch' else 'result'
        summary = data.get(key) if isinstance(data, dict) else None
        if not isinstance(summary, dict):
            raise ValueError('Missing bibliographic metadata object')
        if endpoint == 'esearch':
            ids = summary.get('idlist')
            if not isinstance(ids, list) or len(ids) > 30 or any(not str(i).isdigit() for i in ids):
                raise ValueError('Invalid search identifiers')
            if int(summary.get('count', -1)) < len(ids):
                raise ValueError('Invalid search count')
        else:
            expected = params['id'].split(',')
            if any(not isinstance(summary.get(i), dict) or not isinstance(summary[i].get('title'), str)
                   or not summary[i]['title'].strip() or len(summary[i]['title']) > 4000 for i in expected):
                raise ValueError('Missing or oversized requested bibliographic title')
            if any(str(k).isdigit() and str(k) not in expected for k in summary):
                raise ValueError('Unrequested bibliographic record returned')
            # Retain the fields the monitor actually uses, excluding authors and
            # unrelated bibliographic payload. No abstract/full-text extraction.
            summary = {i: {k: summary[i][k] for k in ('title', 'articleids', 'pubdate', 'pubtype')
                           if k in summary[i]} for i in expected}
        return {'ok': True, 'source': 'ncbi-pubmed-bibliographic-metadata', 'endpoint': endpoint,
                'database': 'pubmed', 'summary': summary,
                'sources': [{'url': response.url, 'title': 'NCBI PubMed bibliographic metadata',
                             'kind': 'metadata_lookup', 'supports_claim': False}],
                'warnings': ['Titles and identifiers only; no article review or causal evidence.']}
    finally:
        response.close()


def main():
    try:
        raw = sys.stdin.read(100_001)
        if len(raw) > 100_000:
            raise ValueError('Input exceeds size limit')
        output = execute(json.loads(raw))
        code = 0
    except Exception as error:
        output = {'ok': False, 'error': {'kind': type(error).__name__,
                  'message': 'Bibliographic request failed; inspect the reserved attempt. No automatic retry.'},
                  'sources': [], 'clinical_cause_confirmed': False}
        code = 1
    print(json.dumps(output, ensure_ascii=False, allow_nan=False))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
