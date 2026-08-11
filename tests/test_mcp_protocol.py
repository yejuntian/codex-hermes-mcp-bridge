import os
import sys
import unittest
from pathlib import Path

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client


class McpProtocolTests(unittest.IsolatedAsyncioTestCase):
    async def test_core_handshake_and_read_tool(self):
        root = Path(__file__).resolve().parents[1]
        env = dict(os.environ)
        env["PYTHONPATH"] = str(root / "src")
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "codex_hermes_bridge.cli", "core-mcp"],
            env=env,
            cwd=root,
        )
        with open(os.devnull, "w") as errlog:
            async with stdio_client(params, errlog=errlog) as (reader, writer):
                async with ClientSession(reader, writer) as session:
                    initialized = await session.initialize()
                    listed = await session.list_tools()
                    names = {tool.name for tool in listed.tools}
                    result = await session.call_tool("hermes_memory_status", {})
        self.assertEqual(initialized.serverInfo.name, "codex-hermes-core")
        self.assertIn("skill_propose", names)
        self.assertIn("hermes_task_context", names)
        self.assertFalse(result.isError)


if __name__ == "__main__":
    unittest.main()
