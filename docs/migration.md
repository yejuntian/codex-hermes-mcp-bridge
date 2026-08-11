# 从本机原型迁移

早期本机原型注册了 `hermes-memory` 和 `hermes-tools` 启动器，并在 Hermes 源码
`agent/transports/hermes_tools_mcp_server.py` 中加入了 `skill_manage`。

只有同时满足以下条件，迁移才算完成：

1. 桥接测试和两个 MCP 握手全部通过。
2. Codex 已指向 `codex-hermes-core` 和 `codex-hermes-tools`。
3. 旧 MCP 注册项已经移除。
4. Hermes 源码仓库不存在桥接层产生的本地差异。
5. Codex 原生 Skill 目录不存在桥接符号链接。
6. 原有 Hermes 记忆、会话、Project、Board 和 Skill 全部保留。

原型中的个人记忆不会复制进本仓库。核心服务继续把 Hermes 记忆作为历史只读来源，
所有新增写入都进入 bridge-owned 存储。这样可以确保公开发布到 GitHub 时不包含个人
数据。
