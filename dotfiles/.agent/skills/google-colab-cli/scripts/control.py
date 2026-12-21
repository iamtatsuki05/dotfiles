"""One OAuth2 Colab runtime per private job directory. Session state stays local."""

import argparse
import fcntl
import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
import time
from pathlib import Path


class Problem(Exception):
    pass


def require(ok, message):
    if not ok:
        raise Problem(message)


def digest(endpoint):
    return hashlib.sha256(endpoint.encode()).hexdigest()


def classify(text):
    if match := re.search(r'\bHTTP (4\d\d|5\d\d)\b', text):
        return 'http_' + match[1]
    if 'precondition failed' in text:
        return 'precondition'
    if 'timed out' in text.lower():
        return 'timeout'
    return 'unknown'


def gpu_info(text, expected, min_mib):
    lines = re.findall(r'^COLAB_GPU (.+),\s*(\d+)\s*$', text, re.MULTILINE)
    require(len(lines) == 1, 'GPU identity unconfirmed')
    model, memory = lines[0]
    match = r'\bRTX PRO 6000\b' if expected == 'G4' else rf'\b{expected}\b'
    require(
        re.search(match, model, re.IGNORECASE) and int(memory) >= min_mib,
        'actual GPU or VRAM differs from request; do not start work',
    )
    return int(memory)


def emit(**data):
    print(json.dumps(data, separators=(',', ':')), flush=True)


def command(folder, name, *args, code=None, timeout=90):
    # A connection failure can happen after dispatch. Never replay a job automatically.
    argv = [
        'colab',
        '--auth=oauth2',
        '--config',
        str(folder / 'sessions.json'),
        args[0],
        '-s',
        name,
        *args[1:],
    ]
    try:
        proc = subprocess.run(
            argv,
            check=False,
            input=code,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=dict(os.environ, COLAB_CLI_ASSIGN_RETRIES='0'),
        )
    except subprocess.TimeoutExpired:
        return 'timeout', ''
    if proc.returncode:
        return classify(proc.stdout + proc.stderr), ''
    return 'ok', proc.stdout


def check_assignment(client, session):
    live = client.list_assignments()
    matches = [a for a in live if a.endpoint == session.endpoint]
    require(len(matches) == 1, 'recorded runtime missing; check the account and Web sessions')
    return matches[0]


def bind_web(client, global_store, store, tag, gpu):
    from colab_cli.contents import ContentsClient
    from colab_cli.state import SessionState

    live = client.list_assignments()
    require(len(live) == 1, 'need one dedicated Web runtime; leave unrelated sessions alone')
    vm = live[0]
    require(vm.accelerator.value == gpu, 'assigned GPU differs from --gpu; inspect Web resources')
    require(
        all(s.endpoint != vm.endpoint for s in global_store.list().values()),
        'runtime already managed in the normal CLI store',
    )
    info = vm.runtime_proxy_info
    marker = ContentsClient(info).list_dir('/content/.colab-job-' + tag)
    require(
        marker.get('type') == 'file' and marker.get('content', '').strip() == tag,
        'Web marker did not match',
    )
    # google-colab-cli 0.8.1 lists Web runtimes but exec requires a local session name.
    store.add(
        SessionState(
            name=tag,
            endpoint=vm.endpoint,
            variant='GPU',
            accelerator=gpu,
            machine_shape=vm.machine_shape.name,
            url=info.url,
            token=info.token,
            token_expires_at=info.expires_at(),
        )
    )


GPU_PROBE = """import subprocess
print('COLAB_GPU', subprocess.check_output(
    ['nvidia-smi','--query-gpu=name,memory.total','--format=csv,noheader,nounits'],
    text=True).strip())
"""


def upload(folder, tag, client, session, local, remote):
    from colab_cli.contents import ContentsClient

    require(local.is_file(), 'expected local input file')
    require(
        re.fullmatch(r'/content/[\w./-]+', remote) and '..' not in Path(remote).parts,
        'use a path under /content',
    )
    require(not remote.endswith('.ipynb'), 'use paired Python files')
    # Write to an isolated staging directory. The final hard link cannot replace an existing file.
    staging = f'/content/colab-stage-{tag}-{secrets.token_hex(5)}'
    code = f'from pathlib import Path; Path({staging!r}).mkdir()'
    status, _ = command(folder, tag, 'exec', code=code)
    require(status == 'ok', 'cannot create staging directory')
    total = hashlib.sha256()
    count = 0
    with local.open('rb') as f, tempfile.TemporaryDirectory(dir=folder) as tmp:
        part = Path(tmp) / 'part'
        while block := f.read(32 * 1024**2):
            part.write_bytes(block)
            total.update(block)
            for attempt in range(3):
                info = check_assignment(client, session).runtime_proxy_info
                try:
                    ContentsClient(info).upload(str(part), f'{staging}/{count}')
                    break
                except Exception:
                    if attempt == 2:
                        raise
                    time.sleep(2**attempt)
            count += 1
    publish = f"""import hashlib, os, pathlib
staging = pathlib.Path({staging!r})
target = pathlib.Path({remote!r})
checksum = hashlib.sha256()
with (staging/'joined').open('xb') as joined:
    for i in range({count}):
        part = staging/str(i)
        data = part.read_bytes()
        checksum.update(data)
        joined.write(data)
        part.unlink()
if checksum.hexdigest() != {total.hexdigest()!r}:
    raise ValueError('transfer mismatch')
target.parent.mkdir(parents=True, exist_ok=True)
os.link(staging/'joined',target)
(staging/'joined').unlink()
staging.rmdir()
print('VERIFIED', checksum.hexdigest())
"""
    status, out = command(folder, tag, 'exec', '--timeout', '300', code=publish, timeout=360)
    require(
        status == 'ok' and f'VERIFIED {total.hexdigest()}' in out,
        'upload not confirmed; inspect destination before retrying',
    )
    emit(state='uploaded', chunks=count, sha256=total.hexdigest())


# The remote exit marker is atomic. Missing output is never success.
WORKER = """import os, pathlib, subprocess, sys
job = pathlib.Path.cwd()
try:
    rc = subprocess.run([sys.executable, *sys.argv[1:]], cwd='/content').returncode
except Exception:
    rc = 127
(job/'result.tmp').write_text(str(rc))
os.replace(job/'result.tmp', job/'exit')
"""


def job_path(tag):
    return f'/content/colab-job-{tag}'


def launch(folder, tag, argv):
    require(
        argv and re.fullmatch(r'/content/[\w./-]+\.py', argv[0]) and '..' not in Path(argv[0]).parts,
        'expected /content/path/to/script.py',
    )
    # Even if the connection breaks after launch, a second invocation must not start another copy.
    with (folder / 'started').open('x') as f:
        f.write(tag + '\n')
    code = f"""import pathlib, subprocess, sys
job = pathlib.Path({job_path(tag)!r})
job.mkdir(exist_ok=False)
with (job/'run.log').open('xb') as log:
    child = subprocess.Popen([sys.executable, '-c', {WORKER!r}, *{argv!r}], cwd=job,
                             stdin=subprocess.DEVNULL, stdout=log,
                             stderr=subprocess.STDOUT, start_new_session=True)
(job/'pid').write_text(str(child.pid))
print('COLAB_STARTED', child.pid)
"""
    status, output = command(folder, tag, 'exec', '--timeout', '60', code=code)
    require(
        status == 'ok' and re.search(r'^COLAB_STARTED \d+$', output, re.MULTILINE),
        'launch uncertain; inspect existing job, never resubmit automatically',
    )
    emit(state='started', path=job_path(tag))


def observe(client, session, tag):
    from colab_cli.client import ColabRequestError
    from colab_cli.contents import ContentsClient

    try:
        vm = check_assignment(client, session)
    except ColabRequestError:
        raise OSError('assignment check unavailable') from None
    files = ContentsClient(vm.runtime_proxy_info)
    root = job_path(tag)
    names = {x['name'] for x in files.list_dir(root)['content']}
    if 'exit' not in names:
        require('pid' in names, 'missing job markers')
        return None
    return int(files.list_dir(root + '/exit')['content'].strip())


def watch(folder, tag, read, interval, limit):
    require((folder / 'started').read_text().strip() == tag, 'unknown job')
    require(interval >= 60 and limit > 0, 'interval must be at least 60s and deadline positive')
    end = time.monotonic() + limit
    failures = 0
    while True:
        try:
            rc = read()
            failures = 0
        except Problem:
            raise
        except (OSError, ValueError, KeyError):
            failures += 1
            require(failures < 2, 'status unavailable twice; inspect the runtime')
        else:
            if rc is not None:
                (folder / 'exit').write_text(str(rc))
                emit(state='completed' if rc == 0 else 'failed', exit_code=rc)
                return 0 if rc == 0 else 1
        remaining = end - time.monotonic()
        require(remaining > 0, 'watch deadline reached; job may still be running')
        time.sleep(min(interval, remaining))


def allocate(args, folder, client, store, tag, pending):
    require(args.attempts >= 1, 'positive --attempts required')
    require(args.attempts == 1 or args.min_cu is not None, 'set a CU floor for retries')
    pending.touch(exist_ok=False)
    for attempt in range(1, args.attempts + 1):
        require(not (folder / 'cancel').exists(), 'allocation cancelled')
        if args.min_cu is not None:
            usage = client.get_consumption_user_info()
            require(usage.assignments_count == 0, 'account has an active assignment')
            require(usage.paid_compute_units_balance >= args.min_cu > 0, 'CU floor not met')
        require(
            not store.list() and not client.list_assignments(),
            'existing assignment; leave other jobs alone',
        )
        start = time.monotonic()
        status, _ = command(folder, tag, 'new', '--gpu', args.gpu, timeout=120)
        elapsed = round(time.monotonic() - start, 1)
        live = client.list_assignments()
        owned = store.get(tag)
        if status == 'ok' and owned and len(live) == 1 and live[0].endpoint == owned.endpoint:
            return True
        event = {
            'time_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
            'gpu': args.gpu,
            'status': status,
            'elapsed_s': elapsed,
            'attempt': attempt,
            'assignments': len(live),
            'cause': 'undetermined',
        }
        with (folder / 'allocation.jsonl').open('a') as log:
            print(json.dumps(event), file=log)
        if live or owned or status not in ('http_502', 'http_503', 'http_504') or attempt == args.attempts:
            emit(state='attention', **event)
            return False
        time.sleep(1800)


def operate(args, folder):
    tagfile, receipt = folder / 'name', folder / 'owner.json'
    if args.action == 'init':
        require(all(p.name == 'control.lock' for p in folder.iterdir()), 'use a fresh private directory')
        tag = secrets.token_hex(10)
        tagfile.write_text(tag + '\n')
        print(f'echo {tag} > /content/.colab-job-{tag}')
        return

    from colab_cli.common import state
    from colab_cli.state import StateStore

    tag = tagfile.read_text().strip()
    require(re.fullmatch('[a-f0-9]{20}', tag), 'invalid job tag')
    store = StateStore(str(folder / 'sessions.json'))
    client = state.client
    if args.action in ('new', 'attach'):
        require(not receipt.exists() and not store.list(), 'job already registered')
        if args.action == 'new':
            pending = folder / 'allocation.pending'
            require(not pending.exists(), 'previous request uncertain; reconcile manually before retrying')
            if not allocate(args, folder, client, store, tag, pending):
                return 1
        else:
            require(not (folder / 'allocation.pending').exists(), 'use a fresh job directory for Web')
            bind_web(client, state.store, store, tag, args.gpu)
        session = store.get(tag)
        receipt.write_text(
            json.dumps(
                {
                    'endpoint_hash': digest(session.endpoint),
                    'gpu': args.gpu,
                    'min_mib': args.min_mib,
                    'source': args.action,
                }
            )
        )

        if args.action == 'new':
            pending.unlink()
    owner = json.loads(receipt.read_text())
    session = store.get(tag)
    require(session and digest(session.endpoint) == owner['endpoint_hash'], 'ownership mismatch')
    if args.action == 'watch':
        return watch(folder, tag, lambda: observe(client, session, tag), args.interval, args.deadline)
    vm = check_assignment(client, session)
    if args.action == 'release':
        require(
            not (folder / 'started').exists() or (folder / 'exit').exists(),
            'job has no verified exit yet; check status first',
        )
        status, _ = command(folder, tag, 'stop', timeout=120)
        require(
            not any(a.endpoint == session.endpoint for a in client.list_assignments()),
            'release not confirmed; keep the state, do not allocate again',
        )
        if store.get(tag) is not None:
            store.remove(tag)
        emit(state='released', command=status)
        return

    require(vm.accelerator.value == owner['gpu'], 'unexpected assignment; check Web')
    if args.action in ('start', 'put'):
        require(not (folder / 'started').exists(), 'already submitted; use watch')
    status, out = command(folder, tag, 'exec', '--timeout', '60', code=GPU_PROBE)
    require(status == 'ok', f'GPU probe {status}; runtime may still be billed')
    memory = gpu_info(out, owner['gpu'], owner['min_mib'])
    if args.action == 'put':
        return upload(folder, tag, client, session, args.local, args.remote)
    if args.action == 'start':
        return launch(folder, tag, args.script)
    emit(state='verified', gpu=owner['gpu'], memory_mib=memory, source=owner['source'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    actions = parser.add_subparsers(dest='action', required=True)
    for label in ('init', 'new', 'attach', 'check', 'release'):
        cmd = actions.add_parser(label)
        if label in ('new', 'attach'):
            cmd.add_argument('--gpu', choices=['T4', 'L4', 'A100', 'H100', 'G4'], required=True)
            cmd.add_argument('--min-mib', type=int, required=True)
        if label == 'new':
            cmd.add_argument('--attempts', type=int, default=1)
            cmd.add_argument('--min-cu', type=float)
    put = actions.add_parser('put')
    put.add_argument('local', type=Path)
    put.add_argument('remote')
    start = actions.add_parser('start')
    start.add_argument('script', nargs=argparse.REMAINDER)
    wait = actions.add_parser('watch')
    wait.add_argument('--interval', type=int, default=900, help='local probe interval in seconds')
    wait.add_argument('--deadline', type=int, required=True, help='maximum duration to watch in seconds')
    args = parser.parse_args()
    os.umask(0o077)
    os.environ['COLAB_CLI_REQUEST_TIMEOUT'] = '60'
    directory = args.directory
    require(
        directory.is_dir()
        and not directory.is_symlink()
        and directory.stat().st_uid == os.getuid()
        and directory.stat().st_mode & 0o077 == 0,
        'use an owner-only directory outside repositories (mktemp -d)',
    )
    if hasattr(args, 'min_mib'):
        require(args.min_mib > 0, 'positive --min-mib required')
    require(not any(p.is_symlink() for p in directory.iterdir()), 'unexpected symlink in job state')
    with (directory / 'control.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return operate(args, directory.resolve())


def report_error(kind, exc, traceback):
    # Never expose signed URLs, tokens or raw responses carried by third-party exceptions.
    emit(state='attention', reason=str(exc) if isinstance(exc, Problem) else kind.__name__)


if __name__ == '__main__':
    sys.excepthook = report_error
    sys.exit(main())
