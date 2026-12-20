"""
Checks the rendered specification for forbidden content: dash characters, names of other
programming languages, marketing vocabulary, roadmap language and unfinished markers.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

FORBIDDEN_CHARACTERS = {
    "\u2014": "em dash",
    "\u2013": "en dash",
    "\u2012": "figure dash",
    "\u2015": "horizontal bar",
}

# Matched case-insensitively as whole words.
LANGUAGE_NAMES = [
    "rust", "python", "javascript", "typescript", "golang", "kotlin", "haskell", "ocaml",
    "scala", "perl", "php", "lua", "luau", "zig", "nim", "odin", "fortran", "cobol",
    "pascal", "erlang", "elixir", "clojure", "lisp", "smalltalk", "prolog", "matlab",
    "objective-c", "powershell", "markdown", "latex", "html", "css", "sql", "xml", "yaml",
    "glibc", "libc", "ucrt", "java", "swift", "ruby", "dart", "julia", "mojo", "hylo",
    "cyclone", "verilog", "vhdl", "glsl", "hlsl", "wgsl", "opencl", "solidity", "fsharp",
    "csharp", "cplusplus", "elm", "gleam", "crystal", "carbon", "vala", "groovy", "visual basic",
    "assemblyscript", "zig", "jai", "austral", "pony", "vale", "nimrod", "cython", "bash",
    "zsh", "fish shell", "awk", "sed", "tcl", "racket", "scheme language", "coffeescript",
    "emacs lisp", "vimscript",
]

# Matched case-sensitively as whole words.
CASE_SENSITIVE_NAMES = ["C", "Go", "Ada", "SPARK", "BASIC", "D", "R", "Rust", "Swift", "Java"]
SYMBOLIC_NAMES = ["C++", "C#", "F#", "C/C++"]

MARKETING = [
    "blazing", "revolutionary", "cutting-edge", "cutting edge", "game-changer", "game changer",
    "world-class", "seamless", "seamlessly", "leverage", "leverages", "delve", "empower",
    "empowers", "unlock", "unlocks", "streamline", "holistic", "elevate", "tapestry", "robust",
    "powerful", "elegant", "best-in-class", "state-of-the-art", "next-generation", "effortless",
    "effortlessly", "unparalleled", "unmatched", "superior", "fastest", "safest", "simplest",
    "best", "ultimate", "amazing", "incredible", "magic", "magical",
]

ROADMAP = [
    "roadmap", "future version", "future versions", "future release", "will be added",
    "planned", "coming soon", "eventually", "later version", "later versions", "not yet",
    "tagline",
]

UNFINISHED = ["TODO", "TBD", "FIXME", "XXX", "lorem ipsum"]

SELF_REFERENCE = ["Claude", "language model", "LLM", "artificial intelligence", "AI assistant"]

ALLOWED_IDENTIFIERS = ["nvptx64-nvidia-cuda"]


def word_pattern(words: list[str], flags: int = re.IGNORECASE) -> re.Pattern:
    escaped = sorted((re.escape(word) for word in words), key=len, reverse=True)
    return re.compile(r"(?<![\w-])(?:" + "|".join(escaped) + r")(?![\w])", flags)


def check_text(text: str, prose: str) -> list[str]:
    problems = []
    for character, name in FORBIDDEN_CHARACTERS.items():
        count = text.count(character)
        if count:
            problems.append(f"{count} occurrence(s) of the {name} character")
    scrubbed = text
    for identifier in ALLOWED_IDENTIFIERS:
        scrubbed = scrubbed.replace(identifier, "")
    checks = [
        ("language name", word_pattern(LANGUAGE_NAMES), scrubbed),
        ("language name", word_pattern(CASE_SENSITIVE_NAMES, 0), prose),
        ("self reference", word_pattern(SELF_REFERENCE, 0), scrubbed),
        ("unfinished marker", word_pattern(UNFINISHED, 0), scrubbed),
        ("marketing term", word_pattern(MARKETING), prose),
        ("roadmap term", word_pattern(ROADMAP), prose),
    ]
    for label, pattern, haystack in checks:
        for match in pattern.finditer(haystack):
            start = max(match.start() - 50, 0)
            context = haystack[start:match.end() + 50].replace("\n", " ")
            problems.append(f"{label} '{match.group(0)}': ...{context}...")
    for symbol in SYMBOLIC_NAMES:
        if re.search(r"(?<![\w])" + re.escape(symbol) + r"(?![\w+#])", scrubbed):
            problems.append(f"language name '{symbol}'")
    return problems


def check_pdf(path: Path, prose: str) -> list[str]:
    result = subprocess.run(["pdftotext", "-enc", "UTF-8", str(path), "-"], capture_output=True, text=True, check=True)
    return check_text(result.stdout, prose)
