"""CLI for approved public task packets and a loopback model.

The checkpoint command is a wrapper-controlled argv array. It is never read from
a task or generated model output and is never passed to a shell.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

from .client import LlamaClient
from .core import inspect_state, normalize_task, prepare, run_task


def load_tasks(directory):
    directory = Path(directory)
    paths = sorted(directory.glob('*.json'))
    if len(paths) > 100:
        raise ValueError('At most100 explicitly approved task files are allowed')
    tasks = []
    task_ids = set()
    for path in paths:
        if path.is_symlink() or path.stat().st_size > 100_000:
            raise ValueError('Unsafe or excessive task file')
        task = normalize_task(json.loads(path.read_text(encoding='utf-8')))
        if task['task_id'] in task_ids:
            raise ValueError('Duplicate task_id in approved task directory')
        task_ids.add(task['task_id'])
        tasks.append(task)
    return tasks


def main(argv=None):
    parser = argparse.ArgumentParser(description='EVAR bounded public drafting agents')
    parser.add_argument('command', choices=('prepare', 'run', 'status'))
    parser.add_argument('--tasks-dir', required=True)
    parser.add_argument('--state-dir', required=True)
    parser.add_argument('--now-utc', help='Explicit aware timestamp for verification fixtures only')
    parser.add_argument('--server-url', default='http://127.0.0.1:8080')
    parser.add_argument('--model-id', default='local-open-model')
    parser.add_argument('--model-timeout', type=int, default=300)
    parser.add_argument('--max-roles', type=int)
    parser.add_argument('--checkpoint-command-json', help='Wrapper-controlled nonempty argv array; no shell')
    parser.add_argument('--selection-file', help='Optional private wrapper output containing read-only prepare result')
    args = parser.parse_args(argv)
    try:
        tasks = load_tasks(args.tasks_dir)
        selection = prepare(tasks, args.state_dir, now_utc=args.now_utc)
        if args.command == 'prepare':
            if args.selection_file:
                path = Path(args.selection_file)
                if path.exists() or path.is_symlink():
                    raise ValueError('Selection output must be a new wrapper path')
                path.write_text(json.dumps(selection, ensure_ascii=False, indent=2) + '\n')
            # Do not print the full public packet to an Actions output parser.
            print(json.dumps({k: v for k, v in selection.items() if k not in ('task', 'statuses')}))
            return 0
        if args.command == 'status':
            print(json.dumps({'selection': {k: v for k, v in selection.items() if k != 'task'},
                              'tasks': [inspect_state(x, args.state_dir) for x in tasks]}, ensure_ascii=False))
            return 0
        if not selection['ready']:
            print(json.dumps(selection, ensure_ascii=False))
            return 0
        if not args.checkpoint_command_json:
            raise ValueError('run requires a durable checkpoint argv supplied by the cloud wrapper')
        command = json.loads(args.checkpoint_command_json)
        if (not isinstance(command, list) or not command or len(command) > 30
                or any(not isinstance(x, str) or not x or len(x) > 2000 or '\0' in x for x in command)):
            raise ValueError('Checkpoint command must be a bounded nonempty argv array')

        def checkpoint():
            result = subprocess.run(command, check=False, capture_output=True, text=True, timeout=90)
            if result.returncode != 0:
                # No stdout/stderr is inserted into a public task: wrapper logs
                # may include credential helpers. The wrapper owns those logs.
                raise RuntimeError(f'Durable checkpoint command failed with exit{result.returncode}')

        client = LlamaClient(args.server_url, model_id=args.model_id, timeout=args.model_timeout)
        result = run_task(selection['task'], args.state_dir, client, checkpoint,
                          now_utc=args.now_utc, max_roles=args.max_roles)
        compact = {k: v for k, v in result.items() if k not in ('state', 'report')}
        if 'state' in result:
            compact.update(status=result['state']['status'], task_digest=result['state']['task_digest'],
                           roles=result['state']['roles'])
        print(json.dumps(compact, ensure_ascii=False))
        return 2 if result.get('state', {}).get('status') == 'blocked_awaiting_review' else 0
    except Exception as exc:
        print(json.dumps({'status': 'error', 'error_type': type(exc).__name__, 'error': str(exc)[:1500]}))
        return 1


if __name__ == '__main__':
    sys.exit(main())
