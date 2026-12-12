"""Check quarantine/publication using real child processes with synthetic tools."""
import json
from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import patch

from occultation_media import report_package


class ReportPackageTests(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory();self.addCleanup(self.temporary.cleanup)
        self.root=Path(self.temporary.name);self.source=self.root/'manifest.json';self.source.write_text('{}')
        self.builder=self.root/'builder.py'
        self.builder.write_text("""import hashlib,json,sys
from pathlib import Path
output=Path(sys.argv[sys.argv.index('--output')+1]);output.mkdir()
manifest = Path(sys.argv[sys.argv.index('--manifest')+1]).resolve()
source = dict(path=str(manifest),sha256=hashlib.sha256(manifest.read_bytes()).hexdigest())
(output/'packet.json').write_text(json.dumps(dict(status='prepared',entries=[],source=source)))
print(json.dumps(dict(status='prepared')))
""")
        self.validator=self.root/'current_verifier.py'

    def test_success_status_from_old_builder_does_not_bypass_current_verifier(self):
        self.validator.write_text("""from pathlib import Path
import sys
Path(__file__).with_suffix('.called').write_text('called')
raise SystemExit('Packet predates the photometry gate')
""")
        with patch.object(report_package,'CURRENT_REPORT_VALIDATOR',self.validator):
            with self.assertRaisesRegex(ValueError,'Current installed packet verifier rejected'):
                report_package.prepare_verified_package(self.source,self.builder,self.root/'delivery')
        self.assertTrue(self.validator.with_suffix('.called').exists())
        self.assertFalse((self.root/'delivery').exists())
        self.assertFalse(list(self.root.glob('.report-candidate-*')))

    def test_only_current_verification_with_both_gates_publishes_output(self):
        self.validator.write_text("""import json,sys
from pathlib import Path
assert (Path(sys.argv[-1])/'packet.json').is_file()
print(json.dumps(dict(status='verified',photometry_gate_version=1,artifact_gate_version=1,submitted=False)))
""")
        with patch.object(report_package,'CURRENT_REPORT_VALIDATOR',self.validator):
            result=report_package.prepare_verified_package(self.source,self.builder,self.root/'delivery')
        self.assertEqual(result['status'],'prepared')
        self.assertTrue((self.root/'delivery/packet.json').exists())
        self.assertFalse(list(self.root.glob('.report-candidate-*')))

    def test_portable_current_verifier_can_be_explicit(self):
        self.validator.write_text("import json\nprint(json.dumps(dict(status='verified',photometry_gate_version=1,artifact_gate_version=1,submitted=False)))")
        with patch.object(report_package, "CURRENT_REPORT_VALIDATOR", self.root / "missing"):
            delivery = report_package.prepare_verified_package(
                self.source, self.builder, self.root / "portable", validator=self.validator)
        self.assertFalse(delivery["submitted"])

    def test_old_builder_returning_another_manifest_is_rejected(self):
        other = self.root / "other.json"
        other.write_bytes(self.source.read_bytes())
        original = self.builder.read_text()
        self.builder.write_text(original.replace("source = dict(", f"manifest = Path({str(other)!r})\nsource = dict("))
        self.validator.write_text("import json\nprint(json.dumps(dict(status='verified',photometry_gate_version=1,artifact_gate_version=1,submitted=False)))")
        with self.assertRaisesRegex(ValueError, "selected manifest"):
            report_package.prepare_verified_package(self.source, self.builder, self.root / "delivery",
                                                   validator=self.validator)
        self.assertFalse((self.root / "delivery").exists())

    def test_already_sent_packet_is_rejected(self):
        self.builder.write_text(self.builder.read_text().replace("entries=[]", "entries=[dict(status='sent')]"))
        self.validator.write_text("import json\nprint(json.dumps(dict(status='verified',photometry_gate_version=1,artifact_gate_version=1,submitted=False)))")
        with self.assertRaisesRegex(ValueError, "unsent"):
            report_package.prepare_verified_package(self.source, self.builder, self.root / "delivery",
                                                   validator=self.validator)
        self.assertFalse((self.root / "delivery").exists())

    def test_frozen_app_requires_external_python(self):
        self.validator.write_text("")
        with patch.object(sys, "frozen", True, create=True), self.assertRaisesRegex(ValueError, "--python"):
            report_package.prepare_verified_package(self.source, self.builder, self.root / "delivery",
                                                   validator=self.validator)
        self.assertFalse((self.root / "delivery").exists())

    def test_missing_artifact_gate_confirmation_rejects_output(self):
        self.validator.write_text("import json\nprint(json.dumps(dict(status='verified',photometry_gate_version=1)))\n")
        with patch.object(report_package,'CURRENT_REPORT_VALIDATOR',self.validator):
            with self.assertRaisesRegex(ValueError,'both delivery gates'):
                report_package.prepare_verified_package(self.source,self.builder,self.root/'delivery')
        self.assertFalse((self.root/'delivery').exists())

    def test_existing_destination_is_preserved(self):
        output=self.root/'delivery';output.mkdir();(output/'keep').write_text('original')
        self.validator.write_text('raise SystemExit(1)')
        with patch.object(report_package,'CURRENT_REPORT_VALIDATOR',self.validator):
            with self.assertRaises(FileExistsError):
                report_package.prepare_verified_package(self.source,self.builder,output)
        self.assertEqual((output/'keep').read_text(),'original')


if __name__=='__main__':unittest.main()
