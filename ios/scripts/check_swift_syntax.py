"""Parse every Swift file under ios/ with tree-sitter and report syntax errors.

This is a Windows-friendly static check. It does not type-check or build; it
only catches malformed Swift before the code reaches a macOS/Xcode machine.

Usage:
    python ios/scripts/check_swift_syntax.py [path ...]
"""
from __future__ import annotations

import sys
from pathlib import Path

import tree_sitter
import tree_sitter_swift

ROOT = Path(__file__).resolve().parents[1]
LANGUAGE = tree_sitter.Language(tree_sitter_swift.language())
PARSER = tree_sitter.Parser(LANGUAGE)


def check(path: Path) -> list[str]:
    source = path.read_bytes()
    tree = PARSER.parse(source)
    problems: list[str] = []

    def walk(node: tree_sitter.Node) -> None:
        if node.type == "ERROR" or node.is_missing:
            line = node.start_point[0] + 1
            column = node.start_point[1] + 1
            text = source[node.start_byte:node.end_byte].decode("utf-8", "replace")
            snippet = " ".join(text.split())[:120]
            problems.append(f"{path}:{line}:{column}: {node.type} {snippet!r}")
        for child in node.children:
            walk(child)

    walk(tree.root_node)
    return problems


def main(argv: list[str]) -> int:
    targets = [Path(arg) for arg in argv[1:]] or [ROOT / "Sources", ROOT / "Tests", ROOT / "UITests"]
    files: list[Path] = []
    for target in targets:
        if target.is_dir():
            files.extend(sorted(target.rglob("*.swift")))
        elif target.suffix == ".swift":
            files.append(target)
    failures = 0
    for path in files:
        problems = check(path)
        if problems:
            failures += len(problems)
            for problem in problems:
                print(problem)
    print(f"checked {len(files)} Swift files, {failures} syntax problem(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
