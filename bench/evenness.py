#!/usr/bin/env python3
"""Замер оценки «ровность»: ложные на текстах людей (до 2022 года) и найденные ИИ-тексты.

Тексты людей качаются по списку bench/human_sources.json в ~/.cache/style-review. Набор «подбор» использовался
для порогов, «контроль» — нет. Результат: bench/evenness_results.json.
"""
import html
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skill"))
import scan  # noqa: E402

CACHE = Path.home() / ".cache" / "style-review"


def fetch(url, path):
    if not path.exists():
        subprocess.run(["curl", "-sfL", "-m", "25", "-o", str(path), url])
    return path


def thesis(key):
    return fetch(f"http://elibrary.sgu.ru/VKR/{key}.pdf", CACHE / (key.replace("/", "-") + ".pdf"))


def article(key):
    path = CACHE / f"habr-{key}.md"
    if not path.exists():
        page = fetch(f"https://habr.com/ru/articles/{key}/", CACHE / f"habr-{key}.html").read_text(errors="ignore")
        body = re.search(r'id="post-content-body"[^>]*>(.*?)(?:<div class="tm-article-presenter__meta|</article>)', page, re.S)
        text = re.sub(r"<(pre|code|table|figure|h\d|script)\b.*?</\1>", " ", body.group(1) if body else "", flags=re.S)
        text = html.unescape(re.sub("<[^>]+>", "", re.sub(r"</(p|li|div|blockquote)>|<br\s*/?>", "\n\n", text)))
        path.write_text("\n".join(l.strip() for l in text.split("\n")))
    return path


def verdict(path):
    if not path.exists():
        return "не скачан"
    sents = [s for _, s in scan.sentences(scan.extract(path)[0])]
    lens = [len(re.findall(r"[A-Za-zА-Яа-яЁё-]+", s)) for s in sents]
    return scan.evenness_verdict(lens, scan.yo_usage(" ".join(sents)))[0] if lens else "нет текста"


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    src = json.loads((ROOT / "bench" / "human_sources.json").read_text())
    essays = ROOT / "bench" / "essays"
    groups = {}
    with ThreadPoolExecutor(4) as pool:
        for name in ("вкр_подбор", "вкр_контроль"):
            groups["люди: " + name] = list(pool.map(thesis, src[name]))
        for name in ("хабр_подбор", "хабр_контроль"):
            groups["люди: " + name] = list(pool.map(article, src[name]))
    groups["ИИ: рефераты «просто», контроль"] = sorted(essays.glob("holdout*-simple/*.md"))
    groups["ИИ: рефераты обычные, контроль"] = sorted(essays.glob("holdout*-ai/*.md"))
    groups["ИИ: свежие отчёты GPT и DeepSeek"] = sorted(essays.glob("reports-fresh/*.md"))
    groups["ИИ: замаскированные под студента, подбор"] = sorted(essays.glob("disguised-dev/*.md"))
    groups["ИИ: замаскированные под студента, контроль"] = sorted(essays.glob("disguised-control/*.md"))
    result = {}
    for name, paths in groups.items():
        marks = [verdict(p) for p in paths]
        rated = [m for m in marks if m in ("высокая", "средняя", "низкая")]
        hit = [m for m in rated if m != "низкая"]
        result[name] = {"оценено": len(rated), "помечено": len(hit),
                        "%": round(100 * len(hit) / len(rated), 1) if rated else None, "не_оценено": len(marks) - len(rated)}
        print(f"{name}: помечено {len(hit)} из {len(rated)}, не оценено {len(marks) - len(rated)}")
    (ROOT / "bench" / "evenness_results.json").write_text(json.dumps(result, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
