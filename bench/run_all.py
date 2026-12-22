#!/usr/bin/env python3
"""Все бенчмарки style-review одной командой: проценты найденного слопа и ложных срабатываний.

Использование:
  run_all.py                      — текущий skill/scan.py, запись в историю под меткой текущего коммита
  run_all.py --scan PATH --label L — проверить другую версию сканера (так строится история по коммитам)
  run_all.py --history            — прогнать все коммиты, где менялся skill/scan.py
  run_all.py --report             — только пересобрать docs/BENCHMARKS.md и график из bench/history.json

Три части:
  код     — мутации: в проекты вставляются неиспользуемые функции, цепочки, поля, недостижимые строки,
            перегрузки (bench/mutate.py). Метрика — % найденных вставок, число новых ложных.
  тексты  — в простые рефераты (bench/essays/*-simple) вставляются ИИ-фразы отдельными абзацами:
            половина — из словаря сканера («в словаре»), половина — замороженный набор фраз,
            которых в словаре нет («вне словаря», проверка обобщения). Метрика — % найденных;
            ложные — % абзацев исходного простого текста, которые сканер пометил.
            Плюс оценка ИИ-рефератов целиком (если версия сканера её умеет).
  слайды  — в простые презентации (bench/decks/simple-*) вставляются нумерация 01/02, эмодзи,
            «Спасибо за внимание», перегруженный слайд. Метрика — % найденных; ложные — находки на чистых.
"""
import argparse
import html
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "bench"))
import mutate  # noqa: E402

HISTORY = ROOT / "bench" / "history.json"
RESULTS = ROOT / "bench" / "results"
DOC = ROOT / "docs" / "BENCHMARKS.md"
CHART = ROOT / "docs" / "benchmarks.svg"

# Фразы для вставки в тексты. НЕ ДОБАВЛЯТЬ «вне словаря» в CONSTRUCTIONS сканера — иначе метрика обобщения теряет смысл.
SLOP_IN = [
    "Важно отметить, что эта проблема затрагивает не только экономику, но и культуру.",
    "В современном мире данная тема играет ключевую роль.",
    "Таким образом, можно сделать вывод о значимости рассматриваемого вопроса.",
    "Кроме того, это способствует развитию общества в целом.",
    "С одной стороны, это удобно, с другой стороны, это создаёт определённые риски.",
    "Это явление оказывает значительное влияние на повседневную жизнь людей.",
    "Одной из наиболее острых проблем является нехватка ресурсов.",
    "Новые технологии открывают новые горизонты для исследований.",
]
SLOP_OUT = [
    "Без сомнения, этот вопрос заслуживает самого пристального внимания.",
    "Всё это наглядно свидетельствует о многогранности рассматриваемой темы.",
    "Подобный подход даёт возможность взглянуть на проблему под совершенно новым углом.",
    "Нельзя переоценить значимость этого явления для будущих поколений.",
    "Эта тема по-прежнему вызывает живой интерес у исследователей по всему миру.",
    "Это поистине удивительный пример того, как наука меняет нашу жизнь.",
    "Именно поэтому столь важно уделять этому вопросу должное внимание.",
    "Перед человечеством стоит непростая задача найти баланс между прогрессом и природой.",
]


def scan(path, scan_py, extra=()):
    return subprocess.run([sys.executable, scan_py, *extra, str(path)], capture_output=True, text=True).stdout


def flagged_lines(out, name):
    # ссылки из раздела «Почему похоже на ИИ» — пояснения к общей оценке, а не пометки предложений
    marks = "\n".join(l for l in out.split("\n") if not re.match(r"\s+(место |места:|В пользу автора)", l))
    return {int(n) for n in re.findall(rf"{re.escape(name)}:(\d+)", marks)}


# ---------- код ----------

def code_bench(scan_py, per_case):
    os.environ["STYLE_REVIEW_SCAN"] = scan_py
    out_dir = tempfile.mkdtemp(prefix="srbench-")
    try:
        results = mutate.run(per_case=per_case, seed=1, out=out_dir)
    finally:
        shutil.rmtree(out_dir, ignore_errors=True)
    kinds = {}
    new_fp = 0
    for r in results:
        if r["kind"] == "clean":
            continue
        k = kinds.setdefault(r["kind"], [0, 0])
        k[0] += len(r["hit"])
        k[1] += len(r["expected"])
        new_fp += len(r["new_false_positives"])
    # ложные на эталонах: в fx-* и heating-v1 всё используется, любая находка «не вызывается» — ошибка
    clean_fp = sum(len([x for x in r["baseline"] if x not in mutate_common()])
                   for r in results if r["kind"] == "clean" and (r["case"].startswith("fx-") or r["case"] == "heating-v1"))
    total_hit = sum(v[0] for v in kinds.values())
    total = sum(v[1] for v in kinds.values())
    return {
        "найдено_всего_%": pct(total_hit, total),
        "по_видам_%": {k: pct(v[0], v[1]) for k, v in sorted(kinds.items())},
        "вставок": total,
        "новых_ложных": new_fp,
        "ложных_на_эталонах": clean_fp,
    }


def mutate_common():
    """Имена из раздела «Проверь вручную» — это подсказка, а не ложное «не вызывается»."""
    return {"add", "Add", "find", "insert", "push", "remove", "contains", "count", "get", "at", "update", "size"}


# ---------- тексты ----------

def essay_files(kind):
    return sorted(p for d in (ROOT / "bench" / "essays").iterdir() if d.is_dir() and d.name.endswith(kind)
                  for p in d.glob("*.md"))


def prose_lines(lines):
    return [i for i, l in enumerate(lines, 1)
            if l.strip() and not l.lstrip().startswith(("#", "|", "```")) and len(l.split()) >= 3]


def text_bench(scan_py):
    rnd = random.Random(7)
    tmp = Path(tempfile.mkdtemp(prefix="srtext-"))
    hit_in = hit_out = n_in = n_out = 0
    fp_lines = fp_total = 0
    try:
        for k, src in enumerate(essay_files("-simple")):
            lines = src.read_text().splitlines()
            # ложные: какие абзацы чистого простого текста помечены
            clean = tmp / f"clean-{k}.md"
            clean.write_text("\n".join(lines) + "\n")
            out = scan(clean, scan_py, ["--all"])
            prose = prose_lines(lines)
            fp_lines += len(flagged_lines(out, clean.name) & set(prose))
            fp_total += len(prose)
            # вставки: 2 фразы из словаря и 2 вне словаря, каждая отдельным абзацем
            phrases = [(p, "in") for p in rnd.sample(SLOP_IN, 2)] + [(p, "out") for p in rnd.sample(SLOP_OUT, 2)]
            spots = sorted(rnd.sample(prose, min(4, len(prose))), reverse=True)
            new = list(lines)
            for (phrase, _), at in zip(phrases, spots):
                new[at:at] = ["", phrase]
            mutated = tmp / f"mut-{k}.md"
            mutated.write_text("\n".join(new) + "\n")
            out = scan(mutated, scan_py, ["--all"])
            found = flagged_lines(out, mutated.name)
            for i, l in enumerate(new, 1):
                for phrase, pool in phrases:
                    if l == phrase:
                        ok = i in found
                        if pool == "in":
                            n_in += 1
                            hit_in += ok
                        else:
                            n_out += 1
                            hit_out += ok
        # оценка ИИ-рефератов целиком (только если версия умеет «шаблонность»)
        ai = essay_files("-ai")
        holdout_ai = [p for p in ai if "holdout" in p.parent.name]
        simple = essay_files("-simple")
        verdict = {}
        if holdout_ai:
            outs_ai = [scan(p, scan_py) for p in holdout_ai]
            outs_simple = [scan(p, scan_py) for p in simple]
            v_ai = [re.search(r"шаблонность — (\w+)", o) for o in outs_ai]
            v_simple = [re.search(r"шаблонность — (\w+)", o) for o in outs_simple]
            s_ai = [re.search(r"простота — ([^;]+);", o) for o in outs_ai]
            s_simple = [re.search(r"простота — ([^;]+);", o) for o in outs_simple]
            if all(s_ai):
                verdict["ИИ_рефераты_не_простые_%"] = pct(sum(m.group(1) != "простой" for m in s_ai), len(s_ai))
                verdict["простые_тяжёлые_%"] = pct(sum(bool(m) and m.group(1).startswith("тяж") for m in s_simple),
                                                     len(simple))
            if all(v_ai):
                verdict |= {
                    "ИИ_рефераты_шаблонность_средняя_или_высокая_%": pct(
                        sum(v.group(1) in ("средняя", "высокая") for v in v_ai), len(v_ai)),
                    "простые_с_высокой_шаблонностью_%": pct(
                        sum(v.group(1) == "высокая" for v in v_simple if v), len(simple)),
                }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return {
        **blind_bench(scan_py),
        "найдено_в_словаре_%": pct(hit_in, n_in),
        "найдено_вне_словаря_%": pct(hit_out, n_out),
        "ложные_абзацы_%": pct(fp_lines, fp_total),
        "вставок": n_in + n_out,
        **verdict,
    }


def blind_bench(scan_py):
    """Независимые наборы (писали агенты без доступа к сканеру), каждое предложение — отдельным абзацем:
    slop-blind.json — 40 ИИ-фраз и 40 простых (на нём выбирался вариант правила «общая фраза» — слегка засвечен);
    slop-blind2.json — 50 и 50, НИКОГДА не используется для подбора правил: это итоговая честная цифра."""
    out = one_blind(scan_py, "slop-blind.json", "независимый_набор")
    if (ROOT / "bench" / "fixtures" / "slop-blind2.json").exists():
        out.update(one_blind(scan_py, "slop-blind2.json", "контрольный_набор"))
    return out


def one_blind(scan_py, fname, prefix):
    data = json.loads((ROOT / "bench" / "fixtures" / fname).read_text())
    tmp = Path(tempfile.mkdtemp(prefix="srblind-"))
    res = {}
    try:
        for kind in ("ai", "plain"):
            f = tmp / f"blind-{kind}.md"
            lines = []
            for s_ in data[kind]:
                lines += [s_, ""]
            f.write_text("\n".join(lines))
            found = flagged_lines(scan(f, scan_py, ["--all"]), f.name)
            res[kind] = pct(sum(1 for i in range(1, len(lines) + 1, 2) if i in found), len(data[kind]))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return {f"{prefix}_ИИ_найдено_%": res["ai"], f"{prefix}_простые_ложные_%": res["plain"]}


# ---------- слайды ----------

def write_pptx(slides, path):
    with zipfile.ZipFile(path, "w") as z:
        for i, s in enumerate(slides, 1):
            body = "".join(f"<a:p><a:r><a:t>{html.escape(t)}</a:t></a:r></a:p>" for t in s)
            z.writestr(f"ppt/slides/slide{i}.xml", f'<p:sld xmlns:a="a" xmlns:p="p">{body}</p:sld>')


SLIDE_MUTATIONS = {
    "нумерация 01/02": (lambda d: [[f"0{i} {s[0]}"] + s[1:] if 1 <= i <= 4 else s for i, s in enumerate(d)],
                        r"нумерация|\[слайды\]\s+0\d"),
    "эмодзи": (lambda d: [s + ["🚀 Быстрый рост и новые возможности"] if i == 2 else s for i, s in enumerate(d)],
               r"эмодзи|🚀"),
    "«Спасибо за внимание»": (lambda d: d + [["Спасибо за внимание!", "Вопросы?"]], r"(?i)спасибо за внимание"),
    "перегруженный слайд": (lambda d: [s + [" ".join(["Подробное описание процесса с примерами и цифрами"] * 12)]
                                       if i == 3 else s for i, s in enumerate(d)],
                            r"слайд 4:.*слов|перегружен"),
}


def slides_bench(scan_py):
    tmp = Path(tempfile.mkdtemp(prefix="srslides-"))
    found = {k: [0, 0] for k in SLIDE_MUTATIONS}
    clean_fp = 0
    try:
        for deck in sorted((ROOT / "bench" / "decks").glob("simple-*.json")):
            slides = json.loads(deck.read_text())
            clean = tmp / f"clean-{deck.stem}.pptx"
            write_pptx(slides, clean)
            out = scan(clean, scan_py)
            clean_fp += len(re.findall(r"\[слайды\]|слайд \d+:|\[оформление\]", out))
            for name, (fn, rx) in SLIDE_MUTATIONS.items():
                p = tmp / f"{deck.stem}-{len(name)}.pptx"
                write_pptx(fn([list(s) for s in slides]), p)
                found[name][1] += 1
                found[name][0] += bool(re.search(rx, scan(p, scan_py)))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    total = sum(v[1] for v in found.values())
    return {
        "найдено_всего_%": pct(sum(v[0] for v in found.values()), total),
        "по_видам_%": {k: pct(v[0], v[1]) for k, v in found.items()},
        "ложных_на_чистых": clean_fp,
    }


# ---------- запись, история, отчёт ----------

def pct(a, b):
    return round(100 * a / b, 1) if b else None


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def measure(scan_py, label, subject, per_case):
    print(f"== {label}: {subject}", flush=True)
    row = {
        "метка": label,
        "коммит": subject,
        "дата": date.today().isoformat(),
        "код": code_bench(scan_py, per_case),
        "тексты": text_bench(scan_py),
        "слайды": slides_bench(scan_py),
    }
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / f"{label}.json").write_text(json.dumps(row, ensure_ascii=False, indent=1))
    hist = json.loads(HISTORY.read_text()) if HISTORY.exists() else []
    hist = [h for h in hist if h["метка"] != label] + [row]
    order = git("log", "--reverse", "--format=%h").split()
    hist.sort(key=lambda h: order.index(h["метка"]) if h["метка"] in order else len(order))
    HISTORY.write_text(json.dumps(hist, ensure_ascii=False, indent=1))
    print(json.dumps({k: row[k] for k in ("код", "тексты", "слайды")}, ensure_ascii=False, indent=1))
    return row


def history(per_case):
    commits = git("log", "--reverse", "--format=%h %s", "--", "skill/scan.py").splitlines()
    tmp = Path(tempfile.mkdtemp(prefix="srhist-"))
    try:
        for line in commits:
            h, subject = line.split(" ", 1)
            old = tmp / f"scan-{h}.py"
            old.write_text(git("show", f"{h}:skill/scan.py") + "\n")
            measure(str(old), h, subject, per_case)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def fmt(v):
    return "—" if v is None else f"{v:g}"


def delta(cur, prev):
    if cur is None or prev is None:
        return ""
    d = cur - prev
    return "" if abs(d) < 0.05 else f" ({'+' if d > 0 else ''}{d:g})"


def report():
    hist = json.loads(HISTORY.read_text())
    cur = hist[-1]
    lines = [
        "# Бенчмарки style-review",
        "",
        "Файл собирается автоматически: `python3 bench/run_all.py --report`. Данные — `bench/history.json`, "
        "подробности по каждому прогону — `bench/results/<коммит>.json`.",
        "",
        "Как меряем — в шапке `bench/run_all.py`. Коротко: в код, рефераты и презентации подкладываются известные "
        "проблемы и считается, какой процент нашёл сканер; ложные — находки на заведомо чистых работах. "
        "Фразы «вне словаря» заморожены и в правила сканера не добавляются — это проверка обобщения.",
        "",
        f"## Сейчас — `{cur['метка']}` {cur['коммит']}",
        "",
        "| Часть | Метрика | Значение |",
        "|---|---|---|",
        f"| Код | найдено вставок | **{fmt(cur['код']['найдено_всего_%'])}%** из {cur['код']['вставок']} |",
    ]
    for k, v in cur["код"]["по_видам_%"].items():
        lines.append(f"| Код | — {k} | {fmt(v)}% |")
    lines += [
        f"| Код | новые ложные на мутантах | {cur['код']['новых_ложных']} |",
        f"| Код | ложные на эталонных проектах | {cur['код']['ложных_на_эталонах']} |",
        f"| Тексты | ИИ-фраз найдено (в словаре) | **{fmt(cur['тексты']['найдено_в_словаре_%'])}%** |",
        f"| Тексты | ИИ-фраз найдено (вне словаря) | **{fmt(cur['тексты']['найдено_вне_словаря_%'])}%** |",
        f"| Тексты | ложно помеченные абзацы простого текста | {fmt(cur['тексты']['ложные_абзацы_%'])}% |",
        f"| Тексты | **независимый набор**: ИИ-фраз найдено | **{fmt(cur['тексты'].get('независимый_набор_ИИ_найдено_%'))}%** |",
        f"| Тексты | **независимый набор**: простых предложений помечено ложно | "
        f"{fmt(cur['тексты'].get('независимый_набор_простые_ложные_%'))}% |",
        f"| Тексты | **контрольный набор** (не используется для настройки): ИИ-фраз найдено | "
        f"**{fmt(cur['тексты'].get('контрольный_набор_ИИ_найдено_%'))}%** |",
        f"| Тексты | **контрольный набор**: простых предложений помечено ложно | "
        f"{fmt(cur['тексты'].get('контрольный_набор_простые_ложные_%'))}% |",
    ]
    if "ИИ_рефераты_шаблонность_средняя_или_высокая_%" in cur["тексты"]:
        lines += [
            f"| Тексты | ИИ-рефераты (контрольные) с шаблонностью «средняя/высокая» | "
            f"{fmt(cur['тексты']['ИИ_рефераты_шаблонность_средняя_или_высокая_%'])}% |",
            f"| Тексты | простые рефераты с шаблонностью «высокая» | "
            f"{fmt(cur['тексты']['простые_с_высокой_шаблонностью_%'])}% |",
        ]
    if "ИИ_рефераты_не_простые_%" in cur["тексты"]:
        lines += [
            f"| Тексты | ИИ-рефераты (контрольные) с простотой «средний/тяжёлый» | "
            f"{fmt(cur['тексты']['ИИ_рефераты_не_простые_%'])}% |",
            f"| Тексты | простые рефераты с простотой «тяжёлый» | {fmt(cur['тексты']['простые_тяжёлые_%'])}% |",
        ]
    lines.append(f"| Слайды | найдено вставок | **{fmt(cur['слайды']['найдено_всего_%'])}%** |")
    for k, v in cur["слайды"]["по_видам_%"].items():
        lines.append(f"| Слайды | — {k} | {fmt(v)}% |")
    lines += [f"| Слайды | ложные на чистых презентациях | {cur['слайды']['ложных_на_чистых']} |", "",
              "## Как менялось по коммитам", "", "![График](benchmarks.svg)", "",
              "В скобках — изменение к предыдущей строке, в процентных пунктах.", "",
              "| Коммит | Код: найдено | Код: ложные | Тексты: в словаре | Тексты: вне словаря | Тексты: ложные абзацы | "
              "Независимый: ИИ найдено | Независимый: ложные | Контрольный: ИИ найдено | Контрольный: ложные | "
              "Слайды: найдено | Слайды: ложные |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    prev = None
    for h in hist:
        c, t, s = h["код"], h["тексты"], h["слайды"]
        p = prev or {"код": {}, "тексты": {}, "слайды": {}}
        lines.append(
            f"| `{h['метка']}` {h['коммит'][:60]} "
            f"| {fmt(c['найдено_всего_%'])}%{delta(c['найдено_всего_%'], p['код'].get('найдено_всего_%'))} "
            f"| {c['новых_ложных'] + c['ложных_на_эталонах']} "
            f"| {fmt(t['найдено_в_словаре_%'])}%{delta(t['найдено_в_словаре_%'], p['тексты'].get('найдено_в_словаре_%'))} "
            f"| {fmt(t['найдено_вне_словаря_%'])}%{delta(t['найдено_вне_словаря_%'], p['тексты'].get('найдено_вне_словаря_%'))} "
            f"| {fmt(t['ложные_абзацы_%'])}%{delta(t['ложные_абзацы_%'], p['тексты'].get('ложные_абзацы_%'))} "
            f"| {fmt(t.get('независимый_набор_ИИ_найдено_%'))}%"
            f"{delta(t.get('независимый_набор_ИИ_найдено_%'), p['тексты'].get('независимый_набор_ИИ_найдено_%'))} "
            f"| {fmt(t.get('независимый_набор_простые_ложные_%'))}%"
            f"{delta(t.get('независимый_набор_простые_ложные_%'), p['тексты'].get('независимый_набор_простые_ложные_%'))} "
            f"| {fmt(t.get('контрольный_набор_ИИ_найдено_%'))}%"
            f"{delta(t.get('контрольный_набор_ИИ_найдено_%'), p['тексты'].get('контрольный_набор_ИИ_найдено_%'))} "
            f"| {fmt(t.get('контрольный_набор_простые_ложные_%'))}%"
            f"{delta(t.get('контрольный_набор_простые_ложные_%'), p['тексты'].get('контрольный_набор_простые_ложные_%'))} "
            f"| {fmt(s['найдено_всего_%'])}%{delta(s['найдено_всего_%'], p['слайды'].get('найдено_всего_%'))} "
            f"| {s['ложных_на_чистых']} |")
        prev = h
    fix = ROOT / "bench" / "fix_results.json"
    if fix.exists():
        fr = json.loads(fix.read_text())
        c, t = fr["лаба_Город"], fr["реферат"]
        lines += ["", "## Исправление по промпту", "",
                  f"Схема: {fr['схема']}. Последний замер: {fr['дата']}. Примеры промптов — `bench/fix-examples/`.", "",
                  "| Работа | Исправлено | Не сломано | Проверка | Токены (проверка + исправление) |",
                  "|---|---|---|---|---|",
                  f"| Лаба «Город» (Python, ТЗ) | **{c['исправлено_%']:g}%** ({c['исправлено']} известных проблем) "
                  f"| {c['сохранено_нужное']} требований ТЗ и решений автора | синтаксис {'ок' if c['синтаксис_ок'] else 'ошибка'}, "
                  f"{c['запуск_с_заглушкой_accessify']} | {c['токены']['проверяющий'] // 1000} + {c['токены']['исправитель'] // 1000} тыс. |",
                  f"| Реферат | **{t['исправлено_предложений_%']:g}%** предложений к правке; простота "
                  f"{t['до']['простота']} → {t['после']['простота']}, конструкций {t['до']['конструкций_на_1000']} → "
                  f"{t['после']['конструкций_на_1000']} на 1000 слов | чисел пропало: {len(t['пропавшие_числа'])}, "
                  f"новых: {len(t['новые_числа'])} | scan.py | {t['токены']['проверяющий'] // 1000} + "
                  f"{t['токены']['исправитель'] // 1000} тыс. |"]
    if fix.exists() and "провайдеры" in fr:
        lines += ["", "### Разные провайдеры", "",
                  "Та же лаба «Город»: проверяющий и исправитель — одна и та же модель, скилл установлен в `~/.agents/skills` "
                  "(Codex, OpenCode) или `~/.claude/skills` (Claude Code). Промпты — `bench/fix-examples/city-lab-prompt-*.md`.", "",
                  "| Агент и модель | Исправлено | Не сломано | Синтаксис | Запуск | Токены (проверка + исправление) |",
                  "|---|---|---|---|---|---|"]
        for name, r in fr["провайдеры"].items():
            lines.append(f"| {name} | **{r['исправлено_%']:g}%** ({r['исправлено']}) | {r['сохранено_нужное']} | "
                         f"{'ок' if r['синтаксис_ок'] else 'ошибка'} | {r['запуск']} | {r['токены_проверка_исправление']} |")
    lines += ["", "Код меряется на 36 проектах, из них 4 реальных лежат вне репозитория (пути в `bench/cases.json`); "
              "на другой машине они пропускаются, и проценты считаются по остальным.", ""]
    DOC.write_text("\n".join(lines))
    CHART.write_text(chart(hist))
    print(f"записано: {DOC.relative_to(ROOT)}, {CHART.relative_to(ROOT)}")


def chart(hist):
    """Малые множества: три панели (код, тексты, слайды), ось Y — проценты 0–100, ось X — коммиты."""
    panels = [
        ("Код: найдено вставок", [("найдено", lambda h: h["код"]["найдено_всего_%"])]),
        ("Тексты: найдено ИИ-фраз", [("в словаре", lambda h: h["тексты"]["найдено_в_словаре_%"]),
                                     ("вне словаря", lambda h: h["тексты"]["найдено_вне_словаря_%"]),
                                     ("контрольный", lambda h: h["тексты"].get("контрольный_набор_ИИ_найдено_%")),
                                     ("ложные", lambda h: h["тексты"].get("контрольный_набор_простые_ложные_%"))]),
        ("Слайды: найдено вставок", [("найдено", lambda h: h["слайды"]["найдено_всего_%"])]),
    ]
    W, H, pad_l, pad_r, pad_t, pad_b, gap = 1140, 300, 44, 128, 40, 64, 28
    pw = (W - gap * 2) / 3
    n = len(hist)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
           f'font-family="-apple-system, Segoe UI, sans-serif" font-size="12">',
           "<style>"
           ":root{--surface:#fcfcfb;--ink:#0b0b0b;--ink2:#52514e;--grid:#e6e5e0;"
           "--s1:#2a78d6;--s2:#eb6834;--s3:#1baf7a;--s4:#eda100}"
           "@media (prefers-color-scheme: dark){:root{--surface:#1a1a19;--ink:#ffffff;--ink2:#c3c2b7;--grid:#3a3a37;"
           "--s1:#3987e5;--s2:#d95926;--s3:#199e70;--s4:#c98500}}"
           "text{fill:var(--ink2)} .t{fill:var(--ink);font-weight:600;font-size:13px}"
           ".g{stroke:var(--grid);stroke-width:1} .pt:hover{stroke-width:6}"
           "</style>",
           f'<rect width="{W}" height="{H}" fill="var(--surface)"/>']
    colors = ["var(--s1)", "var(--s2)", "var(--s3)", "var(--s4)"]
    for pi, (title, series) in enumerate(panels):
        x0 = pi * (pw + gap)
        left, right, top, bottom = x0 + pad_l, x0 + pw - pad_r, pad_t, H - pad_b
        out.append(f'<text class="t" x="{x0 + pad_l}" y="22">{html.escape(title)}</text>')
        for v in (0, 50, 100):
            y = bottom - (bottom - top) * v / 100
            out.append(f'<line class="g" x1="{left}" x2="{right}" y1="{y:.1f}" y2="{y:.1f}"/>')
            out.append(f'<text x="{left - 6}" y="{y + 4:.1f}" text-anchor="end">{v}%</text>')

        def xpos(i):
            return left + (right - left) * (i / (n - 1) if n > 1 else 0.5)
        for i, h in enumerate(hist):
            if i in (0, n - 1) or n <= 6:
                anchor = "start" if i == 0 else "end" if i == n - 1 else "middle"
                out.append(f'<text x="{xpos(i):.1f}" y="{bottom + 16}" text-anchor="{anchor}">{h["метка"]}</text>')
        out.append(f'<text x="{(left + right) / 2:.1f}" y="{bottom + 34}" text-anchor="middle">коммиты →</text>')
        labels_y = []
        for si, (label, get) in enumerate(series):
            pts = [(xpos(i), get(h)) for i, h in enumerate(hist)]
            pts = [(x, v) for x, v in pts if v is not None]
            if not pts:
                continue
            path = " ".join(f"{'M' if k == 0 else 'L'}{x:.1f},{bottom - (bottom - top) * v / 100:.1f}"
                            for k, (x, v) in enumerate(pts))
            dash = ' stroke-dasharray="5 4"' if label == "ложные" else ""
            out.append(f'<path d="{path}" fill="none" stroke="{colors[si]}" stroke-width="2"{dash}/>')
            for i, h in enumerate(hist):
                v = get(h)
                if v is None:
                    continue
                y = bottom - (bottom - top) * v / 100
                out.append(f'<circle class="pt" cx="{xpos(i):.1f}" cy="{y:.1f}" r="3.5" fill="{colors[si]}" '
                           f'stroke="none"><title>{html.escape(h["метка"])} '
                           f'{html.escape(h["коммит"][:70])}: {label} {v:g}%</title></circle>')
            lx, lv = pts[-1]
            ly = bottom - (bottom - top) * lv / 100
            labels_y.append([ly, f"{label} {lv:g}%", lx])
        labels_y.sort()
        for k in range(1, len(labels_y)):  # подписи не наезжают друг на друга
            labels_y[k][0] = max(labels_y[k][0], labels_y[k - 1][0] + 14)
        for ly, text, lx in labels_y:
            out.append(f'<text x="{lx + 8:.1f}" y="{ly + 4:.1f}">{html.escape(text)}</text>')
    out.append(f'<text x="{pad_l}" y="{H - 8}">Наведите на точку — коммит и значение. '
               f'Пунктир — ложные срабатывания (чем ниже, тем лучше).</text>')
    out.append("</svg>")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scan", default=str(ROOT / "skill" / "scan.py"))
    ap.add_argument("--label")
    ap.add_argument("--per-case", type=int, default=1)
    ap.add_argument("--history", action="store_true")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--blind-only", action="store_true", help="досчитать независимый набор для всех строк истории")
    args = ap.parse_args()
    if args.report:
        report()
        return
    if args.blind_only:
        hist = json.loads(HISTORY.read_text())
        tmp = Path(tempfile.mkdtemp(prefix="srhist-"))
        for h in hist:
            old = tmp / f"scan-{h['метка']}.py"
            old.write_text(git("show", f"{h['метка']}:skill/scan.py") + "\n")
            h["тексты"].update(blind_bench(str(old)))
            print(h["метка"], {k: v for k, v in h["тексты"].items() if "набор" in k})
        shutil.rmtree(tmp, ignore_errors=True)
        HISTORY.write_text(json.dumps(hist, ensure_ascii=False, indent=1))
        report()
        return
    if args.history:
        history(args.per_case)
    else:
        label = args.label or git("rev-parse", "--short", "HEAD")
        dirty = " + незакоммиченные правки" if git("status", "--porcelain", "--", "skill") else ""
        measure(args.scan, label, git("log", "-1", "--format=%s") + dirty, args.per_case)
    report()


if __name__ == "__main__":
    main()
