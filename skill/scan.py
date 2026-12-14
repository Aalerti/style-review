#!/usr/bin/env python3
"""Извлекает текст из файлов работы и ищет шаблонные и неиспользуемые места.

Использование: scan.py <файл или папка> [...]
Поддерживает .txt .md .tex .docx .pptx .pdf и исходный код на 15 языках: Python, JavaScript, TypeScript,
Java, C#, C++, C, Go, Rust, Kotlin, Swift, PHP, Ruby, Dart, Scala.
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

# 15 популярных языков: Python, JavaScript, TypeScript, Java, C#, C++, C, Go, Rust, Kotlin, Swift, PHP, Ruby, Dart, Scala
LANG = {}
for _ext in (".c", ".h"):
    LANG[_ext] = "c"
for _ext in (".cpp", ".cc", ".cxx", ".hpp", ".hh", ".hxx"):
    LANG[_ext] = "cpp"
LANG.update({".java": "java", ".cs": "csharp", ".dart": "dart", ".py": "python", ".rb": "ruby",
             ".js": "js", ".mjs": "js", ".cjs": "js", ".jsx": "js", ".ts": "js", ".tsx": "js",
             ".go": "go", ".rs": "rust", ".kt": "kotlin", ".kts": "kotlin", ".swift": "swift",
             ".php": "php", ".scala": "scala", ".sc": "scala"})
# языки, где имя функции легко спутать с переменной: ссылкой считаем только вызов, обращение через точку
# или передачу аргументом (в остальных — любое упоминание имени)
CALL_REF = {"c", "cpp", "java", "csharp", "dart"}
HASH_COMMENT = {"python", "ruby"}
C_LIKE = {e for e, l in LANG.items() if l in {"c", "cpp", "java", "csharp", "dart"}}
CODE_EXT = set(LANG) | {".sql"}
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
    ("оформление", r"^\s*[-*•]?\s*\*\*[^*]{2,60}[:.]\*\*"),  # «**Заголовок:** текст», «**Термин.** текст»
    ("оформление", r"^\s*[-*•]\s*\*\*[^*]{2,60}\*\*\s*[—–-]"),  # «- **Пункт** — пояснение»
    ("оформление", r"[🚀✅✨💡📌🔥🎯⚡👉📊🧠🔍📈]"),
    ("слайды", r"^\s*0[1-9]\s*$"),                           # «01» отдельной строкой
    ("слайды", r"^\s*0[1-9](\s*[.|/—–-]\s*|\s+)(?!\d)\S"),   # «01 Введение», но не «07:00»
    ("слайды", r"^\s*спасибо за внимание"),
]

COMMENT = r"(#|//|/\*|\*|--)"
CODE_PATTERNS = [
    ("комментарий", COMMENT + r"\s*(Step|Шаг)\s*\d"),
    ("комментарий", COMMENT + r"\s*(Initialize|Create|Define|Import|Return|Loop|Check if|Call|Calculate|Increment|Set up|Get the)\b"),
    ("комментарий", COMMENT + r"\s*(Инициализ|Создаём|Создаем|Определяем|Импорт|Возвращаем|Проходим|Увеличиваем|Получаем|Проверяем, что)"),
    ("комментарий", COMMENT + r".*\b(robust|comprehensive|elegant|seamless|production[- ]ready|best practices?)\b"),
    ("комментарий", COMMENT + r".*[🚀✅✨💡📌🔥🎯⚡👉❌⚠]"),
    ("комментарий", r"(@brief|@param|@returns?|@throws|@file|@class\b|@author|<summary>|^\s*///|^\s*/\*\*)"),
    ("обработка ошибок", r"except Exception( as \w+)?:|except:\s*$|rescue(\s+(StandardError|Exception))?\s*(=>\s*\w+)?\s*$"),
    ("обработка ошибок", r"catch\s*\(\s*(\.\.\.|const std::exception\s*&|\\?(Exception|Throwable|Error)\s+\$?\w+|\w+\s*:\s*(Exception|Throwable|any|unknown)|std::exception|e|err|error|ex)\s*\)"),
    ("обработка ошибок", r"\bcatch\s*\{|case\s+\w+\s*:\s*(Exception|Throwable)\s*=>|\.catch\(\s*\(?\w*\)?\s*=>\s*\{?\s*\}?\s*\)"),
    ("вывод", r"[\"'`][^\"'`]*(✅|❌|🚀|⚠️|🎉|\[INFO\]|\[ERROR\]|\[OK\]|\[SUCCESS\])"),
    ("лишнее", r"\b(class|struct|object|interface|trait|protocol)\s+\w*(Manager|Handler|Processor|Factory|Service|Helper|Utils?|Wrapper|Provider)\b"),
    ("лишнее", r"^\s*(from typing import|import logging|import argparse|from argparse|import click|import typer)\b"),
    ("лишнее", r"^\s*(from abc import|from dataclasses import|from enum import|from functools import)"),
    ("лишнее", r"\b(os\.getenv|os\.environ|load_dotenv|configparser|process\.env|System\.getenv|Environment\.GetEnvironmentVariable|std::env::var)\b"),
    ("лишнее", r"\[\[nodiscard\]\]|\bnoexcept\b|\bstd::(make_unique|make_shared|optional|variant)\b"),
    ("лишнее", r"\b(require\(['\"](yargs|commander|winston|chalk)|from ['\"](yargs|commander|winston|chalk)['\"]|import (picocli|org\.slf4j|java\.util\.logging)|\b(clap|log|env_logger|tracing)::|import (\"flag\"|\"log\"))"),
]

EXTRA_FILES = re.compile(r"^(Dockerfile|docker-compose\.ya?ml|Makefile|setup\.py|pyproject\.toml|"
                         r"\.env(\.example)?|config\.(ya?ml|json|ini)|\.pre-commit-config\.yaml|"
                         r"CONTRIBUTING\.md|LICENSE|CHANGELOG\.md)$", re.I)

KEYWORDS = {"if", "for", "while", "switch", "return", "sizeof", "catch", "else", "do", "new",
            "delete", "throw", "using", "case", "typeof", "nameof", "lock", "foreach", "when",
            "assert", "static_assert", "decltype", "alignof", "defined", "elif", "with", "and",
            "or", "not", "in", "is", "await", "yield", "operator", "template", "typename", "match",
            "guard", "unless", "until", "elsif", "loop", "select", "go", "defer", "fn", "func", "fun",
            "def", "function", "super", "this", "self", "init"}

# имена, которые вызывает рантайм или фреймворк, а не код проекта
FRAMEWORK_NAMES = {"main", "Main", "run", "handle", "toString", "ToString", "equals", "Equals",
                   "hashCode", "GetHashCode", "compareTo", "CompareTo"}
FRAMEWORK_BY_LANG = {
    "python": {"setUp", "tearDown", "setUpClass", "tearDownClass", "get", "post", "put", "patch",
               "delete", "dispatch", "get_queryset", "get_object", "get_context_data", "form_valid",
               "form_invalid", "get_success_url", "save", "clean", "has_permission",
               "has_object_permission", "perform_create", "perform_update", "ready", "forward"},
    "csharp": {"Dispose", "Compare", "Invoke", "OnPaint", "OnLoad", "InitializeComponent", "Configure",
               "ConfigureServices", "OnInitialized", "OnInitializedAsync"},
    "java": {"paintComponent", "actionPerformed", "run", "call", "accept", "apply", "test", "close",
             "iterator", "hasNext", "next", "start", "init", "destroy", "doGet", "doPost"},
    "cpp": {"begin", "end", "size", "swap", "hash", "what"},
    "c": set(),
    "dart": {"build", "createState", "initState", "dispose", "didChangeDependencies", "didUpdateWidget"},
    "js": {"render", "componentDidMount", "componentWillUnmount", "constructor", "connectedCallback",
           "disconnectedCallback", "ngOnInit", "ngOnDestroy", "setup", "mounted", "created", "default"},
    "go": {"init", "String", "Error", "ServeHTTP", "Len", "Less", "Swap", "MarshalJSON", "UnmarshalJSON",
           "Read", "Write", "Close", "Unwrap"},
    "rust": {"fmt", "drop", "from", "into", "default", "eq", "cmp", "partial_cmp", "deref", "deref_mut",
             "next", "clone", "try_from", "from_str", "as_ref", "index", "add", "sub", "mul", "div",
             "neg", "hash", "poll", "serialize", "deserialize"},
    "kotlin": {"onCreate", "onStart", "onResume", "onPause", "onStop", "onDestroy", "onCreateView",
               "onViewCreated", "onBindViewHolder", "onCreateViewHolder", "getItemCount", "invoke",
               "iterator", "hasNext", "next", "compareTo", "close", "run"},
    "swift": {"body", "viewDidLoad", "viewWillAppear", "viewDidAppear", "viewWillDisappear",
              "application", "scene", "makeBody", "encode", "hash", "description", "makeIterator"},
    "php": {"handle", "boot", "register", "up", "down", "rules", "authorize", "index", "show", "store",
            "create", "edit", "update", "destroy", "jsonSerialize", "offsetGet", "offsetSet",
            "offsetExists", "offsetUnset", "getIterator", "count"},
    "ruby": {"initialize", "to_s", "to_str", "inspect", "method_missing", "respond_to_missing?", "each",
             "call", "perform", "index", "show", "new", "create", "edit", "update", "destroy", "<=>",
             "==", "hash", "eql?", "coerce", "to_h", "as_json"},
    "scala": {"apply", "unapply", "update", "receive", "toString"},
}


PY_DEF = re.compile(r"^\s*(?:async\s+)?def\s+(\w+)\s*\(")
C_MODIFIERS = (r"(?:(?:public|private|protected|internal|static|virtual|inline|explicit|constexpr|"
               r"override|async|sealed|abstract|extern|friend|final|unsafe|partial|export|const|"
               r"unsigned|signed|volatile|external|factory|synchronized|native|default|required|new)\s+)*")
NOT_TYPES = {"return", "throw", "new", "delete", "else", "co_return", "case", "goto", "await",
             "typedef", "using", "namespace", "yield", "not", "and", "or", "sizeof"}
C_DECL = re.compile(r"^\s*" + C_MODIFIERS +
                    r"([\w:<>,\[\]\*&\?\.]+(?:\s*<[^()]*>)?)\s+[\*&]*\s*((?:\w+::)*)(~?\w+)\s*\(")
C_CTOR = re.compile(r"^\s*((?:\w+::)+)(~?\w+)\s*\(")
MODS = (r"(?:(?:public|private|protected|internal|open|override|abstract|final|static|inline|suspend|"
        r"operator|infix|tailrec|external|lazy|implicit|sealed|mutating|nonmutating|fileprivate|"
        r"convenience|required|dynamic|class|async|unsafe|const|extern\s+\"\w+\"|pub(?:\([^)]*\))?|"
        r"export|default|readonly|declare|get|set)\s+)*")
DECL = {
    "js": [re.compile(r"^\s*" + MODS + r"function\s*\*?\s*(\w+)\s*[<(]"),
           re.compile(r"^\s*(?:export\s+)?(?:const|let|var)\s+(\w+)\s*(?::[^=]+)?=\s*(?:async\s+)?"
                      r"(?:function\b|\([^)]*\)\s*(?::\s*[^=]+)?=>|\w+\s*=>)"),
           re.compile(r"^\s+" + MODS + r"\*?\s*(\w+)\s*(?:<[^>]*>)?\s*\(.*\)\s*(?::\s*[^{;]+)?\s*\{\s*$"),
           re.compile(r"^\s+" + MODS + r"\*?\s*(\w+)\s*(?:<[^>]*>)?\s*\([^)]*$")],  # параметры на нескольких строках
    "go": [re.compile(r"^func\s+(?:\([^)]*\)\s*)?(\w+)\s*[\[(]")],
    "rust": [re.compile(r"^\s*" + MODS + r"fn\s+(\w+)\s*[<(]")],
    "kotlin": [re.compile(r"^\s*" + MODS + r"fun\s+(?:<[^>]*>\s*)?(?:[\w.<>?]+\.)?(\w+)\s*\(")],
    "swift": [re.compile(r"^\s*(?:@\w+\s+)*" + MODS + r"func\s+(\w+)\s*[<(]")],
    "php": [re.compile(r"^\s*" + MODS + r"function\s+&?(\w+)\s*\(")],
    "ruby": [re.compile(r"^\s*def\s+(?:self\.)?([A-Za-z_]\w*[?!=]?)")],
    "scala": [re.compile(r"^\s*" + MODS + r"def\s+(\w+)\b")],
}


def clean_c_line(line):
    line = re.sub(r"\[\[[^\]]*\]\]\s*", "", line)          # [[nodiscard]]
    line = re.sub(r"^\s*\[[A-Za-z][^\]]*\]\s*", "", line)  # [HttpGet] в C#
    line = re.sub(r"^\s*template\s*<[^>]*>\s*", "", line)
    line = re.sub(r"^\s*@\w+(\([^)]*\))?\s+", "", line)     # @Override в той же строке
    return line


CPP_SOURCE = {".c", ".cpp", ".cc", ".cxx"}


def c_declared_name(line, ext=".h"):
    """Имя функции, которую объявляет или определяет строка C-подобного языка, иначе None."""
    if ext in CPP_SOURCE and line[:1].isspace():
        return None  # в .c/.cpp определения функций пишут без отступа, с отступом — переменные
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
    lang = LANG.get(ext)
    if lang in HASH_COMMENT:
        return re.sub(r"#(?!\{).*", "", line)  # в Ruby "#{x}" — интерполяция, не комментарий
    if lang == "php":
        line = re.sub(r"(^|\s)#(?!\[).*", "", line)
    return re.sub(r"(?<!:)//.*", "", line)  # не трогаем http://


def is_comment(line, ext):
    s = line.strip()
    if LANG.get(ext) in HASH_COMMENT:
        return s.startswith("#") and not s.startswith("#!")
    if LANG.get(ext) == "php" and s.startswith("#") and not s.startswith("#["):
        return True
    return s.startswith(("//", "/*", "* ", "*/")) or s == "*"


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


# Конструкции, которые ИИ ставит намного чаще людей. (категория, регулярка, подсказка)
CONSTRUCTIONS = [
    ("парная связка", r"\bне только\b[^.!?]{1,120}?\bно и\b", "«не только…, но и» — скажи проще или раздели на два предложения"),
    ("парная связка", r"\bкак\b[^.!?,]{1,80},\s*так и\b", "«как…, так и» — обычно хватает «и»"),
    ("парная связка", r"\bс одной стороны\b", "«с одной стороны… с другой» — штамп"),
    ("парная связка", r"\bне просто\b[^.!?]{1,80}?(,|—)\s*а\b", "«не просто X, а Y» — штамп"),
    ("парная связка", r"\bне столько\b[^.!?]{1,80}?\bсколько\b", "«не столько…, сколько» — тяжело читать"),
    ("парная связка", r"[—–]\s*(всё|все) это\b", "«A, B, C — всё это…» — обобщение после перечисления, типично для ИИ"),
    ("парная связка", r"\bи\s+(на|в|для|к|от|с)?\s*[а-яё]+[^,.;:]{0,30},\s*и\s+(на|в|для|к|от|с)\s", "«и на X, и на Y» — парная конструкция"),
    ("канцелярит", r"\b(одн(ой|им|ого)|одн(а|у))\s+из\s+(наиболее|самых|ключевых|важнейших|главных)\b", "«одной из наиболее…» — назови прямо"),
    ("канцелярит", r"\bявля(ется|ются|лся|лась|лись|ясь)\b", "«является» — замени на тире или глагол"),
    ("канцелярит", r"\bпредставля(ет|ют) собой\b", "«представляет собой» — «это»"),
    ("канцелярит", r"\bосуществля\w*", "«осуществляется» — назови действие глаголом"),
    ("канцелярит", r"\bданн(ый|ая|ое|ого|ой|ом|ую)\b", "«данный» — «этот»"),
    ("канцелярит", r"\bв рамках\b", "«в рамках» — «в», «на», «при»"),
    ("канцелярит", r"\b(способству|обеспечива|позволя)(ет|ют)\b", "«способствует/позволяет/обеспечивает» — скажи, что именно происходит"),
    ("канцелярит", r"\b(оказыва(ет|ют)|оказал[аои]?)\s+(\w+\s+)?влияние\b", "«оказывает влияние» — «влияет»"),
    ("канцелярит", r"\b(негативно|положительно|отрицательно)\s+сказыва\w+", "«негативно сказывается» — «вредит», «мешает»"),
    ("канцелярит", r"\bигра(ет|ют|л[аио]?)\s+(\w+\s+)?(роль)\b", "«играет роль» — штамп"),
    ("канцелярит", r"\b(широк\w+ спектр|целый ряд|комплекс мер|ряд (факторов|проблем|преимуществ|причин))\b", "размытое количество — назови конкретно"),
    ("канцелярит", r"\b(в значительной (степени|мере)|в большей (степени|мере)|в той или иной (степени|мере))\b", "размытая оценка"),
    ("вводное", r"\b(важно|стоит|следует|необходимо|нужно) (отметить|подчеркнуть|понимать|учитывать|сказать)\b", "пустое вводное — начни с сути"),
    ("вводное", r"\bнельзя не (отметить|сказать|упомянуть)\b", "пустое вводное"),
    ("вводное", r"\b(в настоящее время|на сегодняшний день|в современном (мире|обществе)|в наши дни|в эпоху)\b", "«в настоящее время» — обычно лишнее"),
    ("вводное", r"(^|[.!?]\s+)(Таким образом|В заключение|Подводя итог\w*|В целом|Итак),", "вывод-штамп в начале предложения"),
    ("связка", r"\b(Тем не менее|Вместе с тем|Кроме того|Более того|Помимо этого|Помимо того|В свою очередь|При этом|Однако)\b", "связка; если их много подряд — текст звучит как ИИ"),
    ("связка", r",?\s+а также\b", "«а также» — часто хватает «и»"),
    ("оценка", r"\b(неотъемлем\w+|ключев\w+|важнейш\w+|значительн\w+|существенн\w+|колоссальн\w+|огромн\w+|уникальн\w+|многогранн\w+|неоценим\w+)\b", "оценочное слово без факта"),
    ("пафос", r"\b(открыва(ет|ют) (новые )?(горизонты|возможности|перспективы)|прочно вош(ёл|ел|ла|ли)|трудно переоценить|(трудно|невозможно|сложно) представить)\b", "пафос"),
]
STRONG = {"парная связка", "вводное", "пафос"}

PARTICIPLE = re.compile(r"\b\w{3,}(ющ|ющ|ящ|ащ|ущ|вш|ш|ем|им|нн|енн|т)(ий|ая|ее|ие|его|ей|ему|им|их|ую|ой|ые|ых|ым|ыми|ими|ем)\b")
PART_STRICT = re.compile(r"\b\w{3,}(ющ|ящ|ащ|ущ|вш|ем|им)(ий|ая|ее|ие|его|ей|ему|им|их|ую|ой|ые|ых|ым|ыми|ими|ем)\b")
RELATIVE = re.compile(r"\b(котор\w+|поскольку|так как|благодаря чему|в результате чего|при котором|в то время как)\b")


def sentences(lines):
    """Предложения текста с номером строки начала. Заголовки, код и таблицы пропускаются."""
    out, buf, start, in_code = [], [], 0, False
    for i, line in enumerate(lines, 1):
        t = line.strip()
        if t.startswith("```"):
            in_code = not in_code
            continue
        if in_code or not t or t.startswith(("#", "|", "=== слайд", "\\")) or re.match(r"^\s*\$", t):
            if buf:
                out.append((start, " ".join(buf)))
                buf = []
            continue
        if re.match(r"^([-*•]|\d+[.)])\s+", t) and buf:
            out.append((start, " ".join(buf)))  # пункт списка — отдельное предложение
            buf = []
        t = re.sub(r"^([-*•]|\d+[.)])\s+", "", t)
        if not buf:
            start = i
        buf.append(t)
    if buf:
        out.append((start, " ".join(buf)))
    result = []
    for ln, para in out:
        for s in re.split(r"(?<=[.!?…])\s+(?=[«\"(A-ZА-ЯЁ0-9])", para):
            if len(s.split()) >= 3:
                result.append((ln, s))
    return result


def analyze_sentence(s):
    words = re.findall(r"[A-Za-zА-Яа-яЁё-]+", s)
    n = len(words)
    reasons, score = [], 0
    commas = s.count(",")
    parts = len(PART_STRICT.findall(s.lower()))
    rel = len(RELATIVE.findall(s.lower()))
    if n > 25:
        reasons.append(f"длинное: {n} слов")
        score += 2 if n > 35 else 1
    if commas >= 4 or (commas >= 3 and parts + rel >= 2):
        reasons.append(f"сложное: запятых {commas}, причастий {parts}, «который/так как» {rel}")
        score += 1
    found = []
    for cat, rx, hint in CONSTRUCTIONS:
        for m in re.finditer(rx, s, re.I):
            found.append((cat, m.group(0).strip(" ,"), hint))
            score += 2 if cat in STRONG else 1
    return n, score, reasons, found


def text_report(name, lines):
    body = [l for l in lines if not l.startswith("=== слайд")]
    sents = sentences(body)
    if not sents:
        return
    lens, flagged, cats = [], [], defaultdict(int)
    first_person = 0
    for ln, s in sents:
        n, score, reasons, found = analyze_sentence(s)
        lens.append(n)
        for cat, _, _ in found:
            cats[cat] += 1
        if re.search(r"\b(я|мне|меня|мной|мой|моя|моё|мои|по-моему|мы с)\b", s, re.I):
            first_person += 1
        if score >= 2 or (score >= 1 and reasons):
            flagged.append((score, ln, s, reasons, found))
    total = len(lens)
    avg = sum(lens) / total
    short = sum(1 for x in lens if x <= 8)
    long_ = sum(1 for x in lens if x > 25)
    words = sum(lens)
    per1000 = 1000 * sum(cats.values()) / max(words, 1)
    bullets = sum(1 for l in body if re.match(r"^\s*([-•*]|\d+[.)])\s", l))
    bold = sum(l.count("**") // 2 for l in body)
    print(f"{name}: предложений {total}, слов {words}, в среднем {avg:.0f} слов в предложении, "
          f"коротких (≤8) {100 * short // total}%, длинных (>25) {100 * long_ // total}%, "
          f"от первого лица {first_person}, пунктов списка {bullets}, жирных {bold}")
    print(f"  шаблонных конструкций: {sum(cats.values())} ({per1000:.0f} на 1000 слов): "
          + ", ".join(f"{k} {v}" for k, v in sorted(cats.items(), key=lambda x: -x[1])))
    text = " ".join(x for _, x in sents).lower()
    parts1000 = 1000 * len(PART_STRICT.findall(text)) / max(words, 1)
    parens = text.count("(") / total
    enums = sum(1 for _, x in sents if x.count(",") >= 3 and not RELATIVE.search(x.lower())) / total
    bold_leads = sum(1 for l in body if re.match(r"^\s*([-*•]\s*|\d+[.)]\s*)?\*\*[^*]{2,60}\*\*", l))
    verdict = ai_style_verdict(per1000, avg, short / total, parts1000, parens, enums, bold_leads)
    print(f"  причастий на 1000 слов: {parts1000:.0f}, скобок на предложение: {parens:.2f}, "
          f"предложений-перечислений: {100 * enums:.0f}%, абзацев и пунктов с жирным началом: {bold_leads}; "
          f"оценка стиля: {verdict}")
    flagged.sort(key=lambda x: (-x[0], x[1]))
    if flagged:
        print(f"  предложения, которые стоит упростить ({len(flagged)}, показаны первые 15):")
    for score, ln, s, reasons, found in flagged[:15]:
        tags = reasons + [f"«{frag}»" for _, frag, _ in found]
        print(f"    {Path(name).name}:{ln}  [{'; '.join(tags)}]  {s[:160]}")


def ai_style_verdict(per1000, avg_len, short_share, parts1000, parens, enums, bold_leads=0):
    """Грубая подсказка, а не детектор авторства. Пороги подобраны на bench/essays (train + holdout1);
    признак «жирное начало абзаца» добавлен в раунде 4 до генерации holdout3."""
    points = 2 if per1000 >= 25 else 1 if per1000 >= 15 else 0
    points += 1 if avg_len >= 12 else 0
    points += 1 if short_share < 0.30 else 0
    points += 1 if parts1000 >= 10 or parens >= 0.07 or enums >= 0.12 or bold_leads >= 5 else 0
    if points >= 3:
        return f"похоже на типичный текст ИИ ({points}/5)"
    if points == 2:
        return f"есть признаки шаблонного стиля ({points}/5)"
    return f"простой живой текст ({points}/5)"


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
    """Декораторы, аннотации и атрибуты над строкой i (нумерация с 1): @x, #[x], [X]."""
    found = []
    j = i - 2
    while j >= 0:
        t = lines[j].strip()
        if t.startswith(("@", "#[")) or (t.startswith("[") and t.endswith("]") and not t.startswith("[[")):
            found.append(t)
            j -= 1
        else:
            break
    return found


# аннотации, которые не значат «функцию вызывает фреймворк»
PASSIVE_ANNOTATIONS = {"staticmethod", "classmethod", "property", "cached_property", "abstractmethod",
                       "Deprecated", "deprecated", "Obsolete", "SuppressWarnings",
                       "Suppress", "JvmStatic", "JvmOverloads", "Nullable", "NonNull", "NotNull",
                       "inline", "allow", "must_use", "cfg", "doc", "inlinable", "discardableResult",
                       "MainActor", "objc", "Synchronized", "Throws", "private", "protected",
                       "visibleForTesting", "pragma", "tailrec", "transient"}


def is_framework_annotation(a, lang):
    """True, если аннотация регистрирует функцию во фреймворке (маршрут, тест, обработчик)."""
    if lang == "python":
        return "." in a or "(" in a  # @app.route(...), @pytest.fixture, @field_validator(...)
    name = re.sub(r"^(@|#\[|\[)", "", a)
    name = re.split(r"[(\]\s]", name, maxsplit=1)[0].split("::")[-1].split(".")[-1]
    if name in PASSIVE_ANNOTATIONS:
        return False
    return True  # @Test, @GetMapping("/x"), #[test], [HttpGet], @IBAction, @Composable …


def is_test_file(f):
    name = f.name.lower()
    return (name.startswith("test_") or re.search(r"(_test|_spec|\.test|\.spec|tests?)\.\w+$", name) is not None
            or name == "conftest.py" or bool({"tests", "test", "spec", "__tests__"} & set(f.parts)))


def declared_name(line, ext, decos=()):
    lang = LANG.get(ext)
    if lang is None:
        return None
    if any(is_framework_annotation(d, lang) for d in decos):
        return None
    if lang == "python":
        m = PY_DEF.match(line)
        return m.group(1) if m else None
    if lang in CALL_REF:
        if re.match(r"\s*#", line) or re.search(r"\b(override|virtual)\b|\boperator\b", line):
            return None
        return c_declared_name(line, ext)
    if re.search(r"\boverride\b", line):
        return None
    for rx in DECL.get(lang, []):
        m = rx.match(line)
        if m and m.group(1) not in KEYWORDS:
            return m.group(1)
    return None


USE = re.compile(r"\b([A-Za-z_]\w*)\s*\(|(\.|->|::|&)\s*([A-Za-z_]\w*)\b"
                 r"|[(,=:\[{]\s*([A-Za-z_]\w*)\s*(?=[,)\]};]|$)")
# объявление переменной или параметра с таким именем: тогда голое упоминание — это переменная
VAR_DECL = r"(?:\b(?!return\b|throw\b|case\b|else\b)[\w:<>\*&\]\[]+\s+[\*&]?|^\s*){name}\s*(?:=(?!=)|;|\{{|,|\)|:)"
# файлы, которые сами не проверяем, но в них бывают ссылки на функции: разметка, конфиги, ноутбуки
REF_EXT = {".axaml", ".xaml", ".ui", ".html", ".jinja", ".jinja2", ".j2", ".toml", ".cfg", ".ini",
           ".yaml", ".yml", ".json", ".ipynb", ".xml", ".qml", ".vue", ".svelte", ".cmake"}


def body_end(lines, i, ext):
    """Последняя строка тела функции, объявленной в строке i (с 1); None, если тела нет или это прототип."""
    lang = LANG.get(ext)
    indent = len(lines[i - 1]) - len(lines[i - 1].lstrip())
    if lang == "python":
        j = i
        while j < len(lines) and (not lines[j].strip() or len(lines[j]) - len(lines[j].lstrip()) > indent):
            j += 1
        return j
    if lang == "ruby":
        for j in range(i, min(len(lines), i + 400)):
            t = lines[j]
            if t.strip() == "end" and len(t) - len(t.lstrip()) == indent:
                return j + 1
        return None
    nxt = next((l for l in lines[i:i + 3] if l.strip()), "")
    if "{" not in strip_line_comment(lines[i - 1], ext) and not nxt.strip().startswith("{"):
        return None  # однострочная функция (= выражение) или прототип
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


TEXT_BLOCK_MARK = {"python": '"""', "java": '"""', "kotlin": '"""', "scala": '"""', "swift": '"""',
                   "csharp": '"""', "dart": "'''", "js": "`", "go": "`"}


def in_text_block(lines, ext):
    """Номера строк (с 1) внутри многострочных строк: SQL, шаблоны, документация."""
    inside, out = False, set()
    mark = TEXT_BLOCK_MARK.get(LANG.get(ext))
    if not mark:
        return out
    for i, line in enumerate(lines, 1):
        if inside:
            out.add(i)
        if line.count(mark) % 2 == 1:
            inside = not inside
    return out


def find_unused(code_files, ref_files=()):
    """Функции и методы, на которые нет ссылок, кроме объявлений и других неиспользуемых функций."""
    decl = defaultdict(list)
    lang_of = defaultdict(set)
    is_method = defaultdict(bool)
    sources = {}
    owners = {}  # (файл, строка) -> имя функции, внутри которой строка
    for f in code_files:
        ext = f.suffix.lower()
        lines = f.read_text(errors="ignore").splitlines()
        sources[f] = lines
        owner = [None] * (len(lines) + 2)
        strings = in_text_block(lines, ext)
        for i, line in enumerate(lines, 1):
            if is_comment(line, ext) or i in strings:
                continue
            name = declared_name(line, ext, decorators(lines, i))
            if not name:
                continue
            if not is_test_file(f):
                decl[name].append((f, i))
                lang_of[name].add(LANG.get(ext))
                if ext == ".py" and line[:1].isspace():
                    is_method[name] = True
            end = body_end(lines, i, ext)
            for j in range(i + 1, (end or i) + 1):
                owner[j] = name  # вложенные функции перезапишут внешнюю
        owners[f] = owner
    all_code = "\n".join("\n".join(l) for l in sources.values())
    c_code = "\n".join("\n".join(l) for f, l in sources.items() if LANG.get(f.suffix.lower()) in CALL_REF)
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
            classes.update(re.findall(r"\b(?:class|struct|interface|enum|object|record|trait|protocol)\s+(\w+)", code))
            own = declared_name(line, ext, decorators(lines, i))
            src = owners[f][i] if own is None else own
            found = []
            lang = LANG.get(ext)
            if lang not in CALL_REF and lang != "python":
                found = [w for w in re.findall(r"[A-Za-z_]\w*[?!]?", code) if w in decl and w != own]
                found += [w.rstrip("?!") for w in found if w.endswith(("?", "!"))]
            elif ext == ".py":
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
    skip = {n for n in decl if n in FRAMEWORK_NAMES or n in classes or n.startswith(("~", "__"))
            or any(n in FRAMEWORK_BY_LANG.get(l, ()) for l in lang_of[n])
            or n.startswith(("test", "Test"))}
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
            text_report(str(f), lines)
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
