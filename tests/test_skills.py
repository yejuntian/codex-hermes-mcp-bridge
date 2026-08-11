import tempfile
import unittest
from pathlib import Path

from codex_hermes_bridge.config import BridgePaths
from codex_hermes_bridge import skills


CONTENT = """---
name: safe-workflow
description: Repeatable safe workflow for a verified operation.
---

# Safe workflow

Verify before applying.
"""


class SkillTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        root = Path(self.temporary.name)
        self.paths = BridgePaths(root, root / ".hermes", root / ".codex", root / "data")

    def tearDown(self):
        self.temporary.cleanup()

    def test_create_requires_separate_approval(self):
        proposed = skills.propose(
            self.paths,
            "create",
            "safe-workflow",
            "Repeated verified workflow",
            content=CONTENT,
        )
        target = self.paths.bridge_skills / "safe-workflow" / "SKILL.md"
        self.assertFalse(target.exists())
        approved = skills.review(self.paths, proposed["id"], "approve")
        self.assertEqual(approved["state"], "approved")
        self.assertTrue(target.exists())

    def test_cannot_patch_hermes_skill(self):
        target = self.paths.hermes_skills / "external" / "SKILL.md"
        target.parent.mkdir(parents=True)
        target.write_text(CONTENT.replace("safe-workflow", "external"), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "bridge-owned"):
            skills.propose(
                self.paths,
                "patch",
                "external",
                "Repeated verified correction",
                old_text="Verify",
                new_text="Check",
            )

    def test_patch_detects_drift_at_approval(self):
        created = skills.propose(self.paths, "create", "safe-workflow", "Repeated verified workflow", content=CONTENT)
        skills.review(self.paths, created["id"], "approve")
        patch = skills.propose(
            self.paths,
            "patch",
            "safe-workflow",
            "Repeated verified correction",
            old_text="Verify before applying.",
            new_text="Verify twice before applying.",
        )
        target = self.paths.bridge_skills / "safe-workflow" / "SKILL.md"
        target.write_text(target.read_text(encoding="utf-8").replace("Verify", "Check"), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "changed"):
            skills.review(self.paths, patch["id"], "approve")

    def test_delete_approval_archives_instead_of_erasing(self):
        created = skills.propose(self.paths, "create", "safe-workflow", "Repeated verified workflow", content=CONTENT)
        skills.review(self.paths, created["id"], "approve")
        delete = skills.propose(self.paths, "delete", "safe-workflow", "User confirmed obsolete workflow")
        skills.review(self.paths, delete["id"], "approve")
        archives = list((self.paths.data_dir / "archive" / "skills").glob("*-safe-workflow/SKILL.md"))
        self.assertEqual(len(archives), 1)

    def test_bridge_skill_symlink_cannot_escape_owned_storage(self):
        outside = Path(self.temporary.name) / "outside"
        outside.mkdir()
        self.paths.bridge_skills.mkdir(parents=True)
        (self.paths.bridge_skills / "safe-workflow").symlink_to(outside, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "symbolic link"):
            skills.propose(
                self.paths,
                "create",
                "safe-workflow",
                "Repeated verified workflow",
                content=CONTENT,
            )


if __name__ == "__main__":
    unittest.main()
