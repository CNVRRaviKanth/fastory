"""String, naming, and file-system helper utilities."""

from __future__ import annotations

import keyword
import re
from pathlib import Path


def validate_safe_segment(name: str, *, allow_hyphen: bool = False) -> str:
    """Validate that `name` is a single safe directory/project name without path traversal."""
    cleaned = name.strip()
    pattern = r"^[A-Za-z0-9][A-Za-z0-9_-]*$" if allow_hyphen else r"^[A-Za-z_][A-Za-z0-9_]*$"
    if not cleaned or ".." in cleaned or "/" in cleaned or "\\" in cleaned or not re.match(pattern, cleaned):
        raise ValueError(f"Invalid or unsafe name: '{name}'")
    return cleaned


def validate_python_identifier(name: str) -> str:
    """Validate that `name` converts to a valid, non-keyword Python identifier."""
    snake = to_snake_case(name)
    if not snake or not snake.isidentifier() or keyword.iskeyword(snake):
        raise ValueError(f"Invalid Python identifier: '{name}'")
    return snake


def to_snake_case(name: str) -> str:
    """Convert CamelCase, kebab-case, or space-separated names to snake_case."""
    s = name.strip().replace("-", "_").replace(" ", "_")
    s = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", s)
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s)
    s = re.sub(r"_+", "_", s)
    return s.lower().strip("_")


def to_pascal_case(name: str) -> str:
    """Convert snake_case, kebab-case, or space-separated names to PascalCase."""
    snake = to_snake_case(name)
    return "".join(part.capitalize() for part in snake.split("_") if part)


def to_kebab_case(name: str) -> str:
    """Convert a name to kebab-case."""
    return to_snake_case(name).replace("_", "-")


def pluralize(word: str) -> str:
    """Return a simple English plural form for route/table names."""
    if not word:
        return word
    lower = word.lower()
    if lower.endswith(("s", "x", "z", "ch", "sh")):
        return f"{word}es"
    if lower.endswith("y") and len(word) > 1 and lower[-2] not in "aeiou":
        return f"{word[:-1]}ies"
    return f"{word}s"


def append_unique_lines(file_path: Path, lines: list[str]) -> bool:
    """Append lines to a text file only if they are not already present.

    Returns True if the file was modified.
    """
    existing = file_path.read_text(encoding="utf-8") if file_path.exists() else ""
    existing_lines = {line.strip() for line in existing.splitlines() if line.strip()}
    new_lines = [line for line in lines if line.strip() and line.strip() not in existing_lines]
    if not new_lines:
        return False
    prefix = "" if not existing or existing.endswith("\n") else "\n"
    file_path.write_text(existing + prefix + "\n".join(new_lines) + "\n", encoding="utf-8")
    return True
