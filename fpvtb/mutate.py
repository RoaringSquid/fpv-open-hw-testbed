"""Text-level edits to KiCad files.

Edits work on the raw text rather than re-serialising a parsed tree, so every
byte outside the edited block is preserved and the resulting git diff is the
change and nothing else. Each function raises if its target is not found
exactly where expected; a silent no-op would make a scenario pass for the
wrong reason.
"""
from __future__ import annotations

import re
from pathlib import Path


class EditError(RuntimeError):
    pass


def _block_bounds(text: str, pos: int, head: str) -> tuple[int, int]:
    """Bounds of the innermost ``(head ...)`` list that encloses ``pos``."""
    stack: list[int] = []
    in_str = False
    i = 0
    start = None
    while i < len(text):
        c = text[i]
        if in_str:
            if c == "\\":
                i += 1
            elif c == '"':
                in_str = False
        elif c == '"':
            in_str = True
        elif c == "(":
            stack.append(i)
        elif c == ")":
            s = stack.pop()
            if start is not None and s == start:
                return start, i + 1
        if i == pos and start is None:
            for s in reversed(stack):
                if re.match(r"\(\s*" + re.escape(head) + r"[\s)]", text[s:]):
                    start = s
                    break
            else:
                raise EditError(f"no enclosing ({head} ...) at offset {pos}")
        i += 1
    raise EditError("unbalanced file")


def _owner_block(text: str, ref: str, head: str) -> tuple[int, int]:
    hits = [m.start() for m in re.finditer(r'\(property "Reference" "' + re.escape(ref) + '"', text)]
    blocks = {_block_bounds(text, h, head) for h in hits}
    # Library definitions embedded in a sheet are ``(symbol "Lib:Name" ...)``;
    # placed instances start with a child list such as ``(lib_id ...)``.
    blocks = {b for b in blocks if not re.match(r'\(\s*' + head + r'\s+"', text[b[0]:]) or head == "footprint"}
    if len(blocks) != 1:
        raise EditError(f"expected one {head} with Reference {ref}, found {len(blocks)}")
    return blocks.pop()


def find_ref(files: list[Path], ref: str, head: str = "symbol") -> Path:
    """The schematic sheet (or board) that holds ``ref``."""
    owners = [f for f in files if f'(property "Reference" "{ref}"' in f.read_text(encoding="utf-8")]
    if len(owners) != 1:
        raise EditError(f"{ref} found in {len(owners)} files: {owners}")
    return owners[0]


def set_field(path: Path, ref: str, field: str, value: str, head: str = "symbol") -> str:
    """Set a property on the symbol (``.kicad_sch``) or footprint
    (``.kicad_pcb``, head="footprint") whose Reference is ``ref``. Returns the old value."""
    text = Path(path).read_text(encoding="utf-8")
    s, e = _owner_block(text, ref, head)
    block = text[s:e]
    m = re.search(r'\(property "' + re.escape(field) + r'" "((?:[^"\\]|\\.)*)"', block)
    if not m:
        raise EditError(f"{ref} has no {field} field in {path}")
    esc = value.replace("\\", "\\\\").replace('"', '\\"')
    new_block = block[: m.start(1)] + esc + block[m.end(1):]
    Path(path).write_text(text[:s] + new_block + text[e:], encoding="utf-8")
    return m.group(1)


def set_fields_where(path: Path, match_field: str, match_value: str, field: str, value: str,
                     head: str = "footprint") -> int:
    """Set ``field`` on every symbol/footprint whose ``match_field`` equals
    ``match_value``; used to sync a part swap across all instances of a
    multi-channel sheet (e.g. the four ESC channels). Returns the count."""
    text = Path(path).read_text(encoding="utf-8")
    hits = [m.start() for m in re.finditer(
        r'\(property "' + re.escape(match_field) + r'" "' + re.escape(match_value) + '"', text)]
    blocks = {_block_bounds(text, h, head) for h in hits}
    if head == "symbol":
        blocks = {b for b in blocks if not re.match(r'\(\s*symbol\s+"', text[b[0]:])}
    blocks = sorted(blocks, reverse=True)
    if not blocks:
        raise EditError(f"no {head} with {match_field}={match_value!r} in {path}")
    esc = value.replace("\\", "\\\\").replace('"', '\\"')
    for s, e in blocks:  # back to front so earlier offsets stay valid
        block = text[s:e]
        m = re.search(r'\(property "' + re.escape(field) + r'" "((?:[^"\\]|\\.)*)"', block)
        if not m:
            raise EditError(f"{head} at {s} has no {field} field")
        text = text[:s] + block[: m.start(1)] + esc + block[m.end(1):] + text[e:]
    Path(path).write_text(text, encoding="utf-8")
    return len(blocks)


def move_footprint(pcb: Path, ref: str, dx: float, dy: float) -> tuple[float, float]:
    text = Path(pcb).read_text(encoding="utf-8")
    s, e = _owner_block(text, ref, "footprint")
    block = text[s:e]
    m = re.search(r"\(at ([-\d.]+) ([-\d.]+)", block)
    x, y = float(m.group(1)) + dx, float(m.group(2)) + dy
    new_block = block[: m.start()] + f"(at {x:.4f} {y:.4f}" + block[m.end():]
    Path(pcb).write_text(text[:s] + new_block + text[e:], encoding="utf-8")
    return x, y


def delete_segments(pcb: Path, net: str, count: int = 1) -> int:
    """Remove the ``count`` longest track segments on ``net`` (a negative
    control: DRC must report the break as an unconnected item). The longest
    are chosen because short stubs often sit inside a pad and removing them
    breaks nothing."""
    text = Path(pcb).read_text(encoding="utf-8")
    pat = re.compile(r'\n\t\(segment\n(?:\t\t[^\n]*\n)*?\t\t\(net "' + re.escape(net) + r'"\)\n(?:\t\t[^\n]*\n)*?\t\)')
    found = []
    for m in pat.finditer(text):
        (x1, y1), (x2, y2) = (map(float, re.search(r"\(" + k + r" ([-\d.]+) ([-\d.]+)\)", m.group()).groups())
                              for k in ("start", "end"))
        found.append(((x2 - x1) ** 2 + (y2 - y1) ** 2, m.start(), m.end()))
    if not found:
        raise EditError(f"no segments on net {net}")
    chosen = sorted(sorted(found, reverse=True)[:count], key=lambda f: f[1], reverse=True)
    for _, s, e in chosen:
        text = text[:s] + text[e:]
    Path(pcb).write_text(text, encoding="utf-8")
    return len(chosen)


def swap_labels(sch: Path, a: str, b: str, kind: str = "label") -> int:
    """Swap every ``kind`` label ``a`` with ``b`` on one sheet, e.g. UART TX/RX.
    ``kind`` is label, hierarchical_label or global_label. Returns labels touched."""
    text = Path(sch).read_text(encoding="utf-8")
    tok = "\x00SWAP\x00"
    la, lb = f'({kind} "{a}"', f'({kind} "{b}"'
    n_a, n_b = text.count(la), text.count(lb)
    if not n_a or not n_b:
        raise EditError(f"{kind}s {a!r}/{b!r} not both present in {sch}")
    text = text.replace(la, tok).replace(lb, la).replace(tok, lb)
    Path(sch).write_text(text, encoding="utf-8")
    return n_a + n_b


def replace_text(path: Path, old: str, new: str, count: int = 1) -> None:
    text = Path(path).read_text(encoding="utf-8")
    if text.count(old) != count:
        raise EditError(f"expected {count}x {old!r} in {path}, found {text.count(old)}")
    Path(path).write_text(text.replace(old, new), encoding="utf-8")
