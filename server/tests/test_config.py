"""Exercise settings with fake keys, isolated from local credentials."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import config


class TestSettings(unittest.TestCase):
    def setUp(self):
        self.keys = {
            'GEMINI_API_KEY': 'fake-gemini',
            'FIRECRAWL_API_KEY': 'fake-firecrawl',
            'LANGSMITH_API_KEY': 'fake-langsmith',
        }
        self.enterContext(patch.dict(os.environ, {}, clear=True))
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.env_file = self.directory / '.env'

    def test_loads_keys_from_dotenv(self):
        self.env_file.write_text(
            'GEMINI_API_KEY=fake-gemini\nFIRECRAWL_API_KEY=fake-firecrawl\n'
            'LANGSMITH_TRACING=true\nLANGSMITH_API_KEY=fake-langsmith\n'
        )
        settings = config.Settings.load(env_file=self.env_file)
        self.assertTrue(settings.langsmith_tracing)
        for name, value in self.keys.items():
            self.assertEqual(getattr(settings, name.lower()).get_secret_value(), value)

    def test_environment_overrides_dotenv(self):
        self.env_file.write_text('GEMINI_API_KEY=from-file\nFIRECRAWL_API_KEY=fake\n')
        os.environ['GEMINI_API_KEY'] = 'from-environment'
        settings = config.Settings.load(env_file=self.env_file)
        self.assertEqual(settings.gemini_api_key.get_secret_value(), 'from-environment')

    def test_missing_required_keys(self):
        for name in ('GEMINI_API_KEY', 'FIRECRAWL_API_KEY'):
            with self.subTest(name=name):
                os.environ.update(self.keys)
                del os.environ[name]
                with self.assertRaisesRegex(ValueError, name.lower()):
                    config.Settings.load(env_file=None)

    def test_rejects_blank_keys(self):
        for name in self.keys:
            with self.subTest(name=name):
                os.environ.update(self.keys)
                os.environ[name] = '   '
                with self.assertRaisesRegex(ValueError, name.lower()):
                    config.Settings.load(env_file=None)

    def test_tracing_is_opt_in_and_requires_a_key(self):
        os.environ.update(self.keys)
        del os.environ['LANGSMITH_API_KEY']
        self.assertFalse(config.Settings.load(env_file=None).langsmith_tracing)
        os.environ['LANGSMITH_TRACING'] = 'true'
        with self.assertRaisesRegex(ValueError, 'LANGSMITH_API_KEY'):
            config.Settings.load(env_file=None)

    def test_invalid_tracing_flag_is_rejected(self):
        os.environ.update(self.keys, LANGSMITH_TRACING='maybe')
        with self.assertRaisesRegex(ValueError, 'langsmith_tracing'):
            config.Settings.load(env_file=None)

    def test_secrets_are_hidden_in_output_and_validation_messages(self):
        os.environ.update(self.keys)
        settings = config.Settings.load(env_file=None)
        del os.environ['GEMINI_API_KEY']
        with self.assertRaises(ValueError) as error:
            config.Settings.load(env_file=None)
        outputs = (
            repr(settings),
            str(settings),
            settings.model_dump_json(),
            str(error.exception),
        )
        for secret in self.keys.values():
            for output in outputs:
                self.assertNotIn(secret, output)
