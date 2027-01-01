import tempfile
import unittest
from pathlib import Path
from forge.world_proof import check_bundle, safe_file

class ProofTests(unittest.TestCase):
    def test_no_virtual_or_unpinned_proof(self):
        bundle={"protocol":"forge.world-proof/1","device_kind":"virtual"}
        with self.assertRaisesRegex(ValueError,"physical"):
            check_bundle(bundle,Path("."),{"profile_kind":"simulated"})

    def test_evidence_cannot_escape_bundle(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);(root/"a").write_text("x")
            self.assertEqual(safe_file(root,"a"),(root/"a").resolve())
            for name in ("../a","/etc/passwd","a\\b"):
                with self.assertRaises(ValueError):safe_file(root,name)

if __name__=="__main__":unittest.main()
