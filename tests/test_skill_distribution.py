#!/usr/bin/env python3
import json
from pathlib import Path
import subprocess
import tempfile
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILLS = Path('dotfiles/.agent/skills')


def managed_directories():
    paths = subprocess.check_output(
        ['git', '-C', str(ROOT), 'ls-files', '--cached', '--others',
         '--exclude-standard', '--', str(SKILLS / '**/SKILL.md')], text=True
    ).splitlines()
    return {Path(path).relative_to(SKILLS).parent.as_posix() for path in paths
            if (ROOT / path).is_file()
            and not any(part.startswith('.') for part in Path(path).relative_to(SKILLS).parts)
            and Path(path).relative_to(SKILLS).parts[0] != 'synced'}


class SkillDistributionTest(unittest.TestCase):
    def test_writing_plugins_are_self_contained(self):
        expected = {
            'japanese-writing': {
                'ai-style-review-ja', 'ai-text-score', 'cognitive-rhythm-writing',
                'core-message-writing', 'japanese-tech-writing', 'natural-japanese',
                'nihongo', 'shaping-japanese-longform', 'yomiyasu',
            },
            'english-writing': {
                'ai-text-score', 'article-writing', 'core-message-writing', 'documentation',
                'email-drafter', 'humanizer', 'no-ai-slop', 'process-business-writing', 'proofreader',
            },
        }
        with tempfile.TemporaryDirectory() as tmp:
            market = Path(tmp) / 'writing market'
            command = ['bash', str(ROOT / 'scripts/build_japanese_writing_plugin.sh'), str(market)]
            subprocess.run(command, check=True)
            for catalog, manifest in [('.agents/plugins', '.codex-plugin'),
                                      ('.claude-plugin', '.claude-plugin')]:
                catalog_data = json.loads((market / catalog / 'marketplace.json').read_text())
                self.assertEqual(catalog_data['name'], 'dotfiles-writing')
                entries = catalog_data['plugins']
                self.assertCountEqual([e['name'] for e in entries], expected.keys())
                for entry in entries:
                    names = expected[entry['name']]
                    plugin = market / entry['source']
                    config = json.loads((plugin / manifest / 'plugin.json').read_text())
                    self.assertEqual(config['name'], entry['name'])
                    skills = plugin / config['skills']
                    router = (skills / entry['name'] / 'SKILL.md').read_text()
                    for name in names:
                        self.assertIn(f'`{name}`', router)
                    self.assertEqual({p.parent.name for p in skills.glob('*/SKILL.md')},
                                     names | {entry['name']})
                    self.assertFalse(any(p.is_symlink() for p in plugin.rglob('*')))
            self.assertNotEqual(subprocess.run(command, capture_output=True).returncode, 0)

    def test_antigravity_declares_all_managed_nested_skills(self):
        config = json.loads((ROOT / 'dotfiles/.agent/apps/antigravity-cli/plugins/dotfiles-agent/plugin.json').read_text())
        expected = {'./skills/' + path for path in managed_directories() if '/' in path}
        actual = config.get('skills', [])
        self.assertEqual(set(actual), expected)
        self.assertEqual(len(actual), len(set(actual)))

    def test_grok_explicit_paths_preserve_bundled_docx(self):
        config = tomllib.loads((ROOT / 'dotfiles/.agent/apps/grok/config.toml').read_text())
        # Explicit user paths override bundled skills; keep Grok's native docx.
        expected = {'~/.grok/dotfiles-skills/' + path for path in managed_directories()
                    if path != 'productivity/docx'}
        actual = config.get('skills', {}).get('paths', [])
        self.assertEqual(set(actual), expected)
        self.assertEqual(len(actual), len(set(actual)))
        self.assertNotIn('ignore', config.get('skills', {}))


if __name__ == '__main__':
    unittest.main()
