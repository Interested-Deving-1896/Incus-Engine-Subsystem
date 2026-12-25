import json
import pathlib
import unittest


class OSFamilyBackendExampleTests(unittest.TestCase):
    def test_all_family_targets_are_contract_only_and_non_production(self):
        path = pathlib.Path(__file__).resolve().parents[1] / "examples" / "os-family-incus-backends.example.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(data["schema_version"], 1)
        self.assertEqual(data["ies_repository"], "Interested-Deving-1896/Incus-Engine-Subsystem")
        self.assertEqual(data["contract"]["status"], "draft_unmerged")
        self.assertEqual(data["source_sync_owner"], "Interested-Deving-1896/fork-sync-all")
        self.assertIs(data["production_enabled"], False)
        self.assertEqual(set(data["families"]), {"xnulinux", "ntlinux", "gkilinux"})
        for family in data["families"].values():
            self.assertEqual(family["status"], "contract_only")
            for target in family["targets"].values():
                self.assertEqual(target["validation"], "not_run")
                self.assertIs(target["production_enabled"], False)


if __name__ == "__main__":
    unittest.main()
