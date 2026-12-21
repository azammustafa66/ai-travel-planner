"""Smoke tests for a fresh checkout, before any API keys are configured."""

import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class TestSetup(unittest.TestCase):
    def test_backend_packages_import(self):
        from app import agents, api, graph, models, prompts, services, tools

        for package in (agents, api, graph, models, prompts, services, tools):
            if package.__file__ is None:
                self.fail(f'{package.__name__} has no package file')
            self.assertTrue(Path(package.__file__).is_relative_to(ROOT / 'app'))

    def test_local_files_stay_out_of_git(self):
        # Check the project rules in isolation from the developer's Git settings.
        with tempfile.TemporaryDirectory() as directory:
            subprocess.run(['git', 'init', '-q'], cwd=directory, check=True)
            rules = (ROOT / '.gitignore').read_text()
            Path(directory, '.gitignore').write_text(rules)
            local = [
                '.env',
                '.env.local',
                '.venv/bin/python',
                'data/trips.db',
                'data/trips.db-wal',
                'data/trips.db-shm',
            ]
            tracked = ['.env.example', 'uv.lock', 'data/.gitkeep']
            result = subprocess.run(
                ['git', '-c', 'core.excludesFile=/dev/null', 'check-ignore', '--stdin'],
                input='\n'.join(local + tracked) + '\n',
                cwd=directory,
                text=True,
                capture_output=True,
                check=True,
            )
            self.assertEqual(result.stdout.splitlines(), local)
