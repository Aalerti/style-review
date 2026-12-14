#!/bin/sh
# Подключает скилл к Claude Code симлинком на папку skill/ этого репозитория.
set -e
dir=$(cd "$(dirname "$0")" && pwd)
mkdir -p ~/.claude/skills
ln -sfn "$dir/skill" ~/.claude/skills/style-review
echo "style-review -> $dir/skill"
