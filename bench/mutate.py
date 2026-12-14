#!/usr/bin/env python3
"""Мутационный бенчмарк: вставляет в чистые проекты неиспользуемые методы и проверяет, найдёт ли их scan.py.

Использование:
  mutate.py [--out /tmp/srbench] [--seed 1] [--per-case 3]

Проекты берутся из bench/cases.json. Исходники копируются в --out (в репозиторий не попадают).
Итог печатается таблицей и сохраняется в <out>/results.json.
"""
import argparse
import json
import os
import random
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skill"))
import scan  # noqa: E402

# правдоподобные «вайбкодные» помощники; имена не должны встречаться в проекте
PLAIN_NAMES = ["formatSummary", "resetState", "validateInput", "toDebugString", "clampValue",
               "getStatistics", "exportToCsv", "printReport", "isConfigured", "normalizeName"]
COLLIDING_NAMES = ["result", "count", "total", "value", "index"]  # совпадают с типичными переменными


def snake(name):
    return re.sub(r"(?<!^)([A-Z])", r"_\1", name).lower()


def copy_project(src, dst):
    if dst.exists():
        shutil.rmtree(dst)
    for f in scan.files([src]):
        ext = f.suffix.lower()
        if ext in scan.CODE_EXT or ext in scan.REF_EXT:
            target = dst / f.relative_to(src)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, target)


def all_words(root):
    words = set()
    for f in root.rglob("*"):
        if f.is_file():
            words.update(re.findall(r"[A-Za-z_]\w*", f.read_text(errors="ignore")))
    return words


def py_targets(root):
    """Классы Python: (файл, номер строки после последнего метода, отступ тела)."""
    out = []
    for f in root.rglob("*.py"):
        if scan.is_test_file(f):
            continue
        lines = f.read_text(errors="ignore").splitlines()
        for i, line in enumerate(lines):
            m = re.match(r"^(\s*)class \w+.*:\s*$", line)
            if m:
                indent = m.group(1) + "    "
                j = i + 1
                while j < len(lines) and (not lines[j].strip() or lines[j].startswith(indent)):
                    j += 1
                out.append((f, j, indent))
    return out


def cpp_targets(root):
    """Классы C++: (заголовок, строка после 'public:', имя класса, .cpp с определениями)."""
    out = []
    for h in list(root.rglob("*.h")) + list(root.rglob("*.hpp")):
        lines = h.read_text(errors="ignore").splitlines()
        cls = None
        for i, line in enumerate(lines):
            m = re.match(r"^\s*class\s+(\w+)\b(?!.*;)", line)
            if m:
                cls = m.group(1)
            if cls and re.match(r"^\s*public:\s*$", line):
                cpps = [c for c in root.rglob("*.cpp") if re.search(rf"\b{cls}::", c.read_text(errors="ignore"))]
                if cpps:
                    out.append((h, i + 1, cls, cpps[0]))
                cls = None
    return out


def cs_targets(root):
    """Классы C#: (файл, номер строки закрывающей скобки класса, отступ)."""
    out = []
    for f in root.rglob("*.cs"):
        if f.name.endswith((".Designer.cs", ".g.cs")):
            continue
        lines = f.read_text(errors="ignore").splitlines()
        for i, line in enumerate(lines):
            m = re.match(r"^(\s*)(public |internal |private )?(static |sealed |partial |abstract )*class \w+", line)
            if not m:
                continue
            indent = m.group(1)
            for j in range(i + 1, len(lines)):
                if lines[j] == indent + "}":
                    out.append((f, j, indent + "    "))
                    break
    return out


def append_cpp(cpp, text):
    """Добавляет определение в конец .cpp, но внутрь namespace, если файл в нём."""
    src = cpp.read_text(errors="ignore").rstrip("\n")
    if re.search(r"^namespace\s+\w+", src, re.M) and src.endswith("}"):
        src = src[:-1].rstrip("\n") + "\n" + text + "\n}"
    else:
        src += "\n" + text
    cpp.write_text(src + "\n")


def insert(path, at, text):
    lines = path.read_text(errors="ignore").splitlines()
    lines[at:at] = text.splitlines()
    path.write_text("\n".join(lines) + "\n")


def mutate(root, lang, kind, name, rnd):
    """Вставляет мутацию; возвращает список имён, которые должен найти детектор, или None."""
    if lang in GENERIC:
        return generic_mutate(root, lang, kind, name, rnd)
    if lang == "py":
        targets = py_targets(root)
        if not targets:
            return None
        f, at, ind = rnd.choice(targets)
        n = snake(name)
        if kind == "chain":
            helper = n + "_part"
            body = (f"\n{ind}def {helper}(self):\n{ind}    return str(self)\n"
                    f"\n{ind}def {n}(self):\n{ind}    return self.{helper}().strip()\n")
            insert(f, at, body)
            return [n, helper]
        deco = f"{ind}@property\n" if kind == "decorated" else ""
        insert(f, at, f"\n{deco}{ind}def {n}(self):\n{ind}    return str(self).strip()\n")
        return [n]
    if lang == "cpp":
        targets = cpp_targets(root)
        if not targets:
            return None
        h, at, cls, cpp = rnd.choice(targets)
        if kind == "chain":
            helper = name + "Part"
            insert(h, at, f"    int {name}() const;\n    int {helper}() const;")
            append_cpp(cpp, f"\nint {cls}::{helper}() const\n{{\n    return 1;\n}}\n"
                            f"\nint {cls}::{name}() const\n{{\n    return {helper}() + 1;\n}}")
            return [name, helper]
        attr = "[[nodiscard]] " if kind == "decorated" else ""
        insert(h, at, f"    {attr}int {name}() const;")
        append_cpp(cpp, f"\nint {cls}::{name}() const\n{{\n    return 0;\n}}")
        return [name]
    if lang == "cs":
        targets = cs_targets(root)
        if not targets:
            return None
        f, at, ind = rnd.choice(targets)
        n = name[0].upper() + name[1:]
        if kind == "chain":
            helper = n + "Part"
            insert(f, at, f"\n{ind}private int {helper}()\n{ind}{{\n{ind}    return 1;\n{ind}}}\n"
                          f"\n{ind}public int {n}()\n{ind}{{\n{ind}    return {helper}() + 1;\n{ind}}}")
            return [n, helper]
        attr = f"{ind}[Obsolete]\n" if kind == "decorated" else ""
        insert(f, at, f"\n{attr}{ind}public int {n}()\n{ind}{{\n{ind}    return 0;\n{ind}}}")
        return [n]
    return None


# Шаблоны для остальных языков: функция в конце файла (или перед последней «}» для Java, C#, Scala).
# {n} — имя, {h} — имя помощника в цепочке, {call} — тело, которое вызывает помощника.
GENERIC = {
    "js": ("js", "camel", "function {n}() {{\n  return {body};\n}}", "/** @deprecated */", False),
    "ts": ("ts", "camel", "function {n}(): number {{\n  return {body};\n}}", "/** @deprecated */", False),
    "go": ("go", "camel", "func {n}() int {{\n\treturn {body}\n}}", "//go:noinline", False),
    "rust": ("rs", "snake", "fn {n}() -> i32 {{\n    {body}\n}}", "#[inline]", False),
    "kotlin": ("kt", "camel", "fun {n}(): Int {{\n    return {body}\n}}", "@Deprecated(\"old\")", False),
    "swift": ("swift", "camel", "func {n}() -> Int {{\n    return {body}\n}}", "@discardableResult", False),
    "php": ("php", "camel", "function {n}(): int\n{{\n    return {body};\n}}", "#[Deprecated]", False),
    "ruby": ("rb", "snake", "def {n}\n  {body}\nend", "", False),
    "scala": ("scala", "camel", "  def {n}(): Int = {{\n    {body}\n  }}", "  @deprecated", True),
    "dart": ("dart", "camel", "int {n}() {{\n  return {body};\n}}", "@deprecated", False),
    "c": ("c", "snake", "int {n}(void)\n{{\n    return {body};\n}}", "static inline", False),
    "java": ("java", "camel", "    static int {n}() {{\n        return {body};\n    }}", "    @Deprecated", True),
}


def name_style(name, style):
    return snake(name) if style == "snake" else name


def generic_mutate(root, lang, kind, name, rnd):
    ext, style, tpl, deco, inside = GENERIC[lang]
    files_ = [f for f in root.rglob(f"*.{ext}") if not scan.is_test_file(f)]
    if not files_:
        return None
    f = rnd.choice(files_)
    n = name_style(name, style)
    blocks = []
    if kind == "chain":
        h = n + ("_part" if style == "snake" else "Part")
        call = f"{h}() + 1" if lang != "ruby" else f"{h} + 1"
        blocks.append(tpl.format(n=h, body="1"))
        blocks.append(tpl.format(n=n, body=call))
        expected = [n, h]
    else:
        text = tpl.format(n=n, body="0")
        if kind == "decorated" and deco:
            text = (deco + " " + text) if lang == "c" else (deco + "\n" + text)
        blocks.append(text)
        expected = [n]
    add = "\n\n".join(blocks)
    src = f.read_text(errors="ignore").rstrip("\n")
    if inside:
        cut = src.rfind("}")
        if cut < 0:
            return None
        src = src[:cut].rstrip("\n") + "\n\n" + add + "\n" + src[cut:]
    elif lang == "php" and src.rstrip().endswith("?>"):
        cut = src.rfind("?>")
        src = src[:cut] + add + "\n" + src[cut:]
    else:
        src += "\n\n" + add
    f.write_text(src + "\n")
    return expected


def scan_path():
    """Какой scan.py проверяем: по умолчанию текущий, для истории — версия из старого коммита."""
    return os.environ.get("STYLE_REVIEW_SCAN", str(ROOT / "skill" / "scan.py"))


def unused_names(root):
    """Все находки сканера как набор ключей: имена, «имя(N арг.)» для перегрузок, UNREACH для маркера."""
    out = subprocess.run([sys.executable, scan_path(), str(root)],
                         capture_output=True, text=True).stdout
    keys = set()
    for l in out.splitlines():
        if any(t in l for t in ("[не вызывается]", "[проверь вызовы]", "[только запись]", "[перегрузка не вызывается]")):
            keys.add(l.split()[0])
        if "[недостижимо" in l and "deadMarker" in l:
            keys.add("UNREACH")
    return keys


DEAD = {
    "py": ("py", 'def {n}():\n    return 0\n    print("deadMarker")', False),
    "js": ("js", 'function {n}() {{\n  return 0;\n  console.log("deadMarker");\n}}', False),
    "ts": ("ts", 'function {n}(): number {{\n  return 0;\n  console.log("deadMarker");\n}}', False),
    "java": ("java", '    static int {n}() {{\n        return 0;\n        System.out.println("deadMarker");\n    }}', True),
    "cs": ("cs", '    public static int {n}()\n    {{\n        return 0;\n        Console.WriteLine("deadMarker");\n    }}', True),
    "cpp": ("cpp", 'int {n}()\n{{\n    return 0;\n    puts("deadMarker");\n}}', False),
    "c": ("c", 'int {n}(void)\n{{\n    return 0;\n    puts("deadMarker");\n}}', False),
    "go": ("go", 'func {n}() int {{\n\treturn 0\n\tprintln("deadMarker")\n}}', False),
    "rust": ("rs", 'fn {n}() -> i32 {{\n    return 0;\n    println!("deadMarker");\n}}', False),
    "kotlin": ("kt", 'fun {n}(): Int {{\n    return 0\n    println("deadMarker")\n}}', False),
    "swift": ("swift", 'func {n}() -> Int {{\n    return 0\n    print("deadMarker")\n}}', False),
    "php": ("php", 'function {n}()\n{{\n    return 0;\n    echo "deadMarker";\n}}', False),
    "ruby": ("rb", 'def {n}\n  return 0\n  puts "deadMarker"\nend', False),
    "scala": ("scala", '  def {n}(): Int = {{\n    return 0\n    println("deadMarker")\n  }}', True),
    "dart": ("dart", "int {n}() {{\n  return 0;\n  print('deadMarker');\n}}", False),
}


def add_to_file(f, text, inside, lang):
    src = f.read_text(errors="ignore").rstrip("\n")
    if inside:
        cut = src.rfind("}")
        if cut < 0:
            return False
        src = src[:cut].rstrip("\n") + "\n\n" + text + "\n" + src[cut:]
    elif lang == "cpp" and re.search(r"^namespace\s+\w+", src, re.M) and src.endswith("}"):
        src = src[:-1].rstrip("\n") + "\n\n" + text + "\n}"
    else:
        src += "\n\n" + text
    f.write_text(src + "\n")
    return True


def mutate_extra(root, lang, kind, name, rnd):
    """Мутации раунда 4: недостижимая строка, поле только на запись, перегрузка без вызовов."""
    if kind == "unreachable":
        ext, tpl, inside = DEAD[lang]
        pool = [f for f in root.rglob(f"*.{ext}") if not scan.is_test_file(f)]
        if lang == "cpp":
            pool = [f for f in pool]
        if not pool:
            return None
        n = snake(name) if lang in {"py", "rust", "ruby", "c"} else name
        return ["UNREACH", n] if add_to_file(rnd.choice(pool), tpl.format(n=n), inside, lang) else None
    if kind == "field":
        marker = "cache_marker" if lang == "py" else "cacheMarker"
        if lang == "py":
            for f in root.rglob("*.py"):
                lines = f.read_text(errors="ignore").splitlines()
                for i, l in enumerate(lines):
                    m = re.match(r"^(\s*)def __init__\(self", l)
                    if m and l.rstrip().endswith(":"):
                        lines.insert(i + 1, m.group(1) + "    self." + marker + " = {}")
                        f.write_text("\n".join(lines) + "\n")
                        return [marker]
        if lang in {"js", "ts"}:
            for f in list(root.rglob("*.js")) + list(root.rglob("*.ts")):
                lines = f.read_text(errors="ignore").splitlines()
                for i, l in enumerate(lines):
                    m = re.match(r"^(\s*)constructor\(.*\{\s*$", l)
                    if m:
                        lines.insert(i + 1, m.group(1) + "  this." + marker + " = {};")
                        f.write_text("\n".join(lines) + "\n")
                        return [marker]
        if lang in {"java", "cs"}:
            for f in root.rglob("*." + lang):
                lines = f.read_text(errors="ignore").splitlines()
                for i, l in enumerate(lines):
                    if re.match(r"^(public\s+)?(final\s+)?class\s+\w+", l):
                        j = i + 1 if l.rstrip().endswith("{") else i + 2
                        lines.insert(j, "    private int " + marker + " = 0;")
                        f.write_text("\n".join(lines) + "\n")
                        return [marker]
        if lang == "cpp":
            for f in list(root.rglob("*.h")) + list(root.rglob("*.hpp")):
                lines = f.read_text(errors="ignore").splitlines()
                for i, l in enumerate(lines):
                    if re.match(r"^\s*private:\s*$", l):
                        lines.insert(i + 1, "    int " + marker + " = 0;")
                        f.write_text("\n".join(lines) + "\n")
                        return [marker]
        return None
    if kind == "overload" and lang in {"cpp", "java", "cs"}:
        exts = {"cpp": ("h", "hpp"), "java": ("java",), "cs": ("cs",)}[lang]
        files_ = [f for e in exts for f in root.rglob("*." + e) if not scan.is_test_file(f)]
        rnd.shuffle(files_)
        for f in files_:
            lines = f.read_text(errors="ignore").splitlines()
            for i, l in enumerate(lines):
                fn = scan.declared_name(l, f.suffix.lower())
                if not fn or fn in ("main", "Main") or not l[:1].isspace():
                    continue
                m = re.match(r"^(\s*)(.*?\b" + re.escape(fn) + r")\s*\(([^()]*)\)", l)
                if not m:
                    continue
                params = m.group(3).strip()
                arity = 0 if not params or params == "void" else params.count(",") + 1
                extra = (params + ", " if params and params != "void" else "") + "int extraFlag"
                mods = "public " if lang == "cs" else ""
                new = f"{m.group(1)}{mods}int {fn}({extra}) {{ return 0; }}"
                lines.insert(i + 1, new)
                f.write_text("\n".join(lines) + "\n")
                return [f"{fn}({arity + 1}"]
        return None
    return None


def run(per_case=2, seed=1, out="/tmp/srbench"):
    """Прогон мутационного бенчмарка. Возвращает список результатов по мутациям и чистым проектам."""
    rnd = random.Random(seed)
    out = Path(out)
    cases = json.loads((ROOT / "bench" / "cases.json").read_text())
    results = []
    for case in cases:
        src = Path(case["path"]).expanduser()
        if not src.exists():
            print(f"нет проекта: {src}")
            continue
        clean = out / case["id"] / "clean"
        copy_project(src, clean)
        base = unused_names(clean)
        words = all_words(clean)
        plain = [n for n in PLAIN_NAMES if n not in words and snake(n) not in words]
        colliding = [n for n in COLLIDING_NAMES if n in words or snake(n) in words]
        kinds = ["plain"] * per_case + ["collide", "chain", "decorated", "unreachable", "field", "overload"]
        for k, kind in enumerate(kinds):
            pool = colliding if kind == "collide" else [n for n in plain if n != locals().get("name")]
            if not pool:
                continue
            name = rnd.choice(pool)
            mdir = out / case["id"] / f"m{k}-{kind}"
            if mdir.exists():
                shutil.rmtree(mdir)
            shutil.copytree(clean, mdir)
            if kind in ("unreachable", "field", "overload"):
                expected = mutate_extra(mdir, case["lang"], kind, name, rnd)
            else:
                expected = mutate(mdir, case["lang"], kind, name, rnd)
            if not expected:
                shutil.rmtree(mdir)
                continue
            found = unused_names(mdir)
            hit = [e for e in expected if e in found or any(k.startswith(e) for k in found)]
            new_fp = sorted(k for k in found - base - set(expected) if not any(k.startswith(e) for e in expected))
            results.append({"case": case["id"], "lang": case["lang"], "kind": kind, "expected": expected,
                            "hit": hit, "new_false_positives": new_fp})
        results.append({"case": case["id"], "lang": case["lang"], "kind": "clean", "baseline": sorted(base)})
    (out / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=1))
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="/tmp/srbench")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--per-case", type=int, default=3)
    args = ap.parse_args()
    results = run(args.per_case, args.seed, args.out)
    summary = {}
    for r in results:
        if r["kind"] == "clean":
            continue
        key = (r["lang"], r["kind"])
        s = summary.setdefault(key, [0, 0, 0])
        s[0] += len(r["hit"])
        s[1] += len(r["expected"])
        s[2] += len(r["new_false_positives"])
    print(f"{'язык':5} {'мутация':8} {'найдено':>9} {'новых ложных':>13}")
    for (lang, kind), (h, e, fp) in sorted(summary.items()):
        print(f"{lang:5} {kind:8} {h:>4}/{e:<4} {fp:>13}")
    expected_path = ROOT / "bench" / "expected.json"
    if expected_path.exists():
        expected = json.loads(expected_path.read_text())
        for r in results:
            if r["kind"] == "clean" and r["case"] in expected:
                was, now = set(expected[r["case"]]), set(r["baseline"])
                if was != now:
                    print(f"  ИЗМЕНИЛСЯ ЭТАЛОН {r['case']}: пропало {sorted(was - now)}, появилось {sorted(now - was)}")
    for r in results:
        if r["kind"] != "clean" and (len(r["hit"]) < len(r["expected"]) or r["new_false_positives"]):
            print(f"  промах/шум: {r['case']} {r['kind']} ожидали {r['expected']} нашли {r['hit']} "
                  f"лишнее {r['new_false_positives']}")


if __name__ == "__main__":
    main()
