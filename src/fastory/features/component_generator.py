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
LAYER_TO_DIR = {layer: folder for folder, layer in STANDARD_DIR_TO_LAYER.items()}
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
) -> tuple[list[Path], list[Path], list[str]]:
    """Generate component files for `entity_name`.

    Returns `(created_files, skipped_files, missing_dirs)`.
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
    missing_dirs: list[str] = []

    if config.architecture == Architecture.MINIMAL and not (project_root / "app").is_dir():
        missing_dirs.append("app")
        selected_layers = []
    elif config.architecture == Architecture.MODULAR:
        if not (project_root / "modules").is_dir():
            missing_dirs.append("modules")
            selected_layers = []
        else:
            init_path = project_root / f"modules/{entity_snake}/__init__.py"
            if renderer.render_to_file("base/init.py.j2", init_path, {"package_doc": f"{entity_pascal} module."}):
                created.append(init_path)
    elif config.architecture in (Architecture.LAYERED, Architecture.CUSTOM):
        existing_layers: list[str] = []
        for layer in selected_layers:
            folder = LAYER_TO_DIR[layer]
            if (project_root / folder).is_dir():
                existing_layers.append(layer)
            else:
                if folder not in missing_dirs:
                    missing_dirs.append(folder)
        selected_layers = existing_layers

    if config.architecture in (Architecture.LAYERED, Architecture.CUSTOM):
        context["has_models"] = (project_root / "models").is_dir() and (
            "model" in selected_layers or (project_root / f"models/{entity_snake}.py").is_file()
        )
        context["has_schemas"] = (project_root / "schemas").is_dir() and (
            "schema" in selected_layers or (project_root / f"schemas/{entity_snake}.py").is_file()
        )
        context["has_repositories"] = (project_root / "repositories").is_dir() and (
            "repository" in selected_layers or (project_root / f"repositories/{entity_snake}.py").is_file()
        )
        context["has_services"] = (project_root / "services").is_dir() and (
            "service" in selected_layers or (project_root / f"services/{entity_snake}.py").is_file()
        )
    elif config.architecture == Architecture.MODULAR:
        context["has_models"] = "model" in selected_layers or (
            project_root / f"modules/{entity_snake}/models.py"
        ).is_file()
        context["has_schemas"] = "schema" in selected_layers or (
            project_root / f"modules/{entity_snake}/schemas.py"
        ).is_file()
        context["has_repositories"] = "repository" in selected_layers or (
            project_root / f"modules/{entity_snake}/repository.py"
        ).is_file()
        context["has_services"] = "service" in selected_layers or (
            project_root / f"modules/{entity_snake}/service.py"
        ).is_file()
    else:  # Architecture.MINIMAL
        context["has_models"] = "model" in selected_layers or (
            project_root / f"app/models_{entity_snake}.py"
        ).is_file()
        context["has_schemas"] = "schema" in selected_layers or (
            project_root / f"app/schemas_{entity_snake}.py"
        ).is_file()
        context["has_repositories"] = "repository" in selected_layers or (
            project_root / f"app/repository_{entity_snake}.py"
        ).is_file()
        context["has_services"] = "service" in selected_layers or (
            project_root / f"app/service_{entity_snake}.py"
        ).is_file()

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
            candidate_extras = [
                d
                for d in config.custom_dirs
                if d not in STANDARD_DIR_TO_LAYER and d not in SKIP_EXTRA_DIRS and not d.startswith(".")
            ]
        else:
            existing_extras = {
                p.name
                for p in project_root.iterdir()
                if p.is_dir()
                and not p.name.startswith(".")
                and p.name not in STANDARD_DIR_TO_LAYER
                and p.name not in SKIP_EXTRA_DIRS
            }
            if config.architecture == Architecture.LAYERED:
                existing_extras.update({"middleware", "utils"})
            candidate_extras = sorted(existing_extras)

        for extra_dir in candidate_extras:
            if not (project_root / extra_dir).is_dir():
                if extra_dir not in missing_dirs:
                    missing_dirs.append(extra_dir)
                continue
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

    if created and entity_pascal not in config.components:
        config.components.append(entity_pascal)
        config.save(project_root)

    return created, skipped, missing_dirs
