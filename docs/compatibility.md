# 兼容性策略

## 稳定边界

- MCP 传输方式：stdio。
- Codex 配置：使用 OpenAI 文档定义的 `mcp_servers` 配置项。
- Hermes Skill：只读发现 `HERMES_HOME/skills` 下的 `SKILL.md`。
- Hermes 历史：只读 SQLite，并在查询前检查 schema。
- 桥接状态：保存在两个产品目录之外的独立数据目录。

## 非稳定边界

可选工具适配器目前会从 Hermes `model_tools` 中发现 `get_tool_definitions` 和
`handle_function_call`。它们属于 Hermes 运行时内部接口。

桥接层会在启动时探测这些入口，并跳过不存在的工具定义。如果入口消失，
`codex-hermes-tools` 只暴露兼容性状态，不会自动重写代码，也不会修改 Hermes。

更新任一产品前后都应运行 doctor。未来版本只有在 doctor 和 MCP 协议测试通过后，
才视为已支持。这里的“安全”指不会损坏数据或原生配置，并不代表所有未知未来工具
一定仍然可用。

Codex 0.139.0 接受的 MCP 审批模式为 `auto`、`prompt` 和 `approve`；较新的官方
文档还列出了 `writes`。为兼顾版本并采用更保守的行为，生成的两个桥接配置都使用
`prompt`。

## 已验证基线

- Codex CLI：0.139.0
- Hermes Agent：0.20.0（2026.8.3）
- Python：3.11、3.12、3.13
- MCP SDK：1.28.1
