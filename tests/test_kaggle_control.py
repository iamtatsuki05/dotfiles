"""Exercise the Kaggle job lifecycle without network access or credentials."""

import argparse
import contextlib
import importlib.util
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SKILL = Path(__file__).resolve().parents[1] / 'dotfiles/.agent/skills/kaggle-cli'
spec = importlib.util.spec_from_file_location('control', SKILL / 'scripts/control.py')
control = importlib.util.module_from_spec(spec)
spec.loader.exec_module(control)


class KaggleTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.job = root / 'job'
        self.meta = self.job / 'stage/kernel-metadata.json'
        self.script = root / 'train.py'
        self.script.write_text('print(42)\n')
        (root / '.env').write_text('private')
        mock = patch.object(control.subprocess, 'run')
        self.run = mock.start()
        self.addCleanup(mock.stop)
        self.output = io.StringIO()
        self.enterContext(contextlib.redirect_stdout(self.output))

    def prepare(self, accelerator='NvidiaTeslaT4'):
        def init(cmd, **kwargs):
            self.assertEqual(cmd, ['kaggle', 'kernels', 'init', '-p', str(self.meta.parent)])
            self.meta.write_text('{"id":"owner/INSERT_KERNEL_SLUG_HERE","enable_internet":"true"}')
            return subprocess.CompletedProcess(cmd, 0, '')

        self.run.side_effect = init
        control.prepare(argparse.Namespace(job=self.job, script=self.script, accelerator=accelerator,
                                           dataset=['team/data'], competition=['contest']))
        self.run.side_effect = None
        self.run.reset_mock()
        return json.loads(self.meta.read_text())

    def test_stage_and_start(self):
        meta = self.prepare()
        self.assertEqual({f.name for f in self.meta.parent.iterdir()}, {'main.py', self.meta.name})
        self.assertEqual((self.meta.parent / 'main.py').read_text(), self.script.read_text())
        self.assertIs(meta['is_private'], True)
        self.assertIs(meta['enable_internet'], False)
        self.assertTrue(meta['enable_gpu'])
        self.assertFalse(meta['enable_tpu'])
        self.assertEqual(meta['machine_shape'], 'NvidiaTeslaT4')
        self.assertEqual(meta['dataset_sources'], ['team/data'])
        self.assertEqual(meta['competition_sources'], ['contest'])
        reply = f"Kernel version 3 successfully pushed.  Please check progress at https://www.kaggle.com/code/{meta['id']}"
        self.run.return_value = subprocess.CompletedProcess([], 0, reply)
        control.start(self.job, 7200)
        self.assertEqual(self.run.call_args.args[0],
                         ['kaggle', 'kernels', 'push', '-p', str(self.meta.parent), '--timeout', '7200'])
        self.assertEqual((self.job / 'ref').read_text().strip(), meta['id'] + '/3')

    def test_no_retry_after_lost_response(self):
        self.prepare('cpu')
        self.run.side_effect = subprocess.TimeoutExpired('push', 180)
        with self.assertRaises(subprocess.TimeoutExpired):
            control.start(self.job, 90)
        with self.assertRaisesRegex(SystemExit, 'already attempted'):
            control.start(self.job, 90)
        self.run.assert_called_once()
        self.assertFalse((self.job / 'ref').exists())

    def test_public_metadata_rejected(self):
        meta = self.prepare('TpuV5E8')
        self.assertTrue(meta['enable_tpu'])
        self.meta.write_text(json.dumps(dict(meta, is_private=False)))
        with self.assertRaises(SystemExit):
            control.start(self.job, 300)
        self.run.assert_not_called()

    def test_unconfirmed_push(self):
        self.prepare()
        self.run.return_value = subprocess.CompletedProcess([], 0, 'Kernel version successfully pushed.')
        with self.assertRaisesRegex(SystemExit, 'Unconfirmed'):
            control.start(self.job, 300)
        self.assertFalse((self.job / 'ref').exists())

    @patch.object(control.time, 'sleep')
    def test_quiet_wait(self, sleep):
        ref = 'owner/train/3'
        self.run.side_effect = [
            subprocess.CompletedProcess([], 0, f'{ref} has status "KernelWorkerStatus.{state}"')
            for state in ['QUEUED', 'RUNNING', 'COMPLETE']
        ]
        control.watch(ref, 1000)
        self.assertEqual(sleep.call_count, 2)
        for call in self.run.call_args_list:
            self.assertEqual(call.args[0], ['kaggle', 'kernels', 'status', ref])
        self.assertEqual(self.output.getvalue(), ref + ' COMPLETE\n')

    def test_reject_latest_and_stop_on_failure(self):
        with self.assertRaises(SystemExit):
            control.watch('owner/train', 10)
        self.run.assert_not_called()
        self.run.return_value = subprocess.CompletedProcess(
            [], 0, 'owner/train/3 has status "KernelWorkerStatus.ERROR"\nFailure message: sensitive')
        with self.assertRaisesRegex(SystemExit, '^owner/train/3 ERROR$'):
            control.watch('owner/train/3', 10)

    @patch.object(control.time, 'monotonic', side_effect=[0, 1, 2, 11])
    @patch.object(control.time, 'sleep')
    def test_deadline_only_stops_watcher(self, sleep, clock):
        self.run.return_value = subprocess.CompletedProcess(
            [], 0, 'owner/train/3 has status "KernelWorkerStatus.RUNNING"')
        with self.assertRaisesRegex(SystemExit, 'deadline'):
            control.watch('owner/train/3', 10)
        sleep.assert_called_once_with(8)
        self.run.assert_called_once()


if __name__ == '__main__':
    unittest.main()
