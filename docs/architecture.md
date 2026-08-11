# 架构说明

```text
Codex 桌面端 / CLI / IDE
  |
  +-- stdio MCP: codex-hermes-core（required=false）
  |     +-- bridge 记忆、Checkpoint、提案、已批准 Skill（读写）
  |     +-- Hermes 记忆、会话、Skill（只读）
  |
  +-- stdio MCP: codex-hermes-tools（required=false，调用前审批）
        +-- 运行时发现允许暴露的 Hermes 工具
        +-- 不兼容时仅返回适配器状态
```

核心服务不导入 Hermes Python 内部模块。它只对明确的数据文件执行有限读取，以
SQLite `mode=ro` 和 `PRAGMA query_only` 打开会话数据库，并通过原子替换只写入
bridge-owned 数据。

可选适配器是唯一的运行时耦合点。它从已安装的 Hermes 运行时动态发现工具结构，
而不是复制并固化工具定义。模块或工具缺失时会返回兼容性结果，不会通过修改 Hermes
源码来修补。

Codex 配置采用增量写入，并由所有权标记包围。更新或卸载桥接层时，只替换或删除该
配置块。两个 MCP 服务均设置 `required=false`，因此桥接故障不会阻止 Codex 原生
功能启动。
