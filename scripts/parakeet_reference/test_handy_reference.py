import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import handy_reference as reference


class HandyReferenceTests(unittest.TestCase):
    def result(self, **overrides):
        data = {
            'model': 'handy-computer/parakeet-tdt-0.6b-v3-gguf/parakeet-tdt-0.6b-v3-Q8_0.gguf',
            'bound_backend': 'CPU',
            'transcribe_ms': [800, 100, 120, 110],
            'text': 'Bitte save the output.',
        }
        data.update(overrides)
        return 'Headless startup log\n' + json.dumps(data) + '\n'

    def test_adapter_reports_median_after_one_warmup(self):
        self.assertEqual({'text': 'Bitte save the output.', 'seconds': 0.11},
                         reference.parse_result(self.result(), 3))

    def test_adapter_rejects_non_cpu_result(self):
        with self.assertRaisesRegex(ValueError, 'CPU'):
            reference.parse_result(self.result(bound_backend='Vulkan0'), 3)

    def test_adapter_rejects_model_or_trial_count_mismatch(self):
        for overrides in ({'model': 'anything-else'}, {'transcribe_ms': [100]},
                          {'transcribe_ms': [110, 125, True, 110]}):
            with self.subTest(overrides=overrides), self.assertRaises(ValueError):
                reference.parse_result(self.result(**overrides), 3)

    def test_corrupt_download_does_not_replace_cached_artifact(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / 'model.gguf'
            output.write_bytes(b'old')
            digest = '2a5bba79421c6fff5bbef1d4d00796020101208f2dc3ccb6be9a03bba4961469'

            def corrupt_download(command, **_):
                Path(command[command.index('--output') + 1]).write_bytes(b'corrupt')

            with mock.patch.object(reference.subprocess, 'run', side_effect=corrupt_download):
                with self.assertRaisesRegex(ValueError, 'SHA-256'):
                    reference.fetch('https://example.invalid/model', output, digest)
            self.assertEqual(b'old', output.read_bytes())
            self.assertEqual([output], list(output.parent.iterdir()))


if __name__ == '__main__':
    unittest.main()
