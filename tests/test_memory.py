import tempfile
import unittest
from pathlib import Path

from codex_hermes_bridge.config import BridgePaths
from codex_hermes_bridge import memory


class MemoryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        root = Path(self.temporary.name)
        self.paths = BridgePaths(root, root / ".hermes", root / ".codex", root / "data")

    def tearDown(self):
        self.temporary.cleanup()

    def test_rejects_secret_before_creating_file(self):
        with self.assertRaisesRegex(ValueError, "credential"):
            memory.write(self.paths, "append", "memory", "api_key=very-secret-value")
        self.assertFalse((self.paths.bridge_memories / "MEMORY.md").exists())

    def test_writes_bridge_only_and_deduplicates(self):
        hermes_file = self.paths.hermes_memories / "MEMORY.md"
        hermes_file.parent.mkdir(parents=True)
        hermes_file.write_text("Hermes original\n", encoding="utf-8")
        first = memory.write(self.paths, "append", "memory", "Stable preference")
        second = memory.write(self.paths, "append", "memory", "Stable preference")
        self.assertEqual(first["status"], "written")
        self.assertEqual(second["status"], "unchanged")
        self.assertEqual(hermes_file.read_text(encoding="utf-8"), "Hermes original\n")

    def test_replace_requires_single_match(self):
        memory.write(self.paths, "append", "user", "Use concise answers")
        result = memory.write(self.paths, "replace", "user", "Use Chinese answers", "Use concise answers")
        self.assertEqual(result["status"], "written")
        self.assertIn("Use Chinese answers", memory.read(self.paths, "bridge_user")["bridge_user"]["content"])


if __name__ == "__main__":
    unittest.main()
