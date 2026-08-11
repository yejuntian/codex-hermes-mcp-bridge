import sqlite3
import tempfile
import unittest
from pathlib import Path

from codex_hermes_bridge import checkpoints, sessions
from codex_hermes_bridge.config import BridgePaths


class SessionCheckpointTests(unittest.TestCase):
    def setUp(self):
        # Durable checkpoints deliberately reject system temp directories.
        self.temporary = tempfile.TemporaryDirectory(
            prefix=".bridge-checkpoint-test-",
            dir=Path.cwd(),
        )
        root = Path(self.temporary.name)
        self.project = root / "project"
        self.project.mkdir()
        self.paths = BridgePaths(root, root / ".hermes", root / ".codex", root / "data")

    def tearDown(self):
        self.temporary.cleanup()

    def test_unknown_session_schema_fails_closed(self):
        db_path = self.paths.hermes_state_db
        db_path.parent.mkdir(parents=True)
        with sqlite3.connect(db_path) as db:
            db.execute("CREATE TABLE sessions (id TEXT)")
            db.execute("CREATE TABLE messages (id INTEGER)")
        result = sessions.search(db_path, query="hello")
        self.assertEqual(result["count"], 0)
        self.assertIn("compatibility_error", result)

    def test_checkpoint_deduplicates_and_rejects_secrets(self):
        first = checkpoints.save(self.paths, str(self.project), "Durable verified state")
        second = checkpoints.save(self.paths, str(self.project), "Durable verified state")
        self.assertEqual(first["status"], "saved")
        self.assertEqual(second["status"], "unchanged")
        with self.assertRaisesRegex(ValueError, "credential"):
            checkpoints.save(self.paths, str(self.project), "password=private-value")


if __name__ == "__main__":
    unittest.main()
