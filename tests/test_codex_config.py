import tempfile
import tomllib
import unittest
from pathlib import Path

from codex_hermes_bridge.codex_config import BEGIN, install, uninstall
from codex_hermes_bridge.config import BridgePaths


class CodexConfigTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        root = Path(self.temporary.name)
        self.paths = BridgePaths(root, root / ".hermes", root / ".codex", root / "data")
        self.paths.codex_home.mkdir(parents=True)
        self.config = self.paths.codex_home / "config.toml"
        self.config.write_text('model = "test"\n\n[mcp_servers.existing]\ncommand = "existing"\n', encoding="utf-8")

    def tearDown(self):
        self.temporary.cleanup()

    def test_install_is_idempotent_and_preserves_existing_config(self):
        binary = self.paths.home / ".local/bin/codex-hermes-bridge"
        install(self.paths, binary)
        install(self.paths, binary)
        text = self.config.read_text(encoding="utf-8")
        parsed = tomllib.loads(text)
        self.assertEqual(text.count(BEGIN), 1)
        self.assertEqual(parsed["mcp_servers"]["existing"]["command"], "existing")
        self.assertFalse(parsed["mcp_servers"]["codex-hermes-core"]["required"])
        self.assertEqual(parsed["mcp_servers"]["codex-hermes-core"]["default_tools_approval_mode"], "prompt")

    def test_uninstall_removes_only_owned_block(self):
        install(self.paths, self.paths.home / ".local/bin/codex-hermes-bridge")
        result = uninstall(self.paths)
        parsed = tomllib.loads(self.config.read_text(encoding="utf-8"))
        self.assertEqual(result["status"], "removed")
        self.assertIn("existing", parsed["mcp_servers"])
        self.assertNotIn("codex-hermes-core", parsed["mcp_servers"])

    def test_install_recovers_when_codex_cli_drops_begin_marker(self):
        binary = self.paths.home / ".local/bin/codex-hermes-bridge"
        tools_binary = self.paths.home / ".local/bin/codex-hermes-tools"
        install(self.paths, binary, tools_bin_path=tools_binary)
        text = self.config.read_text(encoding="utf-8").replace(BEGIN + "\n", "")
        self.config.write_text(text, encoding="utf-8")
        install(self.paths, binary, tools_bin_path=tools_binary)
        parsed = tomllib.loads(self.config.read_text(encoding="utf-8"))
        self.assertEqual(self.config.read_text(encoding="utf-8").count(BEGIN), 1)
        self.assertEqual(parsed["mcp_servers"]["codex-hermes-tools"]["command"], str(tools_binary))

    def test_install_refuses_same_name_owned_by_someone_else(self):
        self.config.write_text(
            self.config.read_text(encoding="utf-8")
            + '\n[mcp_servers.codex-hermes-core]\ncommand = "/other/tool"\n',
            encoding="utf-8",
        )
        with self.assertRaisesRegex(ValueError, "unowned"):
            install(self.paths, self.paths.home / ".local/bin/codex-hermes-bridge")


if __name__ == "__main__":
    unittest.main()
