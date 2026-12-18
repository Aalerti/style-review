#!/bin/sh
# Подключает скилл style-review ко всем агентам, которые понимают формат Agent Skills (SKILL.md):
#   ~/.agents/skills  — Codex (GPT), Gemini CLI, OpenCode, Cursor, GitHub Copilot и др.
#   ~/.claude/skills  — Claude Code
# Ставится симлинком на папку skill/ этого репозитория: правки в репозитории сразу видны всем агентам.
# Для одного проекта: ./install.sh --project <папка проекта>  → <папка>/.agents/skills и <папка>/.claude/skills
set -e
dir=$(cd "$(dirname "$0")" && pwd)
if [ "$1" = "--project" ] && [ -n "$2" ]; then
  roots="$2/.agents/skills $2/.claude/skills"
else
  roots="$HOME/.agents/skills $HOME/.claude/skills"
fi
for root in $roots; do
  mkdir -p "$root"
  ln -sfn "$dir/skill" "$root/style-review"
  echo "style-review -> $root/style-review"
done
echo "Для веб-чатов (ChatGPT, Gemini, Claude.ai) без инструментов: dist/style-review-chat.md — вставьте его первым сообщением."
