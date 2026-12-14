#!/usr/bin/env python3
"""Оценка стиля текстов: прогоняет scan.py по корпусу bench/essays и печатает таблицу.

Все тексты написаны моделью: *-ai — «как ИИ пишет по умолчанию», *-simple — простым студенческим стилем.
train — по нему подбирались пороги; holdout1 — видели при доработке; holdout2 — не видели до замера.
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCAN = ROOT / "skill" / "scan.py"


def measure(f):
    out = subprocess.run([sys.executable, str(SCAN), str(f)], capture_output=True, text=True).stdout
    dens = re.search(r"\((\d+) на 1000 слов\)", out)
    avg = re.search(r"в среднем (\d+) слов", out)
    verdict = re.search(r"оценка стиля: ([^(]+)\(", out)
    flagged = re.search(r"стоит упростить \((\d+)", out)
    return (int(dens.group(1)) if dens else 0, int(avg.group(1)) if avg else 0,
            verdict.group(1).strip() if verdict else "?", int(flagged.group(1)) if flagged else 0)


def main():
    sets = sorted(p for p in (ROOT / "bench" / "essays").iterdir() if p.is_dir())
    if len(sys.argv) > 1:
        sets = [Path(a) for a in sys.argv[1:]]
    print(f"{'набор':18} {'ИИ':>3} {'призн.':>6} {'прост.':>6}  конструкций/1000  ср.длина  предлож. к правке")
    for d in sets:
        rows = [measure(f) for f in sorted(d.glob("*.md"))]
        if not rows:
            continue
        cnt = {k: sum(1 for r in rows if r[2].startswith(k)) for k in ("похоже", "есть", "простой")}
        dens = "/".join(str(r[0]) for r in rows)
        avg = "/".join(str(r[1]) for r in rows)
        fl = "/".join(str(r[3]) for r in rows)
        print(f"{d.name:18} {cnt['похоже']:>3} {cnt['есть']:>6} {cnt['простой']:>6}  {dens:16}  {avg:8}  {fl}")


if __name__ == "__main__":
    main()
