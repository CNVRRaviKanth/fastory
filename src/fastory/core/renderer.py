"""Jinja2 template rendering engine and safe file writer."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from jinja2 import Environment, PackageLoader, StrictUndefined


class TemplateRenderer:
    """Renders packaged Jinja2 templates into target project files."""

    def __init__(self) -> None:
        self.env = Environment(
            loader=PackageLoader("fastory", "templates"),
            undefined=StrictUndefined,
            trim_blocks=True,
            lstrip_blocks=True,
            keep_trailing_newline=True,
        )

    def render_string(self, template_name: str, context: dict[str, Any]) -> str:
        """Render a template by relative path under `templates/`."""
        template = self.env.get_template(template_name)
        return template.render(**context)

    def render_to_file(
        self,
        template_name: str,
        dest_path: Path,
        context: dict[str, Any],
        *,
        overwrite: bool = False,
    ) -> bool:
        """Render a template and write it to `dest_path`.

        Returns True if written, False if skipped because file exists and overwrite=False.
        """
        if dest_path.exists() and not overwrite:
            return False
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        content = self.render_string(template_name, context)
        dest_path.write_text(content, encoding="utf-8")
        return True
