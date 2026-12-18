#!/usr/bin/env python3
"""MCP-сервер style-review: проверка учебных работ из любого MCP-клиента (Claude Desktop, Codex, Gemini CLI,
OpenCode, Cursor, VS Code…). Только стандартная библиотека Python 3, транспорт — stdio (JSON-RPC 2.0, по строке
на сообщение).

Инструменты:
  review(path, compare?, topics?, all_sentences?) — механическая проверка scan.py (код, тексты, слайды, zip,
      время файлов и коммитов, метаданные docx/pptx, темы курса, сравнение с прошлыми работами автора);
  get_instructions() — полная инструкция проверяющего (SKILL.md): как сверять с ТЗ, искать лишнее, писать отчёт;
  get_fix_prompt_template() — шаблон промпта для агента-исправителя.
Промпт: style_review(path, task?) — готовое задание «проверь работу по инструкции».

Подключение — см. README.md, раздел «MCP».
"""
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCAN = HERE / "scan.py"
SERVER = {"name": "style-review", "version": "1.0.0"}
SUPPORTED = ["2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05"]

TOOLS = [
    {
        "name": "review",
        "description": "Механическая проверка учебной работы: неиспользуемый код (15 языков), недостижимый код, поля "
                       "только на запись, шаблонные «нейросетевые» конструкции и сложные предложения в тексте, "
                       "разбор слайдов, время создания файлов и коммитов, метаданные docx/pptx, приёмы по темам курса, "
                       "сравнение с прошлыми работами автора. Принимает файл, папку или zip-архив. Результат — "
                       "подсказки для проверяющего; перед выводами прочитай get_instructions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Абсолютный путь к работе: файл, папка или .zip"},
                "compare": {"type": "array", "items": {"type": "string"},
                            "description": "Пути к прошлым работам того же автора для сравнения почерка"},
                "topics": {"type": "string",
                           "description": "Пройденные темы курса через запятую: всё вне них будет помечено"},
                "all_sentences": {"type": "boolean",
                                  "description": "Показать все предложения к правке, а не первые 15"},
            },
            "required": ["path"],
            "additionalProperties": False,
        },
        "annotations": {"title": "Проверить работу", "readOnlyHint": True, "destructiveHint": False,
                        "idempotentHint": True, "openWorldHint": False},
    },
    {
        "name": "get_instructions",
        "description": "Полная инструкция проверяющего (SKILL.md): шаги, проверка по ТЗ, лишнее, неиспользуемый код, "
                       "тексты, презентации, время, почерк, формат отчёта и промпта для исправителя. "
                       "Вызови перед проверкой работы.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
    },
    {
        "name": "get_fix_prompt_template",
        "description": "Шаблон самодостаточного промпта для другого ИИ-агента, который исправит найденные проблемы.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
    },
]

PROMPTS = [
    {
        "name": "style_review",
        "description": "Проверить учебную работу (код, реферат, презентацию) по ТЗ: отчёт и промпт для исправления",
        "arguments": [
            {"name": "path", "description": "Путь к работе (файл, папка или zip)", "required": True},
            {"name": "task", "description": "Путь к ТЗ или текст задания", "required": False},
        ],
    },
]


def read_skill(name):
    text = (HERE / name).read_text(encoding="utf-8")
    return text.replace("<скилл>", str(HERE))


def run_review(args):
    path = args.get("path")
    if not path or not Path(path).expanduser().exists():
        return f"Путь не найден: {path!r}. Передай абсолютный путь к файлу, папке или zip-архиву.", True
    cmd = [sys.executable, str(SCAN)]
    if args.get("all_sentences"):
        cmd.append("--all")
    if args.get("topics"):
        cmd += ["--topics", str(args["topics"])]
    if args.get("compare"):
        cmd += ["--compare", *[str(Path(p).expanduser()) for p in args["compare"]], "--"]
    cmd.append(str(Path(path).expanduser()))
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    except subprocess.TimeoutExpired:
        return "scan.py не уложился в 10 минут — проверь работу по частям.", True
    out = res.stdout.strip() or "(scan.py ничего не нашёл)"
    if res.returncode != 0:
        return out + "\n\nОшибка scan.py:\n" + res.stderr[-2000:], True
    return out, False


def handle(msg):
    method = msg.get("method")
    params = msg.get("params") or {}
    if method == "initialize":
        asked = params.get("protocolVersion")
        return {
            "protocolVersion": asked if asked in SUPPORTED else SUPPORTED[0],
            "capabilities": {"tools": {"listChanged": False}, "prompts": {"listChanged": False}},
            "serverInfo": SERVER,
            "instructions": "Проверка учебных работ. Сначала вызови get_instructions, затем review с путём к работе.",
        }
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "tools/call":
        name = params.get("name")
        args = params.get("arguments") or {}
        if name == "review":
            text, is_error = run_review(args)
        elif name == "get_instructions":
            text, is_error = read_skill("SKILL.md"), False
        elif name == "get_fix_prompt_template":
            text, is_error = read_skill("fix-prompt.md"), False
        else:
            raise LookupError(f"нет инструмента {name}")
        return {"content": [{"type": "text", "text": text}], "isError": is_error}
    if method == "prompts/list":
        return {"prompts": PROMPTS}
    if method == "prompts/get":
        args = params.get("arguments") or {}
        task = args.get("task") or "ТЗ нет — спроси пользователя один раз, затем проверяй по здравому смыслу"
        text = (f"Проверь учебную работу `{args.get('path', '?')}`. ТЗ: {task}.\n\n"
                f"Работай строго по инструкции ниже. Механическую проверку делай инструментом `review`.\n\n"
                + read_skill("SKILL.md"))
        return {"description": PROMPTS[0]["description"],
                "messages": [{"role": "user", "content": {"type": "text", "text": text}}]}
    raise LookupError(f"метод не поддерживается: {method}")


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}
            print(json.dumps(reply, ensure_ascii=False), flush=True)
            continue
        if "id" not in msg:
            continue  # уведомление (notifications/initialized и т.п.) — ответ не нужен
        try:
            reply = {"jsonrpc": "2.0", "id": msg["id"], "result": handle(msg)}
        except LookupError as e:
            reply = {"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -32601, "message": str(e)}}
        except Exception as e:  # noqa: BLE001 — сервер не должен падать от одной ошибки
            reply = {"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -32603, "message": repr(e)}}
        print(json.dumps(reply, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
