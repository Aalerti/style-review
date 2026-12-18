# style-review

Скилл для ИИ-агентов любых провайдеров (формат Agent Skills / `SKILL.md`): проверяет учебную работу — код, реферат, презентацию — и выдаёт отчёт:

- что из ТЗ выполнено, что нет;
- что написано сверх ТЗ и можно удалить;
- какие функции и методы нигде не вызываются (включая цепочки мёртвых вызовов);
- шаблонные «нейросетевые» места в тексте, коде и слайдах и как их переписать;
- вопросы для самопроверки перед защитой;
- **готовый промпт для другого ИИ-агента**, который исправит все найденные проблемы (шаблон — `skill/fix-prompt.md`, примеры — `bench/fix-examples/`).

## Установка

```sh
./install.sh
```

Ставит скилл симлинком в две папки:

| Папка | Кто читает |
|---|---|
| `~/.agents/skills/style-review` | Codex (GPT), Gemini CLI, OpenCode, Cursor, GitHub Copilot и другие агенты со стандартом Agent Skills |
| `~/.claude/skills/style-review` | Claude Code |

Для одного проекта: `./install.sh --project <папка>`.

Дальше в агенте: «проверь лабу ~/path, вот ТЗ ~/task.pdf» (в Codex можно явно: `$style-review`).

**Веб-чаты без инструментов** (ChatGPT, Gemini, Claude.ai): вставьте `dist/style-review-chat.md` первым сообщением, затем пришлите работу и ТЗ. Без `scan.py` проверка идёт по чек-листам — она медленнее и менее точна в поиске неиспользуемого кода. Файл собирается из `skill/` командой `python3 tools/build_chat.py`.

Механическую часть можно запустить отдельно (нужен только Python 3):

```sh
python3 skill/scan.py <файл или папка>
```

## MCP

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

## Качество

Как меряем и что получилось — в [docs/research](docs/research), план — в [docs/PLAN.md](docs/PLAN.md).
