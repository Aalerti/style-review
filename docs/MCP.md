# MCP-сервер

`skill/mcp_server.py` — MCP-сервер (stdio, только стандартная библиотека Python 3). Инструменты: `review(path, compare?, topics?, all_sentences?)`, `get_instructions()`, `get_fix_prompt_template()`; промпт `style_review(path, task?)`. Ниже `<repo>` — путь к этому репозиторию.

| Клиент | Как подключить |
|---|---|
| Claude Code | `claude mcp add style-review -- python3 <repo>/skill/mcp_server.py` |
| Claude Desktop | `claude_desktop_config.json` → `"mcpServers": {"style-review": {"command": "python3", "args": ["<repo>/skill/mcp_server.py"]}}` |
| Codex CLI (GPT) | `~/.codex/config.toml` → `[mcp_servers.style_review]` `command = "python3"` `args = ["<repo>/skill/mcp_server.py"]` |
| Gemini CLI | `~/.gemini/settings.json` → `"mcpServers": {"style-review": {"command": "python3", "args": ["<repo>/skill/mcp_server.py"]}}` |
| OpenCode | `opencode.json` → `"mcp": {"style-review": {"type": "local", "command": ["python3", "<repo>/skill/mcp_server.py"]}}` |
| Cursor / VS Code | `.cursor/mcp.json` / `.vscode/mcp.json` → `"mcpServers"` (`"servers"` в VS Code) с той же командой |

Проверено вживую с Codex CLI (GPT): клиент сам вызвал `get_instructions` и `review`. Инструменты помечены `readOnlyHint` — сервер ничего не меняет на диске (кроме временной папки при распаковке zip). Веб-версии ChatGPT и Claude.ai подключают только удалённые MCP-серверы по HTTP — такой режим пока не сделан; для них есть `dist/style-review-chat.md`.
