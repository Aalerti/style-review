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
    ("лишнее", r"\[\[nodiscard\]\]|\bnoexcept\b"),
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
# личные формы глагола (грубо): сказуемое = отдельная часть предложения; перечень существительных частей не добавляет
VERB = re.compile(r"\b[а-яё]{2,}(?:ет|ют|ут|ит|ат|ят|ется|ются|ится|атся|ятся|ал|ала|ало|али|ил|ила|ило|или|ел|ела|ело|ели|"
                  r"ыл|ыла|ыло|ыли|лся|лась|лось|лись|ешь|ишь|ем|им)\b")
# «общая фраза без фактов»: нет цифр, имён, названий, зато много абстрактных существительных или пустых усилителей.
# Пороги подобраны на bench/essays/train-*; независимый набор bench/fixtures/slop-blind.json для подбора не используется.
ABSTRACT = re.compile(r"\b[а-яё]{4,}(?:ость|ости|остью|ание|ания|анию|анием|ение|ения|ению|ением|ация|ации|ацию|изм|изма|"
                      r"ство|ства|ству|ством)\b")
INTENSIFIER = re.compile(
    r"\b(поистине|безусловно|несомненно|без сомнения|бесспорно|наглядно|колоссальн\w*|значим\w*|многогранн\w*|"
    r"неоценим\w*|удивительн\w*|безграничн\w*|пристальн\w*|должн(?:ое|ым|ого) внимани\w*|непрост\w*|"
    r"всё (?:большую|более|больше)|фундаментальн\w*|первостепенн\w*|немаловажн\w*|неотъемлем\w*|ключев\w*|"
    r"важнейш\w*|актуальн\w*|разносторонн\w*|неразрывн\w*|переоценить|по праву|в полной мере|самого)\b")


def is_vague(s, words):
    """True для общей фразы без фактов. Определения («X — это …»), примеры («Например, …») и перечни не трогаем."""
    if len(words) < 7:
        return False
    if re.search(r"\d|«|\"|[A-Za-z]{2,}|\b[А-ЯЁ]{2,}\b", s) or re.search(r"(?<=\s)[А-ЯЁ][а-яё]+", s[1:]):
        return False  # есть цифра, название, аббревиатура или имя — значит, есть конкретика
    low = s.lower()
    if re.search(r"\s[—–]\s", s) or low.startswith(("например", "так,")) or s.count(",") >= 2 or ":" in s:
        return False  # определение, пример или перечень — это содержание
    abstract = len(ABSTRACT.findall(low))
    return abstract / len(words) >= 0.25 or (INTENSIFIER.search(low) is not None and abstract >= 1)


RELATIVE = re.compile(r"\b(котор\w+|поскольку|так как|благодаря чему|в результате чего|при котором|в то время как)\b")


def sentences(lines):
    """Предложения текста с номером строки начала. Заголовки, код и таблицы пропускаются.
    В слайдах (=== слайд N ===) каждая строка — отдельная фраза."""
    if any(l.startswith("=== слайд") for l in lines):
        return [(i, l.strip()) for i, l in enumerate(lines, 1)
                if not l.startswith("=== слайд") and len(l.split()) >= 3 and not CODE_LINE.search(l)]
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
    verbs = len(VERB.findall(s.lower()))
    clauses = verbs + parts + rel
    if clauses >= 5 or (clauses >= 4 and n >= 20) or parts + rel >= 3:
        reasons.append(f"сложное: частей с глаголом {clauses} (причастий {parts}, «который/так как» {rel})")
        score += 1
    if is_vague(s, words):
        reasons.append("общая фраза без фактов: добавь пример, цифру, имя — или убери")
        score += 1
    found = []
    for cat, rx, hint in CONSTRUCTIONS:
        for m in re.finditer(rx, s, re.I):
            found.append((cat, m.group(0).strip(" ,"), hint))
            score += 2 if cat in STRONG else 1
    return n, score, reasons, found


CODE_LINE = re.compile(r"[;{}]\s*$|^\s*(def|class|import|from|return|for|if)\b.*[:(]|\w+\(.*\)|=\s*\S|^\s*[\w.]+\s*=")


def slide_report(name, lines):
    """Статистика по слайдам pptx: слова, пункты, пустые и перегруженные слайды."""
    slides, cur = [], None
    for l in lines:
        m = re.match(r"=== слайд (\d+) ===", l)
        if m:
            cur = [int(m.group(1)), []]
            slides.append(cur)
        elif cur is not None and l.strip() and not CODE_LINE.search(l):
            cur[1].append(l.strip())
    if not slides:
        return
    words = [sum(len(x.split()) for x in body) for _, body in slides]
    avg_words = sum(words) / len(slides)
    print(f"{name}: слайдов {len(slides)}, слов на слайд в среднем {avg_words:.0f} (ориентир — до 20), "
          f"максимум {max(words)}")
    if avg_words > 25:
        print("  [слайды]  слайды перегружены текстом: оставь тезисы, остальное — в речь докладчика")
    numbered = sum(1 for _, body in slides if body and re.match(r"^0[1-9]\b", body[0]))
    if numbered >= 2:
        print(f"  [слайды]  декоративная нумерация 01/02/03 на {numbered} слайдах — убери")
    for n, body in slides:
        w = sum(len(x.split()) for x in body)
        issues = []
        if w > 60:
            issues.append(f"{w} слов — это текст для чтения, а не слайд")
        if len(body) > 7:
            issues.append(f"{len(body)} строк/пунктов")
        if len(body) <= 1 and n not in (1, len(slides)):
            issues.append("только заголовок")
        if any(re.search(r"[🚀✅✨💡📌🔥🎯⚡👉📊🧠🔍📈]", x) for x in body):
            issues.append("эмодзи")
        if body and re.match(r"(?i)^(спасибо за внимание|вопросы\??|thank you)", body[-1]) and len(body) <= 2:
            issues.append("пустой слайд «Спасибо за внимание» — можно убрать")
        if issues:
            print(f"    слайд {n}: {'; '.join(issues)}  ({(body[0] if body else '')[:60]})")


def text_report(name, lines):
    body = [l for l in lines if not l.startswith("=== слайд")]
    sents = sentences(lines)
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
    slides = any(l.startswith("=== слайд") for l in lines)
    if slides:
        print(f"  шаблонных конструкций в тексте слайдов: {sum(cats.values())}")
    else:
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
    if any(l.startswith("=== слайд") for l in lines):
        flagged.sort(key=lambda x: (-x[0], x[1]))
        for score, ln, s, reasons, found in flagged[:10]:
            tags = reasons + [f"«{frag}»" for _, frag, _ in found]
            print(f"    {Path(name).name}:{ln}  [{'; '.join(tags)}]  {s[:160]}")
        return
    complex_share = sum(1 for sc, _, _, r, _ in flagged if r) / total
    simplicity = simplicity_verdict(avg, long_ / total, complex_share)
    template = template_verdict(per1000, bold_leads, cats.get("парная связка", 0))
    verdict = f"простота — {simplicity}; шаблонность — {template}"
    print(f"  причастий на 1000 слов: {parts1000:.0f}, скобок на предложение: {parens:.2f}, "
          f"предложений-перечислений: {100 * enums:.0f}%, абзацев и пунктов с жирным началом: {bold_leads}; "
          f"оценка стиля: {verdict}")
    flagged.sort(key=lambda x: (-x[0], x[1]))
    limit = len(flagged) if SHOW_ALL else 15
    if flagged:
        print(f"  предложения, которые стоит упростить ({len(flagged)}, показаны первые {min(limit, len(flagged))}):")
    for score, ln, s, reasons, found in flagged[:limit]:
        tags = reasons + [f"«{frag}»" for _, frag, _ in found]
        print(f"    {Path(name).name}:{ln}  [{'; '.join(tags)}]  {s[:160]}")


def simplicity_verdict(avg_len, long_share, complex_share):
    """Насколько просто читать: длина и сложность предложений. Цель — «простой»."""
    if avg_len >= 15 or long_share >= 0.08 or complex_share >= 0.20:
        return "тяжёлый текст"
    if avg_len >= 12 or long_share >= 0.03 or complex_share >= 0.10:
        return "средний"
    return "простой"


def template_verdict(per1000, bold_leads, paired):
    """Шаблонность («ИИ-стиль»): нужны сами шаблоны — плотность конструкций или оформление «**Термин.**».
    Парные связки («не только…, но и») входят в плотность, но отдельно оценку не повышают: студенты их тоже пишут
    (раунд 5: на holdout4 из-за этого 3 из 6 простых текстов получили «высокую»). Не детектор авторства."""
    if per1000 >= 25 or (per1000 >= 15 and bold_leads >= 5):
        return "высокая"
    if per1000 >= 15 or bold_leads >= 5:
        return "средняя"
    return "низкая"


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
    doubtful = [n for n in decl if n in COMMON_NAMES and n not in dead and n not in skip]
    doubtful = [n for n in doubtful if not called_on_own_class(n, decl[n], sources)]
    doubtful = sorted(((n, decl[n]) for n in doubtful), key=lambda x: (str(x[1][0][0]), x[1][0][1]))
    return unused, doubtful


def class_of(f, lines, i):
    """Класс, которому принадлежит объявление в строке i: Class::name или ближайший class/struct выше."""
    m = re.search(r"\b(\w+)::~?\w+\s*\(", lines[i - 1])
    if m:
        return m.group(1)
    for j in range(i - 1, -1, -1):
        m = re.match(r"^\s*(?:[\w\s]*\s)?(?:class|struct|interface|object|record|trait|protocol|impl)\s+(\w+)", lines[j])
        if m:
            return m.group(1)
    return None


def called_on_own_class(name, where, sources):
    """True, если имя вызывается на объекте своего класса: obj.name(), где obj объявлен с этим типом,
    или без объекта внутри файлов этого класса. Снимает ложную тревогу «имя как у метода библиотеки»."""
    owners = {class_of(f, sources[f], i) for f, i in where} - {None}
    if not owners:
        return False
    all_code = "\n".join("\n".join(l) for l in sources.values())
    e = re.escape(name)
    for cls in owners:
        c = re.escape(cls)
        holders = set(re.findall(rf"\b{c}\s*(?:<[^>]*>)?\s*>*\s*[&*]?\s+(\w+)\s*[;=({{,)\]]", all_code))
        holders |= set(re.findall(rf"(\w+)\s*(?::\s*\w+\s*)?=\s*(?:new\s+)?{c}\s*[({{<.]", all_code))
        holders |= set(re.findall(rf"(\w+)\s*:\s*{c}\b", all_code))
        for h in holders:
            if re.search(rf"\b{re.escape(h)}\s*(?:\([^()]*\))?\s*(?:\.|->|\?\.)\s*{e}\s*\(", all_code):
                return True
        for f, lines in sources.items():
            text = "\n".join(lines)
            if re.search(rf"\b{c}::|\b(class|struct|impl|object)\s+{c}\b", text):
                for line in lines:
                    if (re.search(rf"(?<![\w.>])(?:this\.|self\.|this->)?{e}\s*\(", line)
                            and not declared_name(line, f.suffix.lower())):
                        return True
    return False


def ext_is_header(f):
    return f.suffix.lower() in {".h", ".hpp", ".hh", ".hxx"}


MUTATORS = r"(push_back|emplace_back|push|append|add|Add|insert|put|extend|update|set|clear|remove|pop|push_front)"


def find_write_only_fields(sources, ref_texts=()):
    """Поля, в которые пишут, но которые нигде не читают. Только подсказка: сериализацию, ORM, шаблоны не видно."""
    ref_words = set()
    for t in ref_texts:
        ref_words.update(re.findall(r"[A-Za-z_]\w*", t))
    ruby_readers = set()
    for f, lines in sources.items():
        if LANG.get(f.suffix.lower()) == "ruby":
            for l in lines:
                if re.match(r"\s*attr_(reader|accessor)\b", l):
                    ruby_readers.update(re.findall(r":(\w+)", l))
    cand = defaultdict(list)
    for f, lines in sources.items():
        lang = LANG.get(f.suffix.lower())
        if lang in {"go", "rust"} or is_test_file(f):
            continue  # структуры Go/Rust часто читает сериализация по тегам
        text = "\n".join(lines)
        if re.search(r"@dataclass|\bdata class\b|\brecord\s+\w+\s*\(|@Data\b|@Entity\b|\bBaseModel\)|models\.Model\)|"
                     r"@Serializable|Codable|Serializable|json:\"", text):
            continue
        for i, line in enumerate(lines, 1):
            code = strip_line_comment(line, f.suffix.lower())
            for m in re.finditer(r"(?:\bself\.|\bthis\.|\bthis->|\$this->|@)([A-Za-z_]\w*)\s*(?:=(?!=)|\+=|-=)", code):
                cand[m.group(1)].append((f, i))
            header_or_class = ext_is_header(f) or (lang in {"java", "csharp", "dart"} and re.match(
                r"^( {2}| {4}|\t)(?! )(?:(?:public|private|protected|internal|readonly|final|late)\s)", line))
            if (lang in CALL_REF and header_or_class and line[:1].isspace() and "(" not in code
                    and not re.search(r"\b(return|using|typedef|static|const|constexpr)\b", code)
                    and not re.search(r"\w*(Guard|Lock|Scope|Mutex|Thread|lock_guard|unique_lock)\b", code)):
                m = re.match(r"^\s+(?:(?:public|private|protected|internal|readonly|mutable|final|late)\s+)*"
                             r"[\w:<>,\[\]\*&\?\.]+\s+[\*&]?(\w+)\s*(?:=[^=]|;|\{)", code)
                if m and m.group(1) not in KEYWORDS:
                    cand[m.group(1)].append((f, i))
    # локальные переменные в .c/.cpp (с отступом, с типом и инициализацией): file, name
    shadowed = set()
    for f, lines in sources.items():
        if f.suffix.lower() in CPP_SOURCE:
            for l in lines:
                m = re.match(r"^\s+(?:const\s+)?[A-Za-z_][\w:<>]*\s*[&*]?\s+(\w+)\s*(?:=[^=]|\{|\()", l)
                name = m.group(1) if m else None
                if name in cand and not re.search(r"\b(return|else|case)\b", l):
                    owners = {class_of(fd, sources[fd], i) for fd, i in cand[name]} - {None}
                    text = "\n".join(lines)
                    if owners and not any(re.search(rf"\b{re.escape(o)}::", text) for o in owners):
                        shadowed.add((f, name))  # в файле нет методов класса-владельца — значит, это локальная
    out = []
    for name, where in cand.items():
        if len(name) < 3 or name.startswith("_") and len(name) < 4 or name in ref_words or name in ruby_readers:
            continue
        e = re.escape(name)
        decl_lines = set(where)
        read = False
        for f, lines in sources.items():
            ext = f.suffix.lower()
            for i, line in enumerate(lines, 1):
                code = strip_line_comment(line, ext)
                if (f, i) in decl_lines and not re.search(rf"=[^=].*\b{e}\b.*\b{e}\b", code):
                    rest = re.sub(rf"(?:self\.|this\.|this->|\$this->|@)?\b{e}\s*(?:=(?!=)|\+=|-=)", "", code, count=1)
                    if not re.search(rf"(?:self\.|this\.|this->|\$this->|@)\b{e}\b", rest):
                        continue
                    code = rest
                for m in re.finditer(rf"(?:(\$this->|this->|this\.|self\.|@|\.|->)|(?<![\w$.>@])){e}\b(?!\s*\()", code):
                    after = code[m.end():]
                    before = code[:m.start()]
                    if re.match(r"\s*(=(?!=)|\+=|-=)", after):
                        continue  # запись
                    if re.match(rf"\s*(\.|->)\s*{MUTATORS}\s*\(", after):
                        continue  # list.append(...) — тоже запись
                    if not m.group(1) and LANG.get(ext) not in CALL_REF:
                        continue  # в Python/JS/PHP/Ruby поле читают только через self./this./@
                    if not m.group(1) and (f, name) in shadowed:
                        continue  # в этом файле есть локальная переменная с тем же именем — это она
                    if not m.group(1) and re.search(r"[(,]\s*(const\s+)?[\w:<>]+\s*[&*]?\s*$", before):
                        continue  # параметр функции с тем же именем
                    if re.match(r"\s*[:,]\s*$|^\s*$", before) and re.match(r"\s*[({]", after):
                        continue  # список инициализации конструктора
                    read = True
                    break
                if read:
                    break
            if read:
                break
        if not read:
            out.append((name, sorted(set(where), key=lambda x: (str(x[0]), x[1]))))
    return sorted(out, key=lambda x: (str(x[1][0][0]), x[1][0][1]))


TERMINATORS = r"(return\b|throw\b|raise\b|break\b|continue\b|exit\(|sys\.exit\(|panic!?\(|os\.Exit\()"
REACHABLE_AFTER = r"^(\}|case\b|default\b|else\b|elif\b|elsif\b|except\b|finally\b|catch\b|end\b|\)|#|\w+:\s*$|@|rescue\b|when\b|ensure\b|fallthrough\b)"


def find_unreachable(sources):
    """Строки сразу после return/throw/break/continue в том же блоке и ветки вида if (false)."""
    out = []
    for f, lines in sources.items():
        ext = f.suffix.lower()
        lang = LANG.get(ext)
        strings = in_text_block(lines, ext)
        for i, line in enumerate(lines, 1):
            if i in strings or is_comment(line, ext):
                continue
            code = strip_line_comment(line, ext).strip()
            if re.match(r"^(if|while)\s*\(?\s*(false|False|0|nil|null)\s*\)?\s*[:{]?\s*$", code):
                out.append((f, i, "условие всегда ложно", line.strip()))
                continue
            if not re.match(TERMINATORS, code):
                continue
            if code.endswith(("(", "[", "{", ",", "\\", "+", "-", "*", "/", "&&", "||", "?", ":", ".", "=")) \
                    or code.count("(") > code.count(")"):
                continue  # оператор продолжается на следующей строке
            if lang in {"c", "cpp", "java", "csharp", "php", "dart", "rust"} and not re.search(
                    r"[;})]\s*$|\b(return|break|continue)\s*$", code):
                continue
            indent = len(line) - len(line.lstrip())
            for j in range(i, min(len(lines), i + 5)):
                nxt = lines[j]
                if not nxt.strip() or is_comment(nxt, ext) or (j + 1) in strings:
                    continue
                n_indent = len(nxt) - len(nxt.lstrip())
                t = nxt.strip()
                if n_indent == indent and not re.match(REACHABLE_AFTER, t) and not re.match(r"^\s*#\s*(endif|else|elif)", nxt):
                    out.append((f, j + 1, f"после «{code.split()[0].rstrip(';(')}» в строке {i}", t))
                break
    return out


def param_arity(params):
    """(минимум, максимум) аргументов по тексту параметров; '...' или *args — без ограничения."""
    params = params.strip()
    if not params or params == "void":
        return 0, 0
    depth, parts, cur = 0, [], ""
    for ch in params:
        if ch in "<([{":
            depth += 1
        elif ch in ">)]}":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    parts.append(cur)
    if any("..." in p or p.strip().startswith(("*", "params ")) for p in parts):
        return 0, 99
    required = sum(1 for p in parts if "=" not in p)
    return required, len(parts)


def call_args(text, start):
    """Число аргументов вызова, открывающая скобка которого стоит в text[start]."""
    depth, count, nonempty = 0, 1, False
    for ch in text[start:start + 2000]:
        if ch in "([{":
            depth += 1
            if depth == 1:
                continue
        elif ch in ")]}":
            depth -= 1
            if depth == 0:
                return count if nonempty else 0
        if depth == 1:
            if ch == ",":
                count += 1
            elif not ch.isspace():
                nonempty = True
    return None


def find_unused_overloads(sources):
    """Перегрузки и конструкторы (C++, Java, C#), для числа аргументов которых нет ни одного вызова."""
    sigs = defaultdict(list)  # имя -> [(файл, строка, мин, макс)]
    for f, lines in sources.items():
        ext = f.suffix.lower()
        if LANG.get(ext) not in {"c", "cpp", "java", "csharp"} or is_test_file(f):
            continue
        for i, line in enumerate(lines, 1):
            if is_comment(line, ext):
                continue
            decos = decorators(lines, i)
            if any(is_framework_annotation(d, LANG.get(ext)) for d in decos):
                continue
            name = declared_name(line, ext, decos)
            ctor = re.match(r"^\s*(?:(?:public|private|protected|internal|explicit|inline|constexpr)\s+)*"
                            r"(?:(\w+)::)?(\w+)\s*\(", clean_c_line(line))
            if not name and ctor and (ctor.group(1) == ctor.group(2) or class_of(f, lines, i) == ctor.group(2)):
                name = ctor.group(2)
            if not name:
                continue
            joined = " ".join(lines[i - 1:i + 3])
            k = joined.find(name + "(") if name + "(" in joined else joined.find(name + " (")
            if k < 0:
                continue
            n = call_args(joined, joined.index("(", k))
            m = re.search(re.escape(name) + r"\s*\((.*)", joined)
            if n is None or not m:
                continue
            depth, params = 1, ""
            for ch in m.group(1):
                depth += (ch == "(") - (ch == ")")
                if depth == 0:
                    break
                params += ch
            if re.search(r"(const\s+)?\b" + re.escape(name) + r"\s*&", params) or "&&" in params:
                continue  # конструктор копирования/перемещения
            lo, hi = param_arity(params)
            sigs[(class_of(f, lines, i), name)].append((f, i, lo, hi))
    all_text = {f: "\n".join(l) for f, l in sources.items()}
    out = []
    merged = defaultdict(list)  # объявление в .h и определение Class::name в .cpp — один класс
    for (cls, name), decls in sigs.items():
        merged[(cls, name)] += decls
    for (cls, name), decls in merged.items():
        # объявление с параметрами по умолчанию (.h) и определение без них (.cpp) — одна функция:
        # склеиваем по полному числу параметров, минимум берём наименьший
        lowest = {}
        for _, _, lo, hi in decls:
            lowest[hi] = min(lo, lowest.get(hi, lo))
        decls = [(f, i, lowest[hi], hi) for f, i, lo, hi in decls]
        arities = {(lo, hi) for _, _, lo, hi in decls}
        if len(arities) < 2:
            continue  # не перегружено
        calls = []
        for f, text in all_text.items():
            for m in re.finditer(rf"\b{re.escape(name)}\s*[({{]|\b{re.escape(name)}\s+\w+\s*[({{;]", text):
                line_no = text.count("\n", 0, m.start()) + 1
                if (f, line_no) in {(d[0], d[1]) for d in decls}:
                    continue
                if text[m.end() - 1] == ";":
                    calls.append(0)
                    continue
                n = call_args(text, m.end() - 1)
                if n is not None:
                    calls.append(n)
        if re.search(r"emplace|make_shared|make_unique|Activator|newInstance|reflect", "\n".join(all_text.values())) \
                and name[:1].isupper():
            continue  # конструктор могут вызывать неявно
        for lo, hi in sorted(arities):
            if not any(lo <= c <= hi for c in calls):
                where = [(f, i) for f, i, a, b in decls if (a, b) == (lo, hi)]
                out.append((name, lo, hi, where))
    return out


TIMELINE_EXT = CODE_EXT | TEXT_EXT | {".docx", ".pptx", ".json", ".cmake"}


def skipped(parts):
    return bool(SKIP_DIRS & set(parts)) or any(p.startswith(SKIP_DIR_PREFIX) for p in parts) or "vendor" in parts \
        or "assets" in parts or "external" in parts


def timeline_entries(arg):
    """(имя, время) для файлов работы: из zip — время внутри архива, из папки — время изменения файла."""
    import datetime
    p = Path(arg).expanduser()
    out = []
    if p.suffix.lower() == ".zip" and p.is_file():
        with zipfile.ZipFile(p) as z:
            for info in z.infolist():
                parts = Path(info.filename).parts
                if info.is_dir() or skipped(parts) or Path(info.filename).suffix.lower() not in TIMELINE_EXT:
                    continue
                out.append((info.filename, datetime.datetime(*info.date_time)))
    elif p.is_dir():
        for f in files([p]):
            if f.suffix.lower() in TIMELINE_EXT and not skipped(f.relative_to(p).parts):
                out.append((str(f.relative_to(p)), datetime.datetime.fromtimestamp(f.stat().st_mtime)))
    return out


def timeline_report(args):
    """Время создания файлов и коммитов: много файлов в одну минуту или весь код одним коммитом — признак ИИ-агента."""
    def in_git(a):
        p = Path(a).expanduser()
        d = p if p.is_dir() else p.parent
        return subprocess.run(["git", "-C", str(d), "rev-parse"], capture_output=True).returncode == 0

    git_args = [a for a in args if not str(a).lower().endswith(".zip") and in_git(a)]
    # в git-репозитории время файлов — это время checkout/pull, а не написания: смотрим только коммиты
    entries = [e for a in args if a not in git_args for e in timeline_entries(a)]
    lines = []
    if git_args:
        lines.append("  репозиторий git: время файлов не смотрим (это время выгрузки), анализ — по коммитам")
    if len(entries) >= 4:
        by_minute = defaultdict(list)
        for name, t in entries:
            by_minute[t.replace(second=0, microsecond=0)].append(name)
        groups = sorted(by_minute.items(), key=lambda x: -len(x[1]))
        top = len(groups[0][1])
        if len(groups) == 1:
            lines.append(f"  все {len(entries)} файлов с одним временем ({groups[0][0]:%d.%m.%Y %H:%M}) — похоже на копию "
                         f"или распаковку; по времени файлов выводов не сделать")
        else:
            batched = sum(len(v) for _, v in groups if len(v) >= 3)
            lines.append(f"  файлов: {len(entries)}, разных минут: {len(groups)}; в «пачках» по 3+ файла в одну минуту — "
                         f"{batched} ({100 * batched // len(entries)}%)")
            for t, names in groups:
                if len(names) >= 3:
                    short = ", ".join(Path(n).name for n in sorted(names)[:6]) + (" …" if len(names) > 6 else "")
                    lines.append(f"    {t:%d.%m.%Y %H:%M} — {len(names)} файлов: {short}")
            if top >= 5 or batched >= len(entries) // 2:
                lines.append("  [время]  много файлов сохранено одновременно — так пишет ИИ-агент, а не человек "
                             "(оговорка: то же бывает после копирования части проекта; сверь с историей коммитов)")
    for a in git_args:
        p = Path(a).expanduser()
        repo = p if p.is_dir() else p.parent
        log = subprocess.run(["git", "-C", str(repo), "log", "--reverse", "--format=@%at|%s", "--shortstat", "--", "."],
                             capture_output=True, text=True).stdout
        commits = []
        for block in log.split("@")[1:]:
            head, _, rest = block.partition("\n")
            ts, _, subject = head.partition("|")
            ins = re.search(r"(\d+) insertion", rest)
            commits.append((int(ts), subject.strip(), int(ins.group(1)) if ins else 0))
        if not commits:
            continue
        import datetime
        total = sum(c[2] for c in commits) or 1
        biggest = max(commits, key=lambda c: c[2])
        span_h = (commits[-1][0] - commits[0][0]) / 3600
        lines.append(f"  git: коммитов {len(commits)}, от первого до последнего {span_h:.1f} ч; самый большой коммит — "
                     f"{biggest[2]} строк ({100 * biggest[2] // total}% всех добавленных) «{biggest[1][:60]}»")
        quick = [(a_, b_) for a_, b_ in zip(commits, commits[1:]) if b_[0] - a_[0] < 120 and b_[2] >= 100]
        if (biggest[2] >= 300 and biggest[2] / total >= 0.7) or (biggest[2] >= 1000 and biggest[2] / total >= 0.5):
            lines.append(f"  [время]  {100 * biggest[2] // total}% кода пришло одним коммитом — проект не писался постепенно")
        if quick:
            lines.append(f"  [время]  {len(quick)} раз(а) по 100+ строк меньше чем через 2 минуты после предыдущего "
                         f"коммита — человек так быстро не пишет")
        if len(commits) >= 3 and span_h < 1 and total >= 300:
            lines.append("  [время]  вся история — меньше часа на 300+ строк")
        lines.append("    " + "; ".join(f"{datetime.datetime.fromtimestamp(t):%d.%m %H:%M} +{n}" for t, _, n in commits[-8:]))
        break
    if lines:
        print("\nВремя создания файлов и коммитов:")
        print("\n".join(lines))


def unpack_zips(args):
    """zip-архив работы распаковываем во временную папку (без бинарных файлов) и проверяем как папку."""
    import tempfile
    out = []
    for a in args:
        p = Path(a).expanduser()
        if p.suffix.lower() == ".zip" and p.is_file():
            tmp = Path(tempfile.mkdtemp(prefix="style-review-"))
            with zipfile.ZipFile(p) as z:
                for info in z.infolist():
                    ext = Path(info.filename).suffix.lower()
                    if not info.is_dir() and (ext in CODE_EXT or ext in TEXT_EXT or ext in REF_EXT
                                              or ext in {".docx", ".pptx", ".pdf"}) and info.file_size < 2_000_000:
                        z.extract(info, tmp)
            out.append(str(tmp))
        else:
            out.append(a)
    return out


SHOW_ALL = False


def main():
    global SHOW_ALL
    if "--all" in sys.argv:  # показать все предложения к правке, а не первые 15 (нужно бенчмарку)
        sys.argv.remove("--all")
        SHOW_ALL = True
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    raw_args = sys.argv[1:]
    paths = unpack_zips(raw_args)
    code_files, ref_files = [], []
    for f in files(paths):
        if f.suffix.lower() in REF_EXT:
            ref_files.append(f)
        if EXTRA_FILES.match(f.name) or "tests" in f.parts:
            print(f"  {f}  [лишний файл?]  проверь, требует ли его задание")
        lines, kind = extract(f)
        if lines is None or f.name in ("CMakeLists.txt", "requirements.txt") or "LICENSE" in f.name.upper() \
                or f.name.endswith(("-OFL.txt", "OFL.txt")):
            continue
        ext = f.suffix.lower()
        if kind == "code":
            code_files.append(f)
            code_stats(str(f), lines, ext)
            patterns = CODE_PATTERNS
        else:
            if ext == ".pptx":
                slide_report(str(f), lines)
            text_report(str(f), lines)
            patterns = TEXT_PATTERNS
        for i, line in enumerate(lines, 1):
            if kind == "code" and ext != ".py" and re.match(r"\s*#\s*(include|define|pragma|if|endif|else)", line):
                continue
            for cat, rx in patterns:
                if re.search(rx, line, re.I):
                    print(f"  {f.name}:{i}  [{cat}]  {line.strip()[:120]}")
                    break
    timeline_report(raw_args)
    unused, doubtful = find_unused(code_files, ref_files)
    sources = {f: f.read_text(errors="ignore").splitlines() for f in code_files}
    overloads = find_unused_overloads(sources)
    if overloads:
        print("\nПерегрузки и конструкторы без вызовов с таким числом аргументов (проверь вручную):")
        for name, lo, hi, where in overloads:
            places = ", ".join(f"{f.name}:{n}" for f, n in where)
            args = f"{lo}" if lo == hi else f"{lo}–{hi}"
            print(f"  {name}({args} арг.)  [перегрузка не вызывается]  {places}")
    fields = find_write_only_fields(sources, [f.read_text(errors="ignore") for f in ref_files])
    if fields:
        print("\nПоля, которые записывают, но не читают (проверь: не читает ли их сериализация, шаблон, ORM):")
        for name, where in fields:
            places = ", ".join(f"{f.name}:{n}" for f, n in where[:4])
            print(f"  {name}  [только запись]  {places}")
    unreachable = find_unreachable(sources)
    if unreachable:
        print("\nНедостижимый код:")
        for f, n, why, text in unreachable:
            print(f"  {f.name}:{n}  [недостижимо: {why}]  {text[:100]}")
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
