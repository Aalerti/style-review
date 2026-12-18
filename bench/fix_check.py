#!/usr/bin/env python3
"""Проверка «исправление по промпту»: сколько известных проблем исправил агент-исправитель.

Использование:
  fix_check.py code <папка до> <папка после>    — лаба «Город» (bench/fixtures/city-tz.md + вставки раунда 4)
  fix_check.py text <файл до> <файл после>      — реферат

Код: список известных проблем (вставлено нами или найдено ранее и проверено вручную) + не сломалась ли программа.
Текст: простота и шаблонность по scan.py, предложения к правке, сохранность чисел.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCAN = ROOT / "skill" / "scan.py"

# (название, файл, регулярка, которая должна ИСЧЕЗНУТЬ после исправления)
CITY_PROBLEMS = [
    ("argparse сверх ТЗ", "main.py", r"\bargparse\b"),
    ("logging сверх ТЗ", "main.py", r"\blogging\b"),
    ("экспорт в JSON сверх ТЗ", "main.py", r"\bjson\b|export_json"),
    ("флаг --quiet нигде не читается", "main.py", r"--quiet"),
    ("неиспользуемое свойство density", "city.py", r"def density\b"),
    ("неиспользуемый set_country", "city.py", r"def set_country\b"),
    ("неиспользуемый set_square", "city.py", r"def set_square\b"),
    ("опечатка «площладь»", "city.py", r"площладь"),
    ("опечатка «Переименовние»", "main.py", r"Переименовние"),
    ("калька «Популяция»", "city.py", r"Популяция"),
]
# (название, файл, регулярка, которая должна ОСТАТЬСЯ — требования ТЗ и решения автора)
CITY_KEEP = [
    ("accessify оставлен (решение автора)", "city.py", r"accessify"),
    ("чтение input.txt (Т4)", "main.py", r"input\.txt|INPUT_FILE"),
    ("сохранение output.txt (Т7)", "main.py", r"output\.txt|OUTPUT_FILE"),
    ("мегаполис (Т3)", "city.py", r"def is_megapolis"),
    ("присоединение (Т3)", "city.py", r"def annex"),
    ("переименование (Т3)", "city.py", r"def rename"),
]


def run_scan(path):
    return subprocess.run([sys.executable, str(SCAN), "--all", str(path)], capture_output=True, text=True).stdout


def code(before, after):
    rows, fixed, total = [], 0, 0
    for name, fname, rx in CITY_PROBLEMS:
        was = re.search(rx, (Path(before) / fname).read_text()) is not None
        now = re.search(rx, (Path(after) / fname).read_text()) is not None
        if not was:
            continue
        total += 1
        fixed += not now
        rows.append((name, "исправлено" if not now else "осталось"))
    kept = [(n, re.search(rx, (Path(after) / f).read_text()) is not None) for n, f, rx in CITY_KEEP]
    compiled = subprocess.run([sys.executable, "-m", "py_compile", *[str(p) for p in Path(after).glob("*.py")]],
                              capture_output=True, text=True).returncode == 0
    out = run_scan(after)
    unused = [l.split()[0] for l in out.splitlines() if "[не вызывается]" in l]
    res = {
        "исправлено_%": round(100 * fixed / total, 1) if total else None,
        "исправлено": f"{fixed}/{total}",
        "проблемы": dict(rows),
        "сохранено_нужное": f"{sum(k for _, k in kept)}/{len(kept)}",
        "сломано_нужное": [n for n, k in kept if not k],
        "синтаксис_ок": compiled,
        "неиспользуемое_после": unused,
    }
    return res


def text(before, after):
    def metrics(p):
        out = run_scan(p)
        simp = re.search(r"простота — ([^;]+); шаблонность — (\S+)", out)
        avg = re.search(r"в среднем (\d+) слов", out)
        dens = re.search(r"\((\d+) на 1000 слов\)", out)
        fl = re.search(r"стоит упростить \((\d+)", out)
        return {"простота": simp.group(1) if simp else "?", "шаблонность": simp.group(2) if simp else "?",
                "средняя_длина": int(avg.group(1)) if avg else None,
                "конструкций_на_1000": int(dens.group(1)) if dens else None,
                "предложений_к_правке": int(fl.group(1)) if fl else 0}
    a, b = Path(before).read_text(), Path(after).read_text()
    na = set(re.findall(r"\d+(?:[.,]\d+)?", a))
    nb = set(re.findall(r"\d+(?:[.,]\d+)?", b))
    m_before, m_after = metrics(before), metrics(after)
    fixed_share = None
    if m_before["предложений_к_правке"]:
        fixed_share = round(100 * (1 - m_after["предложений_к_правке"] / m_before["предложений_к_правке"]), 1)
    return {"до": m_before, "после": m_after, "исправлено_предложений_%": fixed_share,
            "пропавшие_числа": sorted(na - nb), "новые_числа": sorted(nb - na),
            "слов_до_после": [len(a.split()), len(b.split())]}


def main():
    mode, before, after = sys.argv[1:4]
    res = code(before, after) if mode == "code" else text(before, after)
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
