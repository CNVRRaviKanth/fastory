"""Project Generator: scaffolds a complete FastAPI project structure."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from fastory.core.config import (
    Architecture,
    AuthType,
    DatabaseType,
    FastoryConfig,
    ORMType,
)
from fastory.core.renderer import TemplateRenderer
from fastory.core.utils import (
    to_snake_case,
    validate_python_identifier,
    validate_safe_segment,
)
from fastory.features.config_manager import apply_auth, apply_database, apply_docker


def create_project(
    project_name: str,
    target_dir: Path,
    architecture: Architecture = Architecture.LAYERED,
    database: DatabaseType = DatabaseType.NONE,
    orm: ORMType = ORMType.NONE,
    auth: AuthType = AuthType.NONE,
    docker: bool = False,
    custom_dirs: Optional[list[str]] = None,
) -> tuple[Path, list[Path]]:
    """Create a new FastAPI project in `target_dir / project_name`.

    Returns the project root path and a list of created file paths.
    """
    safe_name = validate_safe_segment(project_name, allow_hyphen=True)
    resolved_target = target_dir.resolve()
    project_root = (resolved_target / safe_name).resolve()
    if not project_root.is_relative_to(resolved_target):
        raise ValueError(f"Unsafe project path: {project_root}")
    if project_root.exists() and any(project_root.iterdir()):
        raise FileExistsError(f"Target directory already exists and is not empty: {project_root}")

    project_root.mkdir(parents=True, exist_ok=True)
    renderer = TemplateRenderer()
    project_snake = to_snake_case(project_name)

    context = {
        "project_name": project_name,
        "project_snake": project_snake,
        "architecture": architecture.value,
        "database": database.value,
        "orm": orm.value,
        "auth": auth.value,
    }

    created_files: list[Path] = []

    # 1. Base project files
    base_files = [
        ("base/gitignore.j2", project_root / ".gitignore"),
        ("base/env.example.j2", project_root / ".env.example"),
        ("base/requirements.txt.j2", project_root / "requirements.txt"),
        ("base/readme.md.j2", project_root / "README.md"),
    ]
    if architecture != Architecture.CUSTOM or "tests" in (custom_dirs or []):
        base_files.extend(
            [
                ("base/init.py.j2", project_root / "tests/__init__.py"),
                ("base/test_health.py.j2", project_root / "tests/test_health.py"),
            ]
        )
    for tmpl, dest in base_files:
        if renderer.render_to_file(tmpl, dest, context):
            created_files.append(dest)

    # 2. Architecture-specific structure
    if architecture == Architecture.CUSTOM:
        dirs_to_create = [validate_python_identifier(d) for d in (custom_dirs or [])]
        for folder in dirs_to_create:
            init_path = project_root / folder / "__init__.py"
            if renderer.render_to_file("base/init.py.j2", init_path, {"package_doc": f"{folder} package."}):
                created_files.append(init_path)

        arch_files = [("architectures/layered/config.py.j2", project_root / "config.py")]
        if "routes" in dirs_to_create:
            arch_files.extend(
                [
                    ("architectures/layered/main.py.j2", project_root / "main.py"),
                    ("architectures/layered/health_route.py.j2", project_root / "routes/health.py"),
                ]
            )
        else:
            main_dest = project_root / "main.py"
            main_dest.write_text(
                f'"""Application entrypoint for {project_name}."""\n\n'
                "from fastapi import FastAPI\n\n"
                "from config import settings\n\n"
                "app = FastAPI(title=settings.APP_NAME, debug=settings.DEBUG)\n\n"
                '# fastory:routers\n\n'
                '@app.get("/health", tags=["Health"])\n'
                "def health_check() -> dict[str, str]:\n"
                '    return {"status": "ok"}\n',
                encoding="utf-8",
            )
            created_files.append(main_dest)
    elif architecture == Architecture.LAYERED:
        packages = [
            ("core", "Core application configuration and utilities."),
            ("models", "Database models."),
            ("schemas", "Pydantic request and response schemas."),
            ("routes", "API route definitions."),
            ("services", "Business logic services."),
            ("repositories", "Data access repositories."),
            ("middleware", "Custom FastAPI middleware."),
            ("utils", "Shared helper utilities."),
        ]
        for pkg, doc in packages:
            init_path = project_root / pkg / "__init__.py"
            if renderer.render_to_file("base/init.py.j2", init_path, {"package_doc": doc}):
                created_files.append(init_path)

        arch_files = [
            ("architectures/layered/main.py.j2", project_root / "main.py"),
            ("architectures/layered/config.py.j2", project_root / "config.py"),
            ("architectures/layered/health_route.py.j2", project_root / "routes/health.py"),
        ]
    elif architecture == Architecture.MINIMAL:
        init_path = project_root / "app/__init__.py"
        if renderer.render_to_file("base/init.py.j2", init_path, {"package_doc": f"{project_name} app."}):
            created_files.append(init_path)

        arch_files = [
            ("architectures/minimal/main.py.j2", project_root / "app/main.py"),
            ("architectures/minimal/config.py.j2", project_root / "app/config.py"),
            ("architectures/minimal/routes.py.j2", project_root / "app/routes.py"),
            ("architectures/minimal/models.py.j2", project_root / "app/models.py"),
            ("architectures/minimal/schemas.py.j2", project_root / "app/schemas.py"),
        ]
    else:  # Architecture.MODULAR
        for pkg, doc in [
            ("core", "Core application configuration and utilities."),
            ("modules", "Domain feature modules."),
            ("modules/health", "Health check module."),
        ]:
            init_path = project_root / pkg / "__init__.py"
            if renderer.render_to_file("base/init.py.j2", init_path, {"package_doc": doc}):
                created_files.append(init_path)

        arch_files = [
            ("architectures/modular/main.py.j2", project_root / "main.py"),
            ("architectures/modular/config.py.j2", project_root / "core/config.py"),
            ("architectures/modular/health_router.py.j2", project_root / "modules/health/router.py"),
        ]

    for tmpl, dest in arch_files:
        if renderer.render_to_file(tmpl, dest, context):
            created_files.append(dest)

    # 3. Save .fastory.json metadata
    config = FastoryConfig(
        project_name=project_name,
        architecture=architecture,
        database=database,
        orm=orm,
        auth=auth,
        docker=docker,
        custom_dirs=list(custom_dirs or []) if architecture == Architecture.CUSTOM else [],
    )
    created_files.append(config.save(project_root))

    # 4. Apply integrations via Configuration Manager
    if database != DatabaseType.NONE:
        created_files.extend(apply_database(project_root, config, renderer, database, orm))
    if auth != AuthType.NONE:
        created_files.extend(apply_auth(project_root, config, renderer, auth))
    if docker:
        created_files.extend(apply_docker(project_root, config, renderer))

    return project_root, created_files
