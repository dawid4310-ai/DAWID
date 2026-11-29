#!/usr/bin/env python3
"""Explicit main/state protocol. Local tests use local-only bare remotes.

Production invocation belongs only to the approved GitHub workflow. Never force
push, never stage source changes, and never overwrite a changed remote state.
"""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from run_cycle import state_path_allowed, state_bytes, MAX_TOTAL


def git(repo,*args,allowed=(0,)):
    r=subprocess.run(['git',*args],cwd=repo,text=True,capture_output=True,check=False,timeout=60)
    if r.returncode not in allowed:raise RuntimeError('Git operation failed: '+args[0])
    return r.stdout.strip(),r.returncode


def is_state(path):return path.startswith('.evar-state/') and state_path_allowed(path[len('.evar-state/'):])


def changed_names(repo,*args):
    out,_=git(repo,*args)
    return [name for name in out.split('\0') if name]


def verify_state(repo):
    base=repo/'.evar-state';total=0
    if base.is_symlink():raise ValueError('State root symlink refused')
    if not base.exists():return
    for path in base.rglob('*'):
        if path.is_symlink():raise ValueError('Committed state symlink refused')
        if path.is_file():
            if not state_path_allowed(path.relative_to(base)):raise ValueError('Unapproved state file')
            total+=len(state_bytes(path))
            if total>MAX_TOTAL:raise ValueError('State size budget exceeded')


def fetch_main(repo):
    git(repo,'fetch','--no-tags','origin','main')
    sha,_=git(repo,'rev-parse','FETCH_HEAD^{commit}')
    return sha


def prepare(repo,context):
    status,_=git(repo,'status','--porcelain','--untracked-files=all')
    if status:raise ValueError('Source checkout is not clean')
    source,_=git(repo,'rev-parse','HEAD^{commit}')
    remote=fetch_main(repo)
    _,rc=git(repo,'merge-base','--is-ancestor',source,remote,allowed=(0,1))
    if rc:raise ValueError('Checked-out source commit is not present on current main')
    differences=changed_names(repo,'diff','--name-only','-z',source,remote)
    if any(not is_state(name) for name in differences):
        raise ValueError('Main source changed after checkout; dispatch the latest source instead')
    tree,_=git(repo,'ls-tree','--name-only',remote,'--','.evar-state')
    if tree:
        git(repo,'restore','--source='+remote,'--staged','--worktree','--','.evar-state')
    elif differences:
        raise ValueError('Remote deleted state; refusing to silently reset the seed')
    # Only state differs (verified above); align parent without checking out or
    # replacing any source file. No remote branch is changed by this step.
    if source!=remote:git(repo,'reset','--soft',remote)
    verify_state(repo)
    context.parent.mkdir(parents=True,exist_ok=True)
    context.write_text(json.dumps({'source_commit':source,'base_main_commit':remote,'state_paths_only':True})+'\n')
    print(json.dumps({'event':'state_restored','source_commit':source,'base_main_commit':remote}))


def persist(repo,context):
    ctx=json.loads(context.read_text())
    verify_state(repo)
    paths=set(changed_names(repo,'diff','--name-only','-z'))
    paths.update(changed_names(repo,'diff','--cached','--name-only','-z'))
    paths.update(changed_names(repo,'ls-files','--others','--exclude-standard','-z'))
    if any(not is_state(name) for name in paths):raise ValueError('Non-state change refused; sources are read only')
    latest=fetch_main(repo)
    if latest!=ctx['base_main_commit']:
        raise ValueError('Main changed during cycle; no state overwrite and no force push')
    if not paths:
        print(json.dumps({'event':'state_unchanged','committed':False}));return
    git(repo,'add','--','.evar-state')
    staged=changed_names(repo,'diff','--cached','--name-only','-z')
    if any(not is_state(name) for name in staged):raise ValueError('Unapproved staged path')
    if not staged:
        print(json.dumps({'event':'state_unchanged','committed':False}));return
    git(repo,'-c','user.name=github-actions[bot]','-c','user.email=41898282+github-actions[bot]@users.noreply.github.com',
        'commit','-m','Update EVAR public monitoring state')
    git(repo,'push','origin','HEAD:refs/heads/main')
    sha,_=git(repo,'rev-parse','HEAD')
    # A later query checkpoint and final persist must recognize our own commit.
    ctx['base_main_commit']=sha
    context.write_text(json.dumps(ctx)+'\n')
    print(json.dumps({'event':'state_persisted','commit':sha,'changed_files':len(staged),'clinical_cause_confirmed':False}))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=['prepare','persist'])
    p.add_argument('--repo',type=Path,default=Path.cwd())
    p.add_argument('--context',type=Path,required=True)
    a=p.parse_args()
    try:(prepare if a.mode=='prepare' else persist)(a.repo.resolve(),a.context.resolve());return 0
    except Exception as error:
        # Git output may contain remote credentials; never print it.
        message={'event':'state_git_error','mode':a.mode,'error_kind':type(error).__name__,
                 'details':'State was not confirmed persisted. Review a stale checkout, concurrent main change, allowlist or Git permission failure. No force push was attempted.'}
        print(json.dumps(message),flush=True)
        summary=os.environ.get('GITHUB_STEP_SUMMARY')
        if summary:
            with open(summary,'a') as f:f.write('\n**Błąd utrwalenia lub przywrócenia stanu.** Nie potwierdzono zapisu cyklu. Nie nadpisano równoległej zmiany ani nie użyto force push. Zachowany tylko lokalnie termin próby może wymagać ręcznej kontroli przed kolejnym uruchomieniem.\n')
        return 1


if __name__=='__main__':raise SystemExit(main())

