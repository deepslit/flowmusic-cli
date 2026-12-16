"""Keep scripts, tests and future package modules reviewable."""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def violations(path: Path) -> list[str]:
    source = path.read_text(encoding="utf-8")
    problems: list[str] = []
    if len(source.splitlines()) > 350:
        problems.append(f"{path}: file exceeds 350 lines")
    for node in ast.walk(ast.parse(source, filename=str(path))):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.end_lineno and node.end_lineno - node.lineno + 1 > 80:
                problems.append(f"{path}:{node.lineno}: {node.name} exceeds 80 lines")
    return problems


if __name__ == "__main__":
    failures = [
        error
        for folder in ("scripts", "tests", "src")
        for file in sorted((ROOT / folder).rglob("*.py"))
        for error in violations(file)
    ]
    for error in failures:
        print(error)
    raise SystemExit(int(bool(failures)))
