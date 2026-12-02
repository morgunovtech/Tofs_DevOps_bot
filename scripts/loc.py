"""Logical lines of code per group, against the budget in pyproject.toml.

A logical line holds code: blank lines, comments and docstrings are free, so
the budget never argues against an explanation. `[tool.loc.paths]` names the
groups (a file belongs to the longest path that holds it), `[tool.loc.budget]`
the ceiling for each. `python scripts/loc.py` prints the table; `--check`
fails when a group is over its ceiling. The ceiling only goes down: a PR that
removes code lowers the number in the same change.
"""

from __future__ import annotations

import ast
import io
import sys
import tokenize
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_FREE = {tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT,
         tokenize.ENCODING, tokenize.ENDMARKER}


def logical_lines(source: str) -> int:
    docstrings: set[int] = set()
    for node in ast.walk(ast.parse(source)):
        body = getattr(node, "body", None)
        if (isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef) and body
                and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)):
            docstrings.update(range(body[0].lineno, body[0].end_lineno + 1))
    lines: set[int] = set()
    for tok in tokenize.generate_tokens(io.StringIO(source).readline):
        if tok.type not in _FREE:
            lines.update(range(tok.start[0], tok.end[0] + 1))
    return len(lines - docstrings)


def count(paths: dict[str, list[str]]) -> dict[str, int]:
    owners = sorted(((ROOT / p, group) for group, ps in paths.items() for p in ps),
                    key=lambda pair: len(pair[0].parts), reverse=True)
    totals = dict.fromkeys(paths, 0)
    for root, group in owners:
        for file in [root] if root.is_file() else sorted(root.rglob("*.py")):
            owner = next(r for r, _ in owners if file == r or r in file.parents)
            if owner == root:
                totals[group] += logical_lines(file.read_text(encoding="utf-8"))
    return totals


def main(argv: list[str]) -> int:
    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["loc"]
    totals, budget = count(config["paths"]), config["budget"]
    over = [g for g, n in totals.items() if n > budget[g]]
    for group, n in totals.items():
        print(f"{group:<8} {n:>6} / {budget[group]:<6} {'OVER' if group in over else ''}".rstrip())
    return 1 if over and "--check" in argv else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
