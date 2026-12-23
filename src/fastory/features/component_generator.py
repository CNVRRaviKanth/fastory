"""Component Generator: generates models, schemas, repositories, services, and routes."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

from fastory.core.config import Architecture, FastoryConfig
from fastory.core.renderer import TemplateRenderer
from fastory.core.utils import pluralize, to_pascal_case, validate_python_identifier
from fastory.features.config_manager import register_router

ALL_LAYERS = ("model", "schema", "repository", "service", "route")
STANDARD_DIR_TO_LAYER = {
    "models": "model",
    "schemas": "schema",
    "repositories": "repository",
    "services": "service",
    "routes": "route",
}
SKIP_EXTRA_DIRS = {
    "core",
    "tests",
    "app",
    "modules",
    "__pycache__",
    "dist",
    "build",
}


def _target_path(
    project_root: Path,
    architecture: Architecture,
    layer: str,
    entity_snake: str,
) -> Path:
    if architecture == Architecture.MINIMAL:
        mapping = {
            "model": project_root / f"app/models_{entity_snake}.py",
            "schema": project_root / f"app/schemas_{entity_snake}.py",
            "repository": project_root / f"app/repository_{entity_snake}.py",
            "service": project_root / f"app/service_{entity_snake}.py",
            "route": project_root / f"app/routes_{entity_snake}.py",
        }
        return mapping[layer]

    if architecture == Architecture.MODULAR:
        mapping = {
            "model": project_root / f"modules/{entity_snake}/models.py",
            "schema": project_root / f"modules/{entity_snake}/schemas.py",
            "repository": project_root / f"modules/{entity_snake}/repository.py",
            "service": project_root / f"modules/{entity_snake}/service.py",
            "route": project_root / f"modules/{entity_snake}/router.py",
        }
        return mapping[layer]

    # Architecture.LAYERED
    mapping = {
        "model": project_root / f"models/{entity_snake}.py",
        "schema": project_root / f"schemas/{entity_snake}.py",
        "repository": project_root / f"repositories/{entity_snake}.py",
        "service": project_root / f"services/{entity_snake}.py",
        "route": project_root / f"routes/{entity_snake}.py",
    }
    return mapping[layer]


def generate_component(
    project_root: Path,
    config: FastoryConfig,
    entity_name: str,
    *,
    layers: Iterable[str] = ALL_LAYERS,
    crud: bool = True,
    force: bool = False,
    all_dirs: bool = False,
) -> tuple[list[Path], list[Path]]:
    """Generate component files for `entity_name`.

    Returns `(created_files, skipped_files)`.
    """
    entity_snake = validate_python_identifier(entity_name)
    entity_pascal = to_pascal_case(entity_snake)
    entity_plural = pluralize(entity_snake)

    selected_layers = [layer.strip().lower() for layer in layers]
    invalid = [layer for layer in selected_layers if layer not in ALL_LAYERS]
    if invalid:
        raise ValueError(f"Unsupported component layer(s): {', '.join(invalid)}")

    # In minimal architecture, routes talk directly to schemas unless user explicitly asks for service/repo
    if config.architecture == Architecture.MINIMAL and list(selected_layers) == list(ALL_LAYERS):
        selected_layers = ["model", "schema", "route"]

    if all_dirs and config.architecture == Architecture.CUSTOM and config.custom_dirs:
        allowed_standard = {
            STANDARD_DIR_TO_LAYER[d]
            for d in config.custom_dirs
            if d in STANDARD_DIR_TO_LAYER
        }
        selected_layers = [layer for layer in selected_layers if layer in allowed_standard]

    renderer = TemplateRenderer()
    context = {
        "entity_snake": entity_snake,
        "entity_pascal": entity_pascal,
        "entity_plural": entity_plural,
        "architecture": config.architecture.value,
        "orm": config.orm.value,
        "crud": crud,
    }

    created: list[Path] = []
    skipped: list[Path] = []

    if config.architecture == Architecture.MODULAR:
        init_path = project_root / f"modules/{entity_snake}/__init__.py"
        if renderer.render_to_file("base/init.py.j2", init_path, {"package_doc": f"{entity_pascal} module."}):
            created.append(init_path)

    for layer in selected_layers:
        dest = _target_path(project_root, config.architecture, layer, entity_snake)
        template_name = f"components/{layer}.py.j2"
        if renderer.render_to_file(template_name, dest, context, overwrite=force):
            created.append(dest)
        else:
            skipped.append(dest)

    if "route" in selected_layers:
        if config.architecture == Architecture.MINIMAL:
            import_stmt = f"from app.routes_{entity_snake} import router as {entity_snake}_router"
        elif config.architecture == Architecture.MODULAR:
            import_stmt = f"from modules.{entity_snake}.router import router as {entity_snake}_router"
        else:
            import_stmt = f"from routes.{entity_snake} import router as {entity_snake}_router"
        register_router(project_root, config.architecture, import_stmt, f"{entity_snake}_router")

    if all_dirs:
        if config.architecture == Architecture.CUSTOM and config.custom_dirs:
            extra_dirs = [
                d
                for d in config.custom_dirs
                if d not in STANDARD_DIR_TO_LAYER and d not in SKIP_EXTRA_DIRS and not d.startswith(".")
            ]
        else:
            extra_dirs = sorted(
                p.name
                for p in project_root.iterdir()
                if p.is_dir()
                and not p.name.startswith(".")
                and p.name not in STANDARD_DIR_TO_LAYER
                and p.name not in SKIP_EXTRA_DIRS
            )

        for extra_dir in extra_dirs:
            dest = project_root / extra_dir / f"{entity_snake}.py"
            extra_ctx = {
                **context,
                "dir_name": extra_dir,
                "dir_pascal": to_pascal_case(extra_dir),
            }
            if renderer.render_to_file("components/custom_layer.py.j2", dest, extra_ctx, overwrite=force):
                created.append(dest)
            else:
                skipped.append(dest)

    if entity_pascal not in config.components:
        config.components.append(entity_pascal)
        config.save(project_root)

    return created, skipped
