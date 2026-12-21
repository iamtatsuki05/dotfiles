"""Offline tests for the packaged Colab controller. No CLI, login or accelerator."""

import contextlib
import importlib.util
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

SKILL = Path(__file__).resolve().parents[1] / 'dotfiles/.agent/skills/google-colab-cli'
spec = importlib.util.spec_from_file_location('control', SKILL / 'scripts/control.py')
control = importlib.util.module_from_spec(spec)
spec.loader.exec_module(control)


class ControllerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.job = self.root / 'private'
        self.job.mkdir(mode=0o700)
        self.content = self.root / 'content'
        self.content.mkdir()
        self.store = {}
        self.client = Mock()
        self.remote = NS(
            endpoint='chosen',
            accelerator=NS(value='A100'),
            machine_shape=NS(name='HIGH_RAM'),
            runtime_proxy_info=NS(expires_at=lambda: None, url='fixture', token='fixture'),
        )
        self.live = [self.remote]
        self.client.list_assignments.side_effect = lambda: self.live
        self.normal = {}
        self.contents = Mock()
        self.contents.list_dir.side_effect = self.read
        self.contents.upload.side_effect = lambda src, dst: shutil.copyfile(src, self.local(dst))
        modules = {
            'colab_cli.client': NS(ColabRequestError=ConnectionError),
            'colab_cli.common': NS(state=NS(client=self.client, store=NS(list=self.normal.copy))),
            'colab_cli.contents': NS(ContentsClient=lambda _: self.contents),
            'colab_cli.state': NS(
                SessionState=NS,
                StateStore=lambda _: NS(
                    add=lambda s: self.store.update({s.name: s}),
                    get=self.store.get,
                    list=self.store.copy,
                    remove=self.store.pop,
                ),
            ),
        }
        stubs = patch.dict(sys.modules, modules)
        stubs.start()
        self.addCleanup(stubs.stop)
        self.command = patch.object(control, 'command', side_effect=self.execute)
        self.cli = self.command.start()
        self.addCleanup(self.command.stop)
        self.stdout = io.StringIO()
        self.invoke('init')
        self.tag = (self.job / 'name').read_text().strip()
        self.marker = self.content / ('.colab-job-' + self.tag)
        self.marker.write_text(self.tag)
        self.stdout.truncate(0)
        self.stdout.seek(0)

    def local(self, path):
        return self.content / Path(path).relative_to('/content')

    def read(self, path):
        p = self.local(path)
        if p.is_dir():
            return {'content': [{'name': f.name} for f in p.iterdir()]}
        return {'type': 'file', 'content': p.read_text()}

    def execute(self, folder, tag, op, *args, code=None, **kwargs):
        if op == 'stop':
            self.live.remove(self.remote)
            return 'ok', ''
        self.assertEqual(op, 'exec')
        if code == control.GPU_PROBE:
            return 'ok', 'COLAB_GPU NVIDIA A100-SXM4-80GB, 81920\n'
        p = subprocess.run(
            [sys.executable, '-c', code.replace('/content', str(self.content))],
            text=True,
            capture_output=True,
            timeout=8,
            check=False,
        )
        return ('ok' if not p.returncode else 'error'), p.stdout

    def invoke(self, *args):
        with (
            patch.object(sys, 'argv', ['control', str(self.job), *args]),
            contextlib.redirect_stdout(self.stdout),
        ):
            return control.main()

    def attach(self):
        self.invoke('attach', '--gpu', 'A100', '--min-mib', '79000')

    def test_web_upload_start_watch_and_targeted_release(self):
        self.attach()
        script = self.root / 'train.py'
        script.write_text("import sys;print(sys.argv[1]);open('result.json','w').write('42')")
        self.invoke('put', str(script), '/content/train.py')
        self.assertEqual((self.content / 'train.py').read_bytes(), script.read_bytes())
        self.invoke('start', '/content/train.py', 'hello world')
        with self.assertRaises(control.Problem):
            self.invoke('start', '/content/train.py')
        with self.assertRaises(control.Problem):
            self.invoke('release')
        child = int((self.local(control.job_path(self.tag)) / 'pid').read_text())
        self.assertGreater(child, 0)
        self.assertEqual(self.invoke('watch', '--deadline', '3'), 0)
        self.assertEqual((self.content / 'result.json').read_text(), '42')
        self.assertIn('hello world', (self.local(control.job_path(self.tag)) / 'run.log').read_text())
        self.live.append(NS(endpoint='unrelated'))
        self.invoke('release')
        self.assertEqual([s.endpoint for s in self.live], ['unrelated'])
        self.assertFalse(self.store)

    def test_ambiguous_runtime_and_marker(self):
        self.live.append(NS(endpoint='another'))
        with self.assertRaises(control.Problem):
            self.attach()
        self.live.pop()
        self.normal['managed'] = self.remote
        with self.assertRaises(control.Problem):
            self.attach()
        self.normal.clear()
        self.marker.write_text('another')
        with self.assertRaises(control.Problem):
            self.attach()
        self.assertFalse(self.store)
        self.cli.assert_not_called()

    def test_verify_exact_gpu_and_capacity(self):
        for actual, requested, minimum in [
            ('L4', 'G4', 22000),
            ('A100', 'H100', 79000),
            ('A100', 'A100', 79000),
        ]:
            with self.assertRaises(control.Problem):
                control.gpu_info(f'COLAB_GPU NVIDIA {actual}, 40960', requested, minimum)
        self.assertEqual(
            control.gpu_info('COLAB_GPU NVIDIA RTX PRO 6000 Blackwell, 97887', 'G4', 95000), 97887
        )

    def test_uncertain_allocation_not_replayed(self):
        self.live.clear()
        self.cli.side_effect = None
        self.cli.return_value = ('http_503', '')
        self.assertEqual(self.invoke('new', '--gpu', 'H100', '--min-mib', '79000'), 1)
        with self.assertRaises(control.Problem):
            self.invoke('new', '--gpu', 'H100', '--min-mib', '79000')
        self.cli.assert_called_once()
        self.assertEqual(json.loads(self.stdout.getvalue())['cause'], 'undetermined')
        self.assertEqual(control.classify('Backend returned HTTP 503 while allocating'), 'http_503')

    def test_quiet_retry_requires_empty_list_and_floor(self):
        self.live.clear()
        self.client.get_consumption_user_info.return_value = NS(
            assignments_count=0, paid_compute_units_balance=90
        )
        self.cli.side_effect = [('http_503', ''), ('http_503', '')]
        with patch.object(control.time, 'sleep') as sleep:
            rc = self.invoke(
                'new', '--gpu', 'H100', '--min-mib', '79000', '--attempts', '2', '--min-cu', '40'
            )
        self.assertEqual(rc, 1)
        sleep.assert_called_once_with(1800)
        self.assertEqual(self.cli.call_count, 2)
        self.assertEqual(json.loads(self.stdout.getvalue())['attempt'], 2)
        self.assertEqual(len((self.job / 'allocation.jsonl').read_text().splitlines()), 2)

    def test_uncertain_assignment_and_low_balance(self):
        self.live.clear()
        self.client.get_consumption_user_info.return_value = NS(
            assignments_count=0, paid_compute_units_balance=2
        )
        with self.assertRaises(control.Problem):
            self.invoke('new', '--gpu', 'L4', '--min-mib', '22000', '--attempts', '2', '--min-cu', '10')
        self.cli.assert_not_called()

    def test_server_side_success_prevents_retry(self):
        self.live.clear()
        self.client.get_consumption_user_info.return_value = NS(
            assignments_count=0, paid_compute_units_balance=90
        )

        def late(*args, **kwargs):
            self.live.append(self.remote)
            return 'http_503', ''

        self.cli.side_effect = late
        with patch.object(control.time, 'sleep') as sleep:
            rc = self.invoke(
                'new', '--gpu', 'A100', '--min-mib', '39000', '--attempts', '2', '--min-cu', '40'
            )
        self.assertEqual(rc, 1)
        self.cli.assert_called_once()
        sleep.assert_not_called()

    def test_failed_launch_is_not_repeated(self):
        self.attach()
        self.cli.side_effect = [('ok', 'COLAB_GPU NVIDIA A100, 81920'), ('timeout', '')]
        with self.assertRaises(control.Problem):
            self.invoke('start', '/content/train.py')
        with self.assertRaises(control.Problem):
            self.invoke('start', '/content/train.py')
        self.assertEqual(self.cli.call_count, 3)

    def test_foreign_endpoint_not_released(self):
        self.attach()
        self.store[self.tag].endpoint = 'another'
        with self.assertRaises(control.Problem):
            self.invoke('release')
        self.assertEqual(self.cli.call_count, 1)

    def test_no_overwrite(self):
        self.attach()
        p = self.content / 'data'
        p.write_bytes(b'original')
        with self.assertRaises(control.Problem):
            self.invoke('put', str(self.marker), '/content/data')
        self.assertEqual(p.read_bytes(), b'original')

    def test_quiet_local_monitor_and_failure(self):
        (self.job / 'started').write_text(self.tag)
        with patch.object(control.time, 'sleep') as sleep, contextlib.redirect_stdout(self.stdout):
            rc = control.watch(
                self.job, self.tag, Mock(side_effect=[None, TimeoutError(), None, 2]), 900, 3600
            )
        self.assertEqual(rc, 1)
        self.assertEqual(sleep.call_count, 3)
        self.assertEqual(json.loads(self.stdout.getvalue()), {'state': 'failed', 'exit_code': 2})

    def test_watch_timeout_is_not_completion(self):
        (self.job / 'started').write_text(self.tag)
        with (
            patch.object(control.time, 'monotonic', side_effect=[0, 2]),
            self.assertRaises(control.Problem),
        ):
            control.watch(self.job, self.tag, lambda: None, 900, 1)
        self.assertFalse((self.job / 'exit').exists())
        self.cli.assert_not_called()


if __name__ == '__main__':
    unittest.main()
