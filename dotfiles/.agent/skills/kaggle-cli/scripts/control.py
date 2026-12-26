"""Prepare a private script, dispatch it once, or wait for a specific Kaggle version."""

import argparse
import json
import re
import secrets
import shutil
import subprocess
import time
from pathlib import Path
from urllib.parse import urlsplit


def cli(*args, timeout=60):
    result = subprocess.run(
        ['kaggle', 'kernels', *args], capture_output=True, text=True, timeout=timeout
    )
    if result.returncode:
        raise SystemExit(f'kaggle kernels {args[0]} failed (exit {result.returncode})')
    return result.stdout


def prepare(args):
    if args.script.suffix != '.py' or not args.script.is_file():
        raise SystemExit('Expected a Python script')
    job = args.job
    job.mkdir(mode=0o700)
    stage = job / 'stage'
    stage.mkdir()
    cli('init', '-p', str(stage))
    path = stage / 'kernel-metadata.json'
    owner = json.loads(path.read_text())['id'].split('/')[0]
    if not re.fullmatch(r'[a-zA-Z0-9_-]+', owner):
        raise SystemExit('Could not identify the Kaggle owner')
    slug = 'run-' + secrets.token_hex(8)
    metadata = {
        'id': f'{owner}/{slug}', 'title': slug,
        'code_file': 'main.py', 'language': 'python', 'kernel_type': 'script',
        'is_private': True, 'enable_internet': False,
        'enable_gpu': args.accelerator == 'NvidiaTeslaT4',
        'enable_tpu': args.accelerator == 'TpuV5E8',
        'dataset_sources': args.dataset, 'competition_sources': args.competition,
    }
    if args.accelerator != 'cpu':
        metadata['machine_shape'] = args.accelerator
    shutil.copyfile(args.script, stage / 'main.py')
    path.write_text(json.dumps(metadata, indent=2) + '\n')
    print(path)


def start(job, timeout):
    stage = job / 'stage'
    meta = json.loads((stage / 'kernel-metadata.json').read_text())
    if (meta.get('is_private') is not True or meta.get('enable_internet') is not False
            or 'id_no' in meta or meta.get('code_file') != 'main.py'
            or not re.fullmatch(r'[\w-]+/run-[0-9a-f]{16}', meta['id'])):
        raise SystemExit('Expected an unmodified private script job')
    # Even a lost response can mean that Kaggle accepted and started the run.
    try:
        (job / 'attempted').touch(exist_ok=False)
    except FileExistsError:
        raise SystemExit('Push already attempted. Reconcile on Kaggle before any new run.')
    reply = cli('push', '-p', str(stage), '--timeout', str(timeout), timeout=180)
    result = re.search(r'^Kernel version (\d+) successfully pushed\. +Please check progress at (\S+)$',
                       reply, re.MULTILINE)
    if not result or urlsplit(result[2]).path.rstrip('/').split('/')[-2:] != meta['id'].split('/'):
        raise SystemExit('Unconfirmed push. Check the kernel and version on Kaggle. Do not retry.')
    ref = f"{meta['id']}/{result[1]}"
    (job / 'ref').write_text(ref + '\n')
    print(ref)
    if 'could not be added' in reply:
        raise SystemExit('Version created with rejected inputs or tags. Inspect it before continuing.')


def watch(ref, deadline):
    if not re.fullmatch(r'[\w-]+/[\w-]+/[1-9]\d*', ref):
        raise SystemExit('Expected owner/slug/version')
    end = time.monotonic() + deadline
    while (remaining := end - time.monotonic()) > 0:
        output = cli('status', ref, timeout=min(60, remaining))
        match = re.search(r'^' + re.escape(ref) + r' has status "KernelWorkerStatus\.([A-Z_]+)"$',
                          output, re.MULTILINE)
        if not match:
            raise SystemExit('Unrecognized Kaggle status. Inspect the pinned version.')
        state = match[1]
        if state == 'COMPLETE':
            print(f'{ref} COMPLETE')
            return
        if state not in {'QUEUED', 'RUNNING', 'CANCEL_REQUESTED'}:
            raise SystemExit(f'{ref} {state}')
        time.sleep(max(0, min(300, end - time.monotonic())))
    raise SystemExit('Watch deadline reached. Remote state unchanged by watcher.')


def positive(value):
    if int(value) <= 0:
        raise argparse.ArgumentTypeError('Expected positive seconds')
    return int(value)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action', required=True)
    prep = commands.add_parser('prepare')
    prep.add_argument('job', type=Path)
    prep.add_argument('script', type=Path)
    prep.add_argument('--accelerator', required=True, choices=['cpu', 'NvidiaTeslaT4', 'TpuV5E8'])
    prep.add_argument('--dataset', action='append', default=[])
    prep.add_argument('--competition', action='append', default=[])
    push = commands.add_parser('start')
    push.add_argument('job', type=Path)
    push.add_argument('--timeout', type=positive, required=True)
    wait = commands.add_parser('watch')
    wait.add_argument('ref')
    wait.add_argument('--deadline', type=positive, required=True)
    args = parser.parse_args()
    try:
        if args.action == 'prepare':
            prepare(args)
        elif args.action == 'start':
            start(args.job, args.timeout)
        else:
            watch(args.ref, args.deadline)
    except subprocess.TimeoutExpired as exc:
        raise SystemExit(f'Kaggle CLI timed out during {args.action}. Check remote state.') from exc


if __name__ == '__main__':
    main()
