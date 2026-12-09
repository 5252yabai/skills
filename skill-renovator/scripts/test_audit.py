"""Regression tests for evidence that could otherwise drive incorrect removal."""
from datetime import timedelta
import json
from pathlib import Path
import tempfile
import unittest

import audit


class AuditTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.until = audit.timestamp("2026-09-08T00:00:00Z")
        self.since = self.until - timedelta(days=90)

    def skill(self, name="alpha", parent=None, body="A useful skill.", extra=""):
        p = (parent or self.root) / name / "SKILL.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(f"---\nname: {name}\ndescription: Useful for a specific task.\n{extra}---\n\n{body}\n")
        return p

    def log(self, records, name="usage.jsonl"):
        p = self.root / name
        p.write_text("\n".join(json.dumps(r) for r in records) + "\n")
        return p

    def measure(self, paths, skills=None, excluded=()):
        return audit.usage(paths, [], skills or [], self.since, self.until, excluded)

    def test_aliases_are_one_skill_but_distinct_same_name_stays_ambiguous(self):
        original = self.skill(parent=self.root / "canonical")
        alias_root = self.root / "aliases"
        alias_root.mkdir()
        (alias_root / "alpha").symlink_to(original.parent, target_is_directory=True)
        (alias_root / "second-alias").symlink_to(original.parent, target_is_directory=True)
        self.skill(parent=self.root / "other")
        result = audit.inventory([self.root])
        self.assertEqual(len(result["skills"]), 2)
        canonical = next(s for s in result["skills"] if s["id"] == str(original))
        self.assertEqual(len(canonical["aliases"]), 3)
        p = self.log([dict(skillName="alpha", usedAt="2026-09-01T00:00:00Z", source="rig")])
        self.assertEqual(self.measure([p], result["skills"])["counts"][0]["attribution"], "ambiguous")

    def test_real_links_checked_examples_ignored_reference_links_resolved(self):
        p = self.skill(body='[real](missing.md)\n\n```md\n[example](fake.md)\n```\n\n`[inline](fake2.md)`\n\n[ok][ref]\n\n[ref]: <with space.md>\n')
        (p.parent / "with space.md").write_text("exists")
        result = audit.inventory([self.root])
        broken = [i for i in result["skills"][0]["issues"] if i["kind"] == "broken_local_link"]
        self.assertEqual([i["target"] for i in broken], ["missing.md"])
        self.assertEqual(broken[0]["line"], 6)

    def test_frontmatter_duplicate_keys_rejected_extensions_preserved(self):
        self.skill(extra="disable-model-invocation: true\n")
        bad = self.skill("beta", extra="name: replacement\n")
        result = audit.inventory([self.root])
        good = next(s for s in result["skills"] if s["name"] == "alpha")
        self.assertEqual(good["issues"], [])
        self.assertIn("disable-model-invocation", good["frontmatter_keys"])
        bad_row = next(s for s in result["skills"] if s["id"] == str(bad))
        self.assertIn("invalid_frontmatter", [i["kind"] for i in bad_row["issues"]])

    def test_broken_symlink_and_cycle_do_not_hang(self):
        self.skill()
        (self.root / "broken").symlink_to("missing")
        (self.root / "cycle").symlink_to("cycle")
        result = audit.inventory([self.root])
        self.assertEqual(len(result["skills"]), 1)
        self.assertEqual(len(result["issues"]), 2)

    def test_ancestor_cycle_reported_and_missing_root_is_coverage_gap(self):
        self.skill()
        (self.root / "loop").symlink_to(self.root, target_is_directory=True)
        result = audit.inventory([self.root, self.root / "absent"])
        self.assertEqual([i["kind"] for i in result["issues"]], ["symlink_cycle"])
        self.assertFalse(result["roots"][1]["exists"])

    def test_codex_structured_skill_call_counted_without_its_mirror(self):
        payload = {"type": "function_call", "name": "Skill", "arguments": '{"skill":"alpha"}', "call_id": "c1"}
        record = {"type": "response_item", "timestamp": "2026-09-01T00:00:00Z", "payload": payload}
        mirrored = {"type": "event_msg", "timestamp": record["timestamp"], "payload": payload}
        result = self.measure([self.log([record, mirrored, record])])
        self.assertEqual(result["counts"][0]["count"], 1)

    def test_catalog_and_shell_mentions_are_not_usage(self):
        records = [
            {"type": "response_item", "timestamp": "2026-09-01T00:00:00Z", "payload": {"type": "message", "role": "developer", "content": [{"text": "alpha SKILL.md"}]}},
            {"type": "response_item", "timestamp": "2026-09-01T00:00:00Z", "payload": {"type": "function_call", "name": "exec_command", "arguments": '{"cmd":"cat /skills/alpha/SKILL.md"}'}},
            {"type": "assistant", "timestamp": "2026-09-01T00:00:00Z", "message": {"content": [{"type": "text", "text": "Used alpha"}]}}
        ]
        self.assertEqual(self.measure([self.log(records)])["counts"], [])

    def test_duplicate_events_and_time_window_not_file_mtime(self):
        record = dict(skillName="alpha", usedAt="2026-09-01T00:00:00Z", source="rig")
        old = dict(record, usedAt="2025-01-01T00:00:00Z")
        future = dict(record, usedAt="2027-01-01T00:00:00Z")
        no_time = dict(skillName="alpha", source="rig")
        p = self.log([record, record, old, future, no_time])
        duplicate = self.log([record], "copy.jsonl")
        result = self.measure([p, duplicate])
        self.assertEqual(result["counts"][0]["count"], 1)
        self.assertEqual(sum(s["missing_event_time"] for s in result["files"]), 1)

    def test_skill_and_read_requests_are_separate_and_exclusion_discards_file(self):
        p = self.skill()
        records = [{"type": "assistant", "sessionId": "a-session", "timestamp": "2026-09-01T00:00:00Z", "message": {"content": [
            {"type": "tool_use", "id": "call1", "name": "Skill", "input": {"skill": "alpha"}},
            {"type": "tool_use", "id": "call2", "name": "Read", "input": {"file_path": str(p)}}]}}]
        log = self.log(records)
        skills = audit.inventory([self.root])["skills"]
        result = self.measure([log], skills)
        self.assertEqual({r["kind"] for r in result["counts"]}, {"skill_request", "document_read_request"})
        self.assertEqual({r["attribution"] for r in result["counts"]}, {str(p)})
        self.assertEqual(self.measure([log], skills, ["a-session"])["counts"], [])

    def test_malformed_and_missing_sources_visible(self):
        p = self.log([])
        p.write_text("{bad json\n42\n")
        result = self.measure([p, self.root / "missing.jsonl"])
        self.assertEqual(result["files"][0]["malformed"], 2)
        self.assertFalse(result["sources"][1]["exists"])
        self.assertEqual(result["counts"], [])

    def test_resource_change_detected_without_entrypoint_change(self):
        p = self.skill()
        helper = p.parent / "helper.py"
        helper.write_text("print(1)\n")
        before = audit.inventory([self.root])
        helper.write_text("print(2)\n")
        after = audit.inventory([self.root])
        self.assertEqual(audit.changes(before, after)["content_changed"], [str(p)])
        self.assertEqual(before["skills"][0]["sha256"], after["skills"][0]["sha256"])

    def test_inventory_is_read_only_and_does_not_execute_helpers(self):
        p = self.skill()
        helper = p.parent / "helper.py"
        helper.write_text(f"from pathlib import Path\nPath({str(self.root / 'executed')!r}).touch()\n")
        before = {f: f.read_bytes() for f in self.root.rglob("*") if f.is_file()}
        audit.inventory([self.root])
        after = {f: f.read_bytes() for f in self.root.rglob("*") if f.is_file()}
        self.assertEqual(before, after)
        self.assertFalse((self.root / "executed").exists())


if __name__ == "__main__":
    unittest.main()
