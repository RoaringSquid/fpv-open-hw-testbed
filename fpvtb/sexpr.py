"""Minimal, dependency-free S-expression reader for KiCad files.

KiCad 10 files are large (tens of MB); this tokenizer is deliberately simple and
fast enough for read-only queries. Writes go through text-level edits in
``fpvtb.mutate`` so that untouched bytes stay identical and diffs stay small.
"""
from __future__ import annotations

import re
from pathlib import Path

_TOKEN = re.compile(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()"]+')


def parse(text: str):
    stack: list[list] = [[]]
    for m in _TOKEN.finditer(text):
        tok = m.group(0)
        if tok == "(":
            stack.append([])
        elif tok == ")":
            node = stack.pop()
            stack[-1].append(node)
        elif tok.startswith('"'):
            stack[-1].append(Str(tok[1:-1].replace('\\"', '"').replace("\\\\", "\\")))
        else:
            stack[-1].append(tok)
    return stack[0][0]


class Str(str):
    """A quoted string atom, kept distinct from bare symbols."""


def load(path: str | Path):
    return parse(Path(path).read_text(encoding="utf-8"))


def children(node, name: str):
    return [c for c in node[1:] if isinstance(c, list) and c and c[0] == name]


def child(node, name: str):
    found = children(node, name)
    return found[0] if found else None


def prop(node, key: str):
    """Value of ``(property "key" "value" ...)`` on a footprint or symbol."""
    for p in children(node, "property"):
        if len(p) > 2 and p[1] == key:
            return str(p[2])
    return None
