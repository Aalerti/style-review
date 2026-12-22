# style-review

[Русский](README.md)

A skill for AI agents. It checks student work: code, essays and slides. It shows what goes beyond the assignment, what is never used and where the text sounds like a chatbot. Then it writes a prompt for another agent to fix it all.

The goal: students hand in work they understand and can defend.

## What it looks for

- Code in 15 languages: features the assignment did not ask for, unused functions and fields, unreachable code.
- Code style: boilerplate comments, techniques above the course level, extra build settings.
- Text: long sentences, stiff wording, stock phrases, claims without facts, sentences that are all the same length.
- Slides: too much text, 01/02 numbering, an empty "Thank you" slide.
- Signs of an agent: files saved in the same minute, almost all code in one commit, a docx or pptx made by a script.
- Style: the work differs sharply from the author's earlier work.

Text checks are tuned for Russian. English texts get only the basic checks.

## Install

```sh
git clone https://github.com/Aalerti/style-review && cd style-review && ./install.sh
```

Codex, Gemini CLI, OpenCode and Cursor read it from `~/.agents/skills`, Claude Code from `~/.claude/skills`. You only need Python 3.

## Use

Ask your agent:

> Check the lab ~/lab.zip, the assignment is ~/task.pdf

You get a report and a prompt for fixing the work.

The scanner also runs on its own:

```sh
python3 skill/scan.py lab.zip
python3 skill/scan.py --topics "classes, exceptions" --compare old_lab -- new_lab
```

- Web chats (ChatGPT, Gemini): paste `dist/style-review-chat.md` as the first message.
- MCP: `python3 skill/mcp_server.py`; client setup is in [docs/MCP.md](docs/MCP.md).

## Accuracy

Numbers for code, text and slides are in [docs/BENCHMARKS.md](docs/BENCHMARKS.md). A sign of AI is a reason to ask the student, not proof.
