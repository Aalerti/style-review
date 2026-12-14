#!/usr/bin/env python3
"""Извлекает текст из файлов работы и ищет шаблонные и неиспользуемые места.

Использование: scan.py <файл или папка> [...]
Поддерживает .txt .md .tex .docx .pptx .pdf и исходный код (Python, C/C++, C#, Java, JS/TS).
Печатает:
  файл: статистика
    файл:строка  [категория]  фрагмент
и в конце раздел «Неиспользуемое» — функции и методы, на которые нет ни одной ссылки.
"""
import html
import re
import subprocess
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

C_LIKE = {".c", ".cpp", ".cc", ".cxx", ".h", ".hpp", ".hh", ".cs", ".java", ".js", ".ts",
          ".tsx", ".jsx", ".go", ".rs", ".kt", ".swift", ".php"}
CODE_EXT = C_LIKE | {".py", ".rb", ".sql"}
TEXT_EXT = {".txt", ".md", ".tex", ".rst"}
SKIP_DIRS = {".git", "node_modules", "venv", ".venv", "env", "__pycache__", "target", "build",
             "dist", ".idea", ".vs", ".vscode", "bin", "obj", "third_party", "vendor",
             "site-packages", "migrations"}
SKIP_DIR_PREFIX = ("cmake-build",)

TEXT_PATTERNS = [
    ("штамп", r"\bважно (отметить|подчеркнуть|понимать)\b"),
    ("штамп", r"\bстоит (отметить|подчеркнуть)\b"),
    ("штамп", r"\bв современном мире\b"),
    ("штамп", r"\bв (сегодняшн|нынешн)\w+ (мире|реалиях)\b"),
    ("штамп", r"\bиграет (ключевую|важную|решающую) роль\b"),
    ("штамп", r"\b(является|становится) (неотъемлемой|ключевой) частью\b"),
    ("штамп", r"\bоткрывает (новые )?(горизонты|возможности)\b"),
    ("штамп", r"\bне просто\b.{0,60}\bа\b"),
    ("штамп", r"\bдавайте (рассмотрим|разберёмся|разберемся)\b"),
    ("штамп", r"\bуникальн\w+ возможност"),
    ("штамп", r"\b(комплексн|всесторонн)\w+ (подход|анализ)\b"),
    ("штамп", r"\bбесшовн\w+"),
    ("штамп", r"\bв заключение,? можно (сказать|отметить)"),
    ("штамп", r"\b(it'?s worth noting|in today'?s (world|fast)|delve into|tapestry|"
              r"plays a (crucial|pivotal|key) role|seamless(ly)?|game[- ]changer)\b"),
    ("оформление", r"^\s*[-*•]?\s*\*\*[^*]{2,40}:\*\*"),     # «**Заголовок:** текст»
    ("оформление", r"[🚀✅✨💡📌🔥🎯⚡👉📊🧠🔍📈]"),
    ("слайды", r"^\s*0[1-9]\s*$"),                           # «01» отдельной строкой
    ("слайды", r"^\s*0[1-9](\s*[.|/—–-]\s*|\s+)(?!\d)\S"),   # «01 Введение», но не «07:00»
    ("слайды", r"^\s*(шаг|step)\s*0?\d\b"),
    ("слайды", r"^\s*спасибо за внимание"),
]

CODE_PATTERNS = [
    ("комментарий", r"(#|//)\s*(Step|Шаг)\s*\d"),
    ("комментарий", r"(#|//)\s*(Initialize|Create|Define|Import|Return|Loop|Check if|Call|Calculate|Increment)\b"),
    ("комментарий", r"(#|//)\s*(Инициализ|Создаём|Создаем|Определяем|Импорт|Возвращаем|Проходим|Увеличиваем)"),
    ("комментарий", r"(#|//|\*).*\b(robust|comprehensive|elegant|seamless)\b"),
    ("комментарий", r"(#|//|\*).*[🚀✅✨💡📌🔥🎯⚡👉]"),
    ("комментарий", r"(@brief|@param|@return|@file|@class\b|<summary>|^\s*///)"),
    ("обработка ошибок", r"except Exception( as \w+)?:|except:\s*$"),
    ("обработка ошибок", r"catch\s*\(\s*(\.\.\.|const std::exception\s*&|Exception\s+\w+|std::exception)"),
    ("вывод", r"(print\(|cout\s*<<|cerr\s*<<|Console\.Write\w*\(|console\.(log|error)\().*"
              r"(✅|❌|🚀|\[INFO\]|\[ERROR\]|Error:|Success)"),
    ("лишнее", r"^\s*(from typing import|import logging)\b"),
    ("лишнее", r"\bclass \w*(Manager|Handler|Processor|Factory|Service|Helper|Utils?)\b"),
    ("лишнее", r"^\s*(import argparse|from argparse|import click|import typer)\b"),
    ("лишнее", r"^\s*(from abc import|from dataclasses import|from enum import|from functools import)"),
    ("лишнее", r"\b(os\.getenv|os\.environ|load_dotenv|configparser)\b"),
    ("лишнее", r"\[\[nodiscard\]\]|\bnoexcept\b"),
    ("лишнее", r"\bstd::(make_unique|make_shared|optional|variant)\b"),
]

EXTRA_FILES = re.compile(r"^(Dockerfile|docker-compose\.ya?ml|Makefile|setup\.py|pyproject\.toml|"
                         r"\.env(\.example)?|config\.(ya?ml|json|ini)|\.pre-commit-config\.yaml|"
                         r"CONTRIBUTING\.md|LICENSE|CHANGELOG\.md)$", re.I)

KEYWORDS = {"if", "for", "while", "switch", "return", "sizeof", "catch", "else", "do", "new",
            "delete", "throw", "using", "case", "typeof", "nameof", "lock", "foreach", "when",
            "assert", "static_assert", "decltype", "alignof", "defined", "elif", "with", "and",
            "or", "not", "in", "is", "await", "yield", "operator", "template", "typename"}

# имена, которые вызывает рантайм или фреймворк, а не код проекта
FRAMEWORK_NAMES = {
    "main", "Main", "setUp", "tearDown", "setUpClass", "tearDownClass", "run", "handle",
    "get", "post", "put", "patch", "delete", "dispatch", "get_queryset", "get_object",
    "get_context_data", "form_valid", "form_invalid", "get_success_url", "save", "clean",
    "has_permission", "has_object_permission", "perform_create", "perform_update", "ready",
    "ToString", "Equals", "GetHashCode", "Dispose", "CompareTo", "Compare", "Invoke",
    "OnPaint", "OnLoad", "InitializeComponent", "Configure", "ConfigureServices",
    "toString", "equals", "hashCode", "compareTo", "paintComponent", "actionPerformed",
    "forward", "__init__", "begin", "end", "size", "swap", "hash", "what",
}

PY_DEF = re.compile(r"^\s*(?:async\s+)?def\s+(\w+)\s*\(")
C_MODIFIERS = (r"(?:(?:public|private|protected|internal|static|virtual|inline|explicit|constexpr|"
               r"override|async|sealed|abstract|extern|friend|final|unsafe|partial|export|const|"
               r"unsigned|signed|volatile)\s+)*")
NOT_TYPES = {"return", "throw", "new", "delete", "else", "co_return", "case", "goto", "await",
             "typedef", "using", "namespace", "yield", "not", "and", "or", "sizeof"}
C_DECL = re.compile(r"^\s*" + C_MODIFIERS +
                    r"([\w:<>,\[\]\*&\?\.]+(?:\s*<[^()]*>)?)\s+[\*&]*\s*((?:\w+::)*)(~?\w+)\s*\(")
C_CTOR = re.compile(r"^\s*((?:\w+::)+)(~?\w+)\s*\(")


def clean_c_line(line):
    line = re.sub(r"\[\[[^\]]*\]\]\s*", "", line)          # [[nodiscard]]
    line = re.sub(r"^\s*\[[A-Za-z][^\]]*\]\s*", "", line)  # [HttpGet] в C#
    line = re.sub(r"^\s*template\s*<[^>]*>\s*", "", line)
    return line


CPP_SOURCE = {".c", ".cpp", ".cc", ".cxx"}


def c_declared_name(line, ext=".h"):
    """Имя функции, которую объявляет или определяет строка C-подобного языка, иначе None."""
    if ext in CPP_SOURCE and line[:1].isspace():
        return None  # в .cpp определения функций пишут без отступа, с отступом — переменные
    line = clean_c_line(line)
    m = C_DECL.match(line)
    if m:
        typ, qual, name = m.group(1), m.group(2), m.group(3)
        if typ in NOT_TYPES or name in KEYWORDS or typ in KEYWORDS or not re.match(r"[A-Za-z_]", typ):
            return None
        if qual.startswith("std::"):
            return None
        return name
    m = C_CTOR.match(line)
    if m and m.group(1).split("::")[-2] == m.group(2).lstrip("~"):
        return m.group(2)  # только конструктор Class::Class(
    return None


def strip_line_comment(line, ext):
    if ext == ".py":
        return re.sub(r"#.*", "", line)
    return re.sub(r"//.*", "", line)


def is_comment(line, ext):
    s = line.strip()
    if ext == ".py":
        return s.startswith("#")
    return s.startswith("//") or s.startswith("/*") or s.startswith("* ") or s == "*"


def read_docx(p):
    with zipfile.ZipFile(p) as z:
        xml = z.read("word/document.xml").decode("utf8")
    paras = re.findall(r"<w:p[ >].*?</w:p>", xml, re.S)
    return [html.unescape("".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", x))) for x in paras]


def read_pptx(p):
    lines = []
    with zipfile.ZipFile(p) as z:
        slides = sorted((n for n in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)),
                        key=lambda n: int(re.search(r"(\d+)", n.split("/")[-1]).group(1)))
        for i, name in enumerate(slides, 1):
            xml = z.read(name).decode("utf8")
            lines.append(f"=== слайд {i} ===")
            for para in re.findall(r"<a:p>.*?</a:p>", xml, re.S):
                t = html.unescape("".join(re.findall(r"<a:t>([^<]*)</a:t>", para)))
                if t.strip():
                    lines.append(t)
    return lines


def read_pdf(p):
    out = subprocess.run(["pdftotext", "-layout", str(p), "-"], capture_output=True, text=True)
    return out.stdout.splitlines()


def extract(p):
    ext = p.suffix.lower()
    if ext == ".docx":
        return read_docx(p), "text"
    if ext == ".pptx":
        return read_pptx(p), "text"
    if ext == ".pdf":
        return read_pdf(p), "text"
    if ext in TEXT_EXT:
        return p.read_text(errors="ignore").splitlines(), "text"
    if ext in CODE_EXT:
        return p.read_text(errors="ignore").splitlines(), "code"
    return None, None


def files(paths):
    for arg in paths:
        p = Path(arg).expanduser()
        if p.is_dir():
            for f in sorted(p.rglob("*")):
                rel = f.relative_to(p).parts
                if (f.is_file() and not SKIP_DIRS & set(rel)
                        and not any(x.startswith(SKIP_DIR_PREFIX) for x in rel)):
                    yield f
        elif p.is_file():
            yield p


def text_stats(name, lines):
    body = [l for l in lines if not l.startswith("=== слайд")]
    words = " ".join(body).split()
    sents = [s for s in re.split(r"[.!?]+\s", " ".join(body)) if len(s.split()) > 2]
    if not sents:
        return
    avg = len(words) / len(sents)
    long_ = sum(1 for s in sents if len(s.split()) > 25)
    bullets = sum(1 for l in body if re.match(r"^\s*([-•*]|\d+[.)])\s", l))
    bold = sum(l.count("**") // 2 for l in body)
    print(f"{name}: предложений {len(sents)}, в среднем {avg:.0f} слов, "
          f"длиннее 25 слов: {long_}, строк-пунктов: {bullets}, выделений жирным: {bold}")


def code_stats(name, lines, ext):
    code = [l for l in lines if l.strip()]
    comments = [l for l in code if is_comment(l, ext)]
    funcs = sum(1 for l in lines if declared_name(l, ext))
    classes = sum(1 for l in lines if re.match(r"\s*(public |internal |private |static |abstract |sealed )*"
                                               r"(class|interface|struct|enum)\s+\w", l))
    if code:
        print(f"{name}: строк кода {len(code)}, функций {funcs}, классов {classes}, "
              f"комментариев {len(comments)} ({100 * len(comments) // len(code)}%)")


def decorators(lines, i):
    """Декораторы над строкой i (нумерация с 1)."""
    found = []
    j = i - 2
    while j >= 0 and lines[j].strip().startswith("@"):
        found.append(lines[j].strip())
        j -= 1
    return found


def is_test_file(f):
    return (f.name.startswith("test_") or f.name.endswith("_test.py") or f.name == "conftest.py"
            or bool({"tests", "test"} & set(f.parts)))


def declared_name(line, ext, decos=()):
    if ext == ".py":
        m = PY_DEF.match(line)
        if not m:
            return None
        if any("." in d or "(" in d for d in decos):
            return None  # @app.route(...), @pytest.fixture, @field_validator(...) — вызывает фреймворк
        return m.group(1)
    if ext in C_LIKE and not re.match(r"\s*#", line):
        if re.search(r"\b(override|virtual)\b|\boperator\b", line):
            return None
        return c_declared_name(line, ext)
    return None


# ссылки на функцию: вызов name(, обращение .name / ->name / ::name / &name, передача name аргументом
USE = re.compile(r"\b([A-Za-z_]\w*)\s*\(|(\.|->|::|&)\s*([A-Za-z_]\w*)\b"
                 r"|[(,=:\[{]\s*([A-Za-z_]\w*)\s*(?=[,)\]};]|$)")
# объявление переменной или параметра с таким именем: тогда голое упоминание — это переменная
VAR_DECL = r"(?:\b(?!return\b|throw\b|case\b|else\b)[\w:<>\*&\]\[]+\s+[\*&]?|^\s*){name}\s*(?:=(?!=)|;|\{{|,|\)|:)"
# файлы, которые сами не проверяем, но в них бывают ссылки на функции: разметка, конфиги, ноутбуки
REF_EXT = {".axaml", ".xaml", ".ui", ".html", ".jinja", ".jinja2", ".j2", ".toml", ".cfg", ".ini",
           ".yaml", ".yml", ".json", ".ipynb", ".xml", ".qml", ".vue", ".svelte", ".cmake"}


def body_end(lines, i, ext):
    """Последняя строка тела функции, объявленной в строке i (с 1); None, если это прототип."""
    if ext == ".py":
        indent = len(lines[i - 1]) - len(lines[i - 1].lstrip())
        j = i
        while j < len(lines) and (not lines[j].strip() or len(lines[j]) - len(lines[j].lstrip()) > indent):
            j += 1
        return j
    depth, opened = 0, False
    for j in range(i - 1, min(len(lines), i + 400)):
        code = strip_line_comment(lines[j], ext)
        if not opened and ";" in code and "{" not in code:
            return None
        depth += code.count("{") - code.count("}")
        opened = opened or "{" in code
        if opened and depth <= 0:
            return j + 1
    return None


# имена, которые часто есть у типов стандартной библиотеки: вызов obj.size() не доказывает, что вызван наш метод
COMMON_NAMES = {"value", "size", "count", "index", "find", "clear", "empty", "insert", "erase", "append",
                "extend", "update", "copy", "sort", "reverse", "length", "contains", "at", "result",
                "total", "data", "items", "keys", "values", "get", "set", "add", "remove", "push", "pop",
                "front", "back", "first", "last", "next", "close", "open", "read", "write", "format",
                "split", "join", "replace", "strip", "lower", "upper", "toString", "Count", "Add",
                "Remove", "Contains", "Clear", "IndexOf", "Find", "Sort", "Length", "Value", "Insert"}


def find_unused(code_files, ref_files=()):
    """Функции и методы, на которые нет ссылок, кроме объявлений и других неиспользуемых функций."""
    decl = defaultdict(list)
    is_method = defaultdict(bool)
    sources = {}
    owners = {}  # (файл, строка) -> имя функции, внутри которой строка
    for f in code_files:
        ext = f.suffix.lower()
        lines = f.read_text(errors="ignore").splitlines()
        sources[f] = lines
        owner = [None] * (len(lines) + 2)
        for i, line in enumerate(lines, 1):
            if is_comment(line, ext):
                continue
            name = declared_name(line, ext, decorators(lines, i))
            if not name:
                continue
            if not is_test_file(f):
                decl[name].append((f, i))
                if ext == ".py" and line[:1].isspace():
                    is_method[name] = True
            end = body_end(lines, i, ext)
            for j in range(i + 1, (end or i) + 1):
                owner[j] = name  # вложенные функции перезапишут внешнюю
        owners[f] = owner
    all_code = "\n".join("\n".join(l) for l in sources.values())
    c_code = "\n".join("\n".join(l) for f, l in sources.items() if f.suffix.lower() != ".py")
    py_code = "\n".join("\n".join(l) for f, l in sources.items() if f.suffix.lower() == ".py")
    varlike = set()
    for n in decl:
        e = re.escape(n)
        if (re.search(VAR_DECL.format(name=e), c_code, re.M)
                or re.search(rf"^\s*{e}\s*(=(?!=)|:)|\bfor\s+{e}\s+in\b|\bdef \w+\([^)]*\b{e}\b", py_code, re.M)):
            varlike.add(n)
    refs = defaultdict(set)  # имя -> функции, из которых на него ссылаются (None — код вне функций)
    classes = set()
    for f, lines in sources.items():
        ext = f.suffix.lower()
        for i, line in enumerate(lines, 1):
            if is_comment(line, ext):
                continue
            code = strip_line_comment(line, ext)
            classes.update(re.findall(r"\b(?:class|struct)\s+(\w+)", code))
            own = declared_name(line, ext, decorators(lines, i))
            src = owners[f][i] if own is None else own
            found = []
            if ext == ".py":
                for m in re.finditer(r"(\.)?\b([A-Za-z_]\w*)\b(\s*\()?", code):
                    w = m.group(2)
                    if w not in decl or w == own:
                        continue
                    after_eq = re.search(r"=\s*$", code[:m.start()]) is not None  # f(x=name), y = name
                    if m.group(1) or m.group(3) or (not is_method[w] and (w not in varlike or after_eq)):
                        found.append(w)
                found += re.findall(r"[\"']([A-Za-z_]\w*)[\"']", code)  # getattr(obj, "name")
            else:
                for m in USE.finditer(code):
                    w = m.group(1) or m.group(3) or m.group(4)
                    if not w or w not in decl or w == own:
                        continue
                    if m.group(4) and w in varlike:
                        continue
                    found.append(w)
            for w in found:
                if w in decl:
                    refs[w].add(src)
    for f in ref_files:
        for w in re.findall(r"[A-Za-z_]\w*", f.read_text(errors="ignore")):
            if w in decl:
                refs[w].add(None)
    skip = {n for n in decl if n in FRAMEWORK_NAMES or n in classes or n.startswith("~")
            or (n.startswith("__") and n.endswith("__")) or n.startswith(("test", "Test"))}
    dead = set()
    changed = True
    while changed:  # функция мертва, если её вызывают только мёртвые функции или она сама
        changed = False
        for name in decl:
            if name in dead or name in skip:
                continue
            if all(o is not None and (o in dead or o == name) for o in refs[name]):
                dead.add(name)
                changed = True
    unused = sorted(((n, decl[n]) for n in dead), key=lambda x: (str(x[1][0][0]), x[1][0][1]))
    doubtful = sorted(((n, decl[n]) for n in decl if n in COMMON_NAMES and n not in dead and n not in skip),
                      key=lambda x: (str(x[1][0][0]), x[1][0][1]))
    return unused, doubtful


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    code_files, ref_files = [], []
    for f in files(sys.argv[1:]):
        if f.suffix.lower() in REF_EXT:
            ref_files.append(f)
        if EXTRA_FILES.match(f.name) or "tests" in f.parts:
            print(f"  {f}  [лишний файл?]  проверь, требует ли его задание")
        lines, kind = extract(f)
        if lines is None:
            continue
        ext = f.suffix.lower()
        if kind == "code":
            code_files.append(f)
            code_stats(str(f), lines, ext)
            patterns = CODE_PATTERNS
        else:
            text_stats(str(f), lines)
            patterns = TEXT_PATTERNS
        for i, line in enumerate(lines, 1):
            if kind == "code" and ext != ".py" and re.match(r"\s*#\s*(include|define|pragma|if|endif|else)", line):
                continue
            for cat, rx in patterns:
                if re.search(rx, line, re.I):
                    print(f"  {f.name}:{i}  [{cat}]  {line.strip()[:120]}")
                    break
    unused, doubtful = find_unused(code_files, ref_files)
    if doubtful:
        print("\nПроверь вручную (имя как у метода стандартной библиотеки, ссылки могут быть не на этот метод):")
        for name, where in doubtful:
            places = ", ".join(f"{f.name}:{n}" for f, n in where)
            print(f"  {name}  [проверь вызовы]  {places}")
    if unused:
        print("\nНеиспользуемое (на имя нет ни одной ссылки, кроме объявления; проверь вручную):")
        for name, where in unused:
            places = ", ".join(f"{f.name}:{n}" for f, n in where)
            print(f"  {name}  [не вызывается]  {places}")


if __name__ == "__main__":
    main()
