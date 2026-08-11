#!/usr/bin/env -S uv run
# /// script
# requires-python = ">=3.10"
# dependencies = ["c2pa-python==0.37.6"]
# ///

import io
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from c2pa_inspect import _validation_entries, summarize


class C2paInspectTests(unittest.TestCase):
    def setUp(self):
        self.report = {
            "active_manifest": "example:manifest",
            "manifests": {
                "example:manifest": {
                    "claim": {"claim_generator": "example/1.0"},
                    "signature": {
                        "alg": "es256",
                        "issuer": "Example CA",
                        "common_name": "Example Signer",
                        "time": "2026-01-01T00:00:00Z",
                    },
                    "assertion_store": {
                        "c2pa.actions.v2": {
                            "actions": [
                                {
                                    "action": "c2pa.created",
                                    "digitalSourceType": (
                                        "http://cv.iptc.org/newscodes/"
                                        "digitalsourcetype/trainedAlgorithmicMedia"
                                    ),
                                    "softwareAgent": "Example Generator",
                                }
                            ]
                        }
                    },
                }
            },
            "validation_results": {
                "activeManifest": {
                    "success": [{"code": "signingCredential.trusted"}],
                    "informational": [],
                    "failure": [],
                }
            },
            "validation_state": "Trusted",
        }

    def test_validation_entries_keep_severity(self):
        self.assertEqual(
            _validation_entries(self.report),
            [("success", {"code": "signingCredential.trusted"})],
        )

    def test_summary_distinguishes_trust_and_ai_assertion(self):
        output = io.StringIO()
        with redirect_stdout(output):
            summarize(Path("example.jpg"), self.report)
        rendered = output.getvalue()
        self.assertIn("signer trust: trusted", rendered)
        self.assertIn("[trained-AI assertion]", rendered)


if __name__ == "__main__":
    unittest.main()
