"""Verify opt-in usage-aware account selection and warm-up without real credentials."""

import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import agent_account_usage as usage

NOW = 1_800_000_000.0
HOUR = 3600


def window(minutes, used, resets):
    return {"minutes": minutes, "used": used, "resets": resets}


class UsageTest(unittest.TestCase):
    def setUp(self):
        sandbox = tempfile.TemporaryDirectory()
        self.addCleanup(sandbox.cleanup)
        self.root = Path(sandbox.name)
        environment = patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.root)})
        environment.start()
        self.addCleanup(environment.stop)
        for tool, names in (("claude", ("a", "b", "c")), ("codex", ("a", "b")), ("agy", ("a", "b"))):
            for name in names:
                root = self.root / f"{tool}-account" / "accounts" / name
                (root / "home").mkdir(parents=True)
                (root / ("login-profiles.json" if tool == "claude" else "identity")).write_text("{}")

    def write_config(self, text):
        path = self.root / "agent-account-usage" / "config.toml"
        path.parent.mkdir(exist_ok=True)
        path.write_text(text)

    def data(self, usage_by_name=None, sessions=(), warmups=None):
        return {"usage": {name: {"fetched": NOW, "windows": windows}
                          for name, windows in (usage_by_name or {}).items()},
                "sessions": list(sessions), "warmups": warmups or {}}


class ConfigTest(UsageTest):
    def test_missing_config_or_section_disables_the_feature(self):
        self.assertIsNone(usage.load_config("claude"))
        self.write_config('[codex]\nprofiles = ["a"]\n')
        self.assertIsNone(usage.load_config("claude"))
        self.assertEqual(usage.load_config("codex"), {"profiles": ["a"], "auto_select": False, "warmup": False})

    def test_invalid_config_fails_fast(self):
        for text, message in (
            ('[claude]\nprofiles = ["a"]\nthreshold = 80\n', "unknown keys"),
            ('[claude]\nprofiles = []\n', "non-empty"),
            ('[claude]\nprofiles = ["a", "a"]\n', "distinct"),
            ('[claude]\nprofiles = ["missing"]\n', "not registered"),
            ('[claude]\nprofiles = ["a"]\nwarmup = "yes"\n', "true or false"),
            ('[gemini]\nprofiles = ["a"]\n', "unknown sections"),
        ):
            self.write_config(text)
            with self.assertRaisesRegex(ValueError, message):
                usage.load_config("claude")


class ChooseTest(UsageTest):
    profiles = ["a", "b", "c"]

    def choose(self, data, arguments=(), cwd="/repo"):
        return usage.choose("claude", self.profiles, data, cwd, list(arguments), NOW)

    def test_spends_the_weekly_quota_that_resets_first(self):
        data = self.data({
            "a": [window(300, 10, NOW + HOUR), window(10080, 20, NOW + 72 * HOUR)],
            "b": [window(300, 50, NOW + 2 * HOUR), window(10080, 80, NOW + 24 * HOUR)],
            "c": [window(300, 0, None), window(10080, 0, None)],
        })
        self.assertEqual(self.choose(data), ("b", "earliest reset with quota left"))

    def test_measured_usage_ranks_before_local_estimates(self):
        data = self.data({"a": [window(10080, 10, NOW + 100 * HOUR)]}, sessions=[
            {"profile": "b", "cwd": "/other", "pid": 1, "started": NOW - 4 * HOUR, "seen": NOW - 2 * HOUR}])
        self.assertEqual(usage.local_window(data, "b", NOW)["resets"], NOW + HOUR)
        self.assertEqual(self.choose(data)[0], "a")

    def test_skips_profiles_at_the_limit_until_their_window_resets(self):
        data = self.data({
            "a": [window(300, 95, NOW + HOUR), window(10080, 20, NOW + 24 * HOUR)],
            "b": [window(300, 10, NOW + HOUR), window(10080, 90, NOW + 48 * HOUR)],
            "c": [window(300, 0, None), window(10080, 0, None)],
        })
        self.assertEqual(self.choose(data)[0], "c")
        data["usage"]["a"]["windows"][0]["resets"] = NOW - 1
        self.assertEqual(self.choose(data)[0], "a")

    def test_all_profiles_at_the_limit_use_the_one_that_resets_first(self):
        data = self.data({
            "a": [window(300, 100, NOW + 3 * HOUR)],
            "b": [window(300, 100, NOW + HOUR)],
            "c": [window(300, 50, NOW + HOUR), window(10080, 99, NOW + 24 * HOUR)],
        })
        name, reason = self.choose(data)
        self.assertEqual(name, "b")
        self.assertIn("resets first", reason)

    def test_keeps_a_recent_profile_in_the_same_directory_for_prompt_cache(self):
        data = self.data({
            "a": [window(10080, 10, NOW + 24 * HOUR)],
            "c": [window(10080, 10, NOW + 100 * HOUR)],
        }, sessions=[
            {"profile": "c", "cwd": "/repo", "pid": 1, "started": NOW - 2 * HOUR, "seen": NOW - 600},
            {"profile": "a", "cwd": "/other", "pid": 2, "started": NOW - 60, "seen": NOW - 60},
        ])
        self.assertEqual(self.choose(data), ("c", "prompt cache in this directory"))
        self.assertEqual(self.choose(data, cwd="/elsewhere")[0], "a")
        data["sessions"][0]["seen"] = NOW - usage.CACHE_AFFINITY_SECONDS
        self.assertEqual(self.choose(data)[0], "a")

    def test_cache_affinity_yields_to_the_limit(self):
        data = self.data({"c": [window(300, 92, NOW + HOUR)]}, sessions=[
            {"profile": "c", "cwd": "/repo", "pid": 1, "started": NOW - 60, "seen": NOW}])
        self.assertNotEqual(self.choose(data)[0], "c")

    def test_resume_returns_to_the_profile_that_ran_the_session(self):
        history = self.root / "claude-account" / "accounts" / "c" / "history.jsonl"
        history.write_text(json.dumps({"timestamp": 5, "project": "/repo", "sessionId": "s-1"}) + "\n")
        data = self.data({"a": [window(10080, 10, NOW + HOUR)]})
        for arguments in (["--resume", "s-1"], ["--resume=s-1"], ["-r", "s-1", "-p", "x"]):
            self.assertEqual(self.choose(data, arguments), ("c", "resumed session"))
        data["sessions"].append({"profile": "b", "cwd": "/repo", "pid": 1, "started": 0, "seen": NOW - 9 * HOUR})
        self.assertEqual(self.choose(data, ["--continue"])[0], "b")
        self.assertEqual(self.choose(data)[0], "a")

    def test_resume_detection_per_tool(self):
        data = self.data(sessions=[{"profile": "b", "cwd": "/repo", "pid": 1, "started": 0, "seen": 0}])
        resumed = lambda tool, arguments: usage.resumed_profile(tool, data, ["a", "b"], "/repo", arguments)
        self.assertEqual(resumed("codex", ["resume", "--last"]), "b")
        self.assertEqual(resumed("codex", ["-m", "resume", "exec", "resume", "--last"]), "b")
        self.assertIsNone(resumed("codex", ["exec", "explain resume"]))
        self.assertIsNone(resumed("codex", ["-m", "resume", "exec", "x"]))
        self.assertEqual(resumed("agy", ["--conversation", "x"]), "b")

    def test_codex_resume_by_id_uses_the_profile_that_stores_the_session(self):
        sessions = self.root / "codex-account" / "accounts" / "a" / "home" / "sessions" / "2026" / "12" / "08"
        sessions.mkdir(parents=True)
        (sessions / "rollout-2026-12-08T10-00-00-019a-session-1.jsonl").write_text("{}")
        data = self.data(sessions=[{"profile": "b", "cwd": "/repo", "pid": 1, "started": 0, "seen": NOW}])
        self.assertEqual(usage.resumed_profile("codex", data, ["a", "b"], "/elsewhere",
                                               ["-c", "x=1", "resume", "019a-session-1", "go"]), "a")
        self.assertEqual(usage.resumed_profile("codex", data, ["a", "b"], "/repo", ["resume", "unknown"]), "b")

    def test_claude_history_ignores_broken_lines(self):
        history = self.root / "claude-account" / "accounts" / "a" / "history.jsonl"
        history.write_text('{"sessionId":"s-2", broken\n' + json.dumps({"timestamp": 1, "sessionId": "s-2"}) + "\n")
        self.assertEqual(usage.resumed_profile("claude", self.data(), ["a", "b"], "/repo", ["-r", "s-2"]), "a")


class WindowTest(UsageTest):
    def test_local_window_follows_chained_five_hour_windows(self):
        sessions = [{"profile": "a", "cwd": "/", "pid": 1, "started": NOW - t * HOUR, "seen": 0}
                    for t in (10, 6.5, 2)]
        data = self.data(sessions=sessions)
        self.assertEqual(usage.local_window(data, "a", NOW)["resets"], NOW + 3 * HOUR)
        self.assertIsNone(usage.local_window(data, "a", NOW + 3 * HOUR)["resets"])
        data["warmups"]["b"] = {"at": NOW - HOUR, "status": 0}
        self.assertEqual(usage.local_window(data, "b", NOW)["resets"], NOW + 4 * HOUR)
        data["warmups"]["b"]["status"] = 1
        self.assertIsNone(usage.local_window(data, "b", NOW)["resets"])

    def test_cached_idle_windows_stay_idle_until_they_expire(self):
        fetched = NOW - 280
        data = {"usage": {"a": {"fetched": fetched, "windows": [window(300, 0, fetched + 300 * 60)]}},
                "sessions": [], "warmups": {}}
        [cached] = usage.windows_for("codex", data, "a", NOW)
        self.assertFalse(usage.is_started(cached, NOW))
        self.assertTrue(usage.needs_warmup("codex", data, "a", NOW))
        data["usage"]["a"]["windows"][0]["resets"] = fetched + 200 * 60
        self.assertTrue(usage.is_started(usage.windows_for("codex", data, "a", NOW)[0], NOW))
        self.assertFalse(usage.is_started(window(300, 10, NOW - 1), NOW))

    def test_warmup_targets_profiles_without_a_running_window(self):
        data = self.data({
            "a": [window(300, 0, None), window(10080, 30, NOW + 24 * HOUR)],
            "b": [window(300, 5, NOW + HOUR), window(10080, 30, NOW + 24 * HOUR)],
            "c": [window(300, 0, NOW + 300 * 60), window(10080, 100, NOW + 24 * HOUR)],
        })
        self.assertTrue(usage.needs_warmup("claude", data, "a", NOW))
        self.assertFalse(usage.needs_warmup("claude", data, "b", NOW))
        self.assertFalse(usage.needs_warmup("claude", data, "c", NOW))
        data["warmups"]["a"] = {"at": NOW - 600, "status": 0}
        self.assertFalse(usage.needs_warmup("claude", data, "a", NOW))
        self.assertTrue(usage.needs_warmup("agy", self.data(), "a", NOW))


class FetchTest(UsageTest):
    def keychain(self, expires):
        secret = json.dumps({"claudeAiOauth": {"accessToken": "token-fixture", "expiresAt": expires * 1000}})
        return subprocess.CompletedProcess([], 0, stdout=secret, stderr="")

    def test_claude_reads_windows_with_the_profile_keychain_item(self):
        body = {"five_hour": {"utilization": 79.0, "resets_at": "2027-01-15T08:00:00+00:00"},
                "seven_day": {"utilization": 0.0, "resets_at": None}, "seven_day_opus": None}
        with patch.object(usage.subprocess, "run", return_value=self.keychain(NOW * 2)) as run, \
                patch.object(usage.OPENER, "open") as urlopen:
            urlopen.return_value.__enter__.return_value = io.BytesIO(json.dumps(body).encode())
            windows = usage.fetch_claude("a")
        service = run.call_args.args[0][run.call_args.args[0].index("-s") + 1]
        self.assertRegex(service, r"^Claude Code-credentials-[0-9a-f]{8}$")
        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, usage.CLAUDE_USAGE_URL)
        self.assertEqual(request.get_header("Authorization"), "Bearer token-fixture")
        self.assertEqual(windows, [window(300, 79.0, NOW), window(10080, 0.0, None)])

    def test_claude_expired_token_is_not_sent(self):
        with patch.object(usage.subprocess, "run", return_value=self.keychain(1)), \
                patch.object(usage.OPENER, "open") as urlopen:
            with self.assertRaisesRegex(usage.UsageError, "expired"):
                usage.fetch_claude("a")
        urlopen.assert_not_called()

    def test_codex_reads_primary_and_secondary_windows(self):
        result = {"rateLimits": {"primary": {"usedPercent": 98, "windowDurationMins": 10080, "resetsAt": 5},
                                 "secondary": None}}
        with patch("codex_account_provider.rate_limits", return_value=result):
            self.assertEqual(usage.fetch_codex("a"), [window(10080, 98.0, 5)])

    def test_claude_refuses_redirects_that_would_forward_the_token(self):
        handler = usage._NoRedirect()
        self.assertIsNone(handler.redirect_request(None, None, 302, "Found", {}, "https://example.test"))

    def test_refresh_reuses_fresh_readings_and_records_errors(self):
        calls = []

        def fetch(name):
            calls.append(name)
            if name == "b":
                raise usage.UsageError("no keychain login")
            if name == "c":
                raise AttributeError("unexpected body")
            return [window(300, 1, None)]

        with patch.dict(usage.FETCHERS, {"claude": fetch}):
            usage.refresh_usage("claude", ["a", "b", "c"], now=NOW)
            usage.refresh_usage("claude", ["a", "b", "c"], now=NOW + 10)
        self.assertEqual(sorted(calls), ["a", "b", "c"])
        with usage.state("claude") as data:
            self.assertEqual(data["usage"]["b"], {"fetched": NOW, "error": "no keychain login"})
            self.assertEqual(usage.windows_for("claude", data, "b", NOW)[0]["estimated"], True)
        mode = (self.root / "claude-account" / "usage-state.json").stat().st_mode & 0o777
        self.assertEqual(mode, 0o600)


class CommandTest(UsageTest):
    def test_select_is_silent_without_auto_select(self):
        self.write_config('[claude]\nprofiles = ["a"]\nwarmup = true\n')
        self.assertIsNone(usage.select("claude", [], 1))

    def test_select_records_the_launch_for_later_affinity(self):
        self.write_config('[agy]\nprofiles = ["a", "b"]\nauto_select = true\n')
        with patch.object(usage, "live_pids", return_value=set()), patch("sys.stderr", new=io.StringIO()) as err:
            first = usage.select("agy", [], 111, cwd="/repo", now=NOW)
            second = usage.select("agy", [], 222, cwd="/repo", now=NOW + 60)
            usage.select("agy", ["--version"], 333, cwd="/repo", now=NOW + 60)
        self.assertEqual((first, second), ("a", "a"))
        self.assertIn("agy-account: using a (prompt cache in this directory", err.getvalue())
        with usage.state("agy") as data:
            self.assertEqual([s["pid"] for s in data["sessions"]], [111, 222])
        usage.touch("agy", 111, now=NOW + 2 * HOUR)
        with usage.state("agy") as data:
            self.assertEqual([s["seen"] for s in data["sessions"]], [NOW + 2 * HOUR, NOW + 60])

    def test_live_sessions_stay_warm_and_dead_ones_age_out(self):
        data = self.data(sessions=[
            {"profile": "a", "cwd": "/", "pid": 1, "started": 0, "seen": NOW - 2 * HOUR},
            {"profile": "a", "cwd": "/", "pid": 2, "started": 0, "seen": NOW - 2 * usage.SESSION_RETENTION_SECONDS},
        ])
        ps = subprocess.CompletedProcess([], 0, stdout="    1 python3 /x/agent_accounts.py codex run-default\n")
        with patch.object(usage.subprocess, "run", return_value=ps):
            self.assertEqual(usage.update_sessions("codex", data, NOW), {1})
        self.assertEqual([(s["pid"], s["seen"]) for s in data["sessions"]], [(1, NOW)])

    def test_warmup_runs_idle_profiles_and_forgets_their_cached_usage(self):
        self.write_config('[claude]\nprofiles = ["a", "b"]\nwarmup = true\n')
        with usage.state("claude") as data:
            data["usage"] = {"a": {"fetched": NOW * 2, "windows": [window(300, 0, None)]},
                             "b": {"fetched": NOW * 2, "windows": [window(300, 50, NOW * 2 + HOUR)]}}
        with patch.object(usage, "live_pids", return_value=set()), \
                patch.object(usage, "run_warmup", return_value=(0, "")) as run, \
                patch("sys.stdout", new=io.StringIO()) as out:
            self.assertEqual(usage.warmup("claude", usage.load_config("claude"), now=NOW * 2), ["a"])
            with usage.file_lock(self.root / "claude-account" / "warmup.lock"):
                self.assertIsNone(usage.warmup("claude", usage.load_config("claude"), now=NOW * 2))
        command, workdir = run.call_args.args
        self.assertEqual(command[2:5], ["a", "-p", usage.WARMUP_PROMPT])
        self.assertIn("--no-session-persistence", command)
        self.assertEqual(workdir, self.root / "agent-account-usage" / "warmup")
        self.assertIn("warmed up a: ok", out.getvalue())
        with usage.state("claude") as data:
            self.assertNotIn("a", data["usage"])
            self.assertEqual(data["warmups"]["a"]["status"], 0)

    def test_warmup_commands_use_each_account_runner(self):
        self.assertIn("claude_account.sh", usage.warmup_command("claude", "a")[1])
        codex = usage.warmup_command("codex", "a")
        self.assertEqual(codex[2:6], ["codex", "a", "exec", "--skip-git-repo-check"])
        self.assertIn("--ephemeral", codex)
        self.assertEqual(usage.warmup_command("agy", "a")[2:5], ["agy", "a", "-p"])

    def test_tick_is_a_no_op_without_warmup(self):
        self.assertEqual(usage.tick(), 0)
        self.write_config('[codex]\nprofiles = ["a"]\nauto_select = true\n')
        with patch.object(usage, "warmup") as warmup:
            self.assertEqual(usage.tick(), 0)
        warmup.assert_not_called()
        self.assertEqual(sorted(path.name for path in (self.root / "agent-account-usage").iterdir()), ["config.toml"])

    def test_warmup_timeout_stops_the_whole_process_group(self):
        script = "import subprocess, sys, time; subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)']); time.sleep(30)"
        marker = self.root / "child.pid"
        command = [sys.executable, "-c", script.replace(
            "subprocess.Popen(", f"open({str(marker)!r}, 'w').write(str(subprocess.Popen(").replace(
            "time.sleep(30)']); time", "time.sleep(30)']).pid)); time")]
        with patch.object(usage, "WARMUP_TIMEOUT_SECONDS", 1):
            self.assertEqual(usage.run_warmup(command, self.root), ("timeout", ""))
        grandchild = int(marker.read_text())
        for _ in range(50):
            try:
                os.kill(grandchild, 0)
            except ProcessLookupError:
                break
            __import__("time").sleep(0.1)
        else:
            self.fail("warm-up grandchild survived the timeout")

    def test_cli_rejects_unknown_commands(self):
        with patch("sys.stderr", new=io.StringIO()):
            self.assertEqual(usage.main(["claude", "select", "--pid", "1"]), 2)
            self.assertEqual(usage.main(["pi", "usage"]), 2)
        with self.assertRaisesRegex(ValueError, "usage tracking is off"):
            usage.main(["codex", "warmup"])


if __name__ == "__main__":
    unittest.main()
