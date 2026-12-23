"""Fastory CLI entrypoint."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from fastory import __version__
from fastory.core.config import (
    Architecture,
    AuthType,
    DatabaseType,
    FastoryConfig,
    ORMType,
    find_project_root,
)
from fastory.core.renderer import TemplateRenderer
from fastory.features.component_generator import ALL_LAYERS, generate_component
from fastory.features.config_manager import (
    apply_auth,
    apply_database,
    apply_directories,
    apply_docker,
    ask_text,
    prompt_add_integration,
    prompt_configuration,
    prompt_database_and_orm,
    prompt_generate_scope,
    prompt_missing_directories,
)
from fastory.features.project_generator import create_project
from fastory.features.project_validator import validate_project

app = typer.Typer(
    name="fastory",
    help="Fastory: Python CLI toolkit to simplify and accelerate FastAPI backend development.",
    no_args_is_help=True,
)
add_app = typer.Typer(help="Add integrations (database, auth, docker) to an existing Fastory project.")
app.add_typer(add_app, name="add")

console = Console()


def _version_callback(value: bool) -> None:
    if value:
        console.print(f"[bold #C4B5FD]FASTORY[/bold #C4B5FD] [#A1A1AA]v{__version__}[/#A1A1AA]")
        raise typer.Exit()


@app.callback()
def main(
    version: bool = typer.Option(
        False,
        "--version",
        "-v",
        callback=_version_callback,
        is_eager=True,
        help="Show the Fastory CLI version and exit.",
    ),
) -> None:
    """Fastory CLI."""


def _require_project_root(*, prompt_if_missing: bool = False) -> tuple[Path, FastoryConfig]:
    root = find_project_root()
    if root is None and prompt_if_missing:
        folder = ask_text(
            "Please enter the project / folder path:",
            validate=lambda val: bool(val.strip()) or "Enter a valid folder path",
        )
        root = find_project_root(Path(folder))
    if root is None:
        console.print(
            "[#FB7185]Error:[/#FB7185] Not inside a Fastory project (no .fastory.json found). "
            "Run this command from a project created with [#818CF8]fastory create[/#818CF8]."
        )
        raise typer.Exit(code=1)
    return root, FastoryConfig.load(root)


@app.command()
def create(
    project_name: Optional[str] = typer.Argument(None, help="Name of the new FastAPI project."),
    arch: Optional[Architecture] = typer.Option(
        None,
        "--arch",
        "-a",
        help="Project architecture template (layered, minimal, modular).",
    ),
    db: Optional[DatabaseType] = typer.Option(
        None,
        "--db",
        help="Database backend (postgresql, mysql, sqlite, none).",
    ),
    orm: Optional[ORMType] = typer.Option(
        None,
        "--orm",
        help="ORM library (sqlalchemy, sqlmodel, none).",
    ),
    auth: Optional[bool] = typer.Option(
        None,
        "--auth/--no-auth",
        help="Enable or disable JWT authentication.",
    ),
    docker: Optional[bool] = typer.Option(
        None,
        "--docker/--no-docker",
        help="Include Dockerfile and docker-compose.yml.",
    ),
    no_input: bool = typer.Option(
        False,
        "--no-input",
        help="Skip interactive prompts and use defaults for unspecified options.",
    ),
    target_dir: Path = typer.Option(
        Path("."),
        "--dir",
        "-d",
        help="Parent directory where the project folder will be created.",
    ),
) -> None:
    """Create a new FastAPI project with the selected architecture and integrations."""
    auth_type: Optional[AuthType] = None
    if auth is not None:
        auth_type = AuthType.JWT if auth else AuthType.NONE

    resolved_target = target_dir.resolve()
    if project_name and (resolved_target / project_name).exists():
        console.print(
            f"[#FB7185]✖[/#FB7185] A project or directory named '[#C4B5FD]{project_name}[/#C4B5FD]' already exists in "
            f"[#38BDF8]{resolved_target}[/#38BDF8]. Please choose a different name."
        )
        raise typer.Exit(code=1)

    if no_input:
        if not project_name:
            console.print("[#FB7185]Error:[/#FB7185] Project name is required when using [#818CF8]--no-input[/#818CF8].")
            raise typer.Exit(code=1)
        resolved_arch = arch or Architecture.LAYERED
        custom_dirs: list[str] = []
        resolved_db = db or DatabaseType.NONE
        resolved_orm = orm or ORMType.NONE
        resolved_auth = auth_type or AuthType.NONE
        resolved_docker = bool(docker) if docker is not None else False
    else:
        console.print(
            f"\n[bold #C4B5FD]FASTORY[/bold #C4B5FD] [#A1A1AA]v{__version__} — FastAPI Project Generator[/#A1A1AA]\n"
        )
        if not project_name:
            def _validate_project_name(val: str) -> bool | str:
                cleaned = val.strip()
                if not cleaned or "/" in cleaned or "\\" in cleaned:
                    return "Enter a valid folder name without slashes"
                if (resolved_target / cleaned).exists():
                    return f"'{cleaned}' already exists in {resolved_target}; choose a different name"
                return True

            project_name = ask_text(
                "Please enter the project / folder name:",
                validate=_validate_project_name,
            )
        resolved_arch, custom_dirs, resolved_db, resolved_orm, resolved_auth, resolved_docker = prompt_configuration(
            architecture=arch,
            database=db,
            orm=orm,
            auth=auth_type,
            docker=docker,
        )

    try:
        project_root, created_files = create_project(
            project_name=project_name,
            target_dir=target_dir,
            architecture=resolved_arch,
            database=resolved_db,
            orm=resolved_orm,
            auth=resolved_auth,
            docker=resolved_docker,
            custom_dirs=custom_dirs,
        )
    except (FileExistsError, ValueError) as exc:
        console.print(f"[#FB7185]✖[/#FB7185] {exc}")
        raise typer.Exit(code=1)

    run_cmd = "uvicorn app.main:app --reload" if resolved_arch == Architecture.MINIMAL else "uvicorn main:app --reload"
    console.print(
        f"\n[#4ADE80]✔[/#4ADE80] Scaffolding project in [#38BDF8]{project_root}[/#38BDF8] "
        f"([#C4B5FD]{resolved_arch.value}[/#C4B5FD], [#A1A1AA]{len(created_files)} files[/#A1A1AA])\n"
        f"\n[bold #A78BFA]Done.[/] [#A1A1AA]Now run:[/#A1A1AA]\n\n"
        f"  [#818CF8]cd {project_name}[/#818CF8]\n"
        f"  [#818CF8]pip install -r requirements.txt[/#818CF8]\n"
        f"  [#818CF8]{run_cmd}[/#818CF8]\n"
    )


@app.command()
def generate(
    component_type: str = typer.Argument(
        ...,
        help="Component to generate: model, resource, schema, route, service, or repository.",
    ),
    name: str = typer.Argument(..., help="Entity name (e.g. Product, User, OrderItem)."),
    only: Optional[str] = typer.Option(
        None,
        "--only",
        help="Comma-separated layers to generate (model,schema,repository,service,route).",
    ),
    crud: bool = typer.Option(
        True,
        "--crud/--no-crud",
        help="Generate full CRUD endpoints and operations.",
    ),
    force: bool = typer.Option(
        False,
        "--force",
        "-f",
        help="Overwrite existing files if they already exist.",
    ),
    all_dirs: Optional[bool] = typer.Option(
        None,
        "--all-dirs/--standard-only",
        help="Generate files across all project directories or only standard entity layers.",
    ),
    no_input: bool = typer.Option(
        False,
        "--no-input",
        help="Skip interactive prompts and use standard layers if scope is not specified.",
    ),
) -> None:
    """Generate backend components (models, schemas, routes, services, repositories)."""
    project_root, config = _require_project_root()

    comp_lower = component_type.strip().lower()
    if only:
        layers = [item.strip().lower() for item in only.split(",") if item.strip()]
        resolved_all_dirs = bool(all_dirs) if all_dirs is not None else False
    elif comp_lower in ("model", "resource", "crud"):
        layers = list(ALL_LAYERS)
        if all_dirs is not None:
            resolved_all_dirs = all_dirs
        elif no_input:
            resolved_all_dirs = False
        else:
            resolved_all_dirs = prompt_generate_scope()
    elif comp_lower in ALL_LAYERS:
        layers = [comp_lower]
        resolved_all_dirs = False
    else:
        console.print(
            f"[#FB7185]Error:[/#FB7185] Unknown component type '{component_type}'. "
            "Use one of: model, resource, schema, route, service, repository."
        )
        raise typer.Exit(code=1)

    try:
        created, skipped, missing_dirs = generate_component(
            project_root=project_root,
            config=config,
            entity_name=name,
            layers=layers,
            crud=crud,
            force=force,
            all_dirs=resolved_all_dirs,
        )
    except ValueError as exc:
        console.print(f"[#FB7185]Error:[/#FB7185] {exc}")
        raise typer.Exit(code=1)

    if missing_dirs:
        dirs_display = ", ".join(f"{d}/" for d in missing_dirs)
        restore_cmd = " ".join(missing_dirs)
        console.print(f"  [#FBBF24]warning[/#FBBF24] Missing directory(s) skipped: [#38BDF8]{dirs_display}[/#38BDF8]")
        console.print(f"  [#A1A1AA]Run [#818CF8]fastory add dir {restore_cmd}[/#818CF8] to restore them.[/#A1A1AA]")

    for path in created:
        console.print(f"  [#4ADE80]created[/#4ADE80] [#C4B5FD]{path.relative_to(project_root)}[/#C4B5FD]")
    for path in skipped:
        console.print(
            f"  [#FBBF24]exists[/#FBBF24]  [#38BDF8]{path.relative_to(project_root)}[/#38BDF8] "
            "[#A1A1AA](a file with this name already exists; choose another name or use --force)[/#A1A1AA]"
        )

    if skipped and not created:
        console.print(
            f"[#FB7185]✖[/#FB7185] Component '[#C4B5FD]{name}[/#C4B5FD]' already exists. "
            "Please choose another name or pass [#818CF8]--force[/#818CF8] to overwrite."
        )
        raise typer.Exit(code=1)

    if missing_dirs and not created and not skipped:
        console.print(
            "[#FB7185]✖[/#FB7185] No files were generated because all target directories are missing."
        )
        raise typer.Exit(code=1)


@add_app.callback(invoke_without_command=True)
def add_main(ctx: typer.Context) -> None:
    """Interactively add an integration if no subcommand is given."""
    if ctx.invoked_subcommand is not None:
        return

    project_root, config = _require_project_root(prompt_if_missing=True)
    choice = prompt_add_integration(config)
    if choice is None:
        console.print("[#38BDF8]All integrations (database, auth, docker) are already included in this project.[/#38BDF8]")
        return

    renderer = TemplateRenderer()
    if choice == "database":
        db, orm = prompt_database_and_orm()
        created = apply_database(project_root, config, renderer, db, orm)
        for path in created:
            console.print(f"  [#4ADE80]created[/#4ADE80] [#C4B5FD]{path.relative_to(project_root)}[/#C4B5FD]")
        console.print(f"[#4ADE80]✔ Configured database:[/#4ADE80] [#C4B5FD]{db.value}[/#C4B5FD] ([#A1A1AA]{orm.value}[/#A1A1AA])")
    elif choice == "auth":
        created = apply_auth(project_root, config, renderer, AuthType.JWT)
        for path in created:
            console.print(f"  [#4ADE80]created[/#4ADE80] [#C4B5FD]{path.relative_to(project_root)}[/#C4B5FD]")
        console.print("[#4ADE80]✔ Configured JWT authentication.[/#4ADE80]")
    elif choice == "docker":
        created = apply_docker(project_root, config, renderer)
        for path in created:
            console.print(f"  [#4ADE80]created[/#4ADE80] [#C4B5FD]{path.relative_to(project_root)}[/#C4B5FD]")
        console.print("[#4ADE80]✔ Configured Docker files.[/#4ADE80]")
    elif choice == "dir":
        dirs = prompt_missing_directories(project_root, config)
        created = apply_directories(project_root, config, renderer, dirs)
        if not created:
            console.print("[#A1A1AA]No new directories were created.[/#A1A1AA]")
        else:
            for path in created:
                console.print(f"  [#4ADE80]created[/#4ADE80] [#C4B5FD]{path.relative_to(project_root)}[/#C4B5FD]")


@add_app.command("database")
def add_database_cmd(
    db: Optional[DatabaseType] = typer.Option(None, "--db", help="Database backend."),
    orm: Optional[ORMType] = typer.Option(None, "--orm", help="ORM library."),
    force: bool = typer.Option(False, "--force", "-f", help="Overwrite existing database files."),
) -> None:
    """Add or update database and ORM configuration."""
    project_root, config = _require_project_root(prompt_if_missing=True)
    if config.database != DatabaseType.NONE and config.orm != ORMType.NONE and not force:
        console.print(
            f"[#38BDF8]Database ({config.database.value}/{config.orm.value}) is already included. "
            "Use [#818CF8]--force[/#818CF8] to reconfigure.[/#38BDF8]"
        )
        return

    db, orm = prompt_database_and_orm(database=db, orm=orm)

    renderer = TemplateRenderer()
    created = apply_database(project_root, config, renderer, db, orm, overwrite=force)
    for path in created:
        console.print(f"  [#4ADE80]created[/#4ADE80] [#C4B5FD]{path.relative_to(project_root)}[/#C4B5FD]")
    console.print(f"[#4ADE80]✔ Configured database:[/#4ADE80] [#C4B5FD]{db.value}[/#C4B5FD] ([#A1A1AA]{orm.value}[/#A1A1AA])")


@add_app.command("auth")
def add_auth_cmd(
    force: bool = typer.Option(False, "--force", "-f", help="Overwrite existing auth files."),
) -> None:
    """Add JWT authentication utilities, schemas, and routes."""
    project_root, config = _require_project_root(prompt_if_missing=True)
    if config.auth != AuthType.NONE and not force:
        console.print("[#38BDF8]JWT authentication is already included. Use [#818CF8]--force[/#818CF8] to overwrite.[/#38BDF8]")
        return
    renderer = TemplateRenderer()
    created = apply_auth(project_root, config, renderer, AuthType.JWT, overwrite=force)
    for path in created:
        console.print(f"  [#4ADE80]created[/#4ADE80] [#C4B5FD]{path.relative_to(project_root)}[/#C4B5FD]")
    console.print("[#4ADE80]✔ Configured JWT authentication.[/#4ADE80]")


@add_app.command("docker")
def add_docker_cmd(
    force: bool = typer.Option(False, "--force", "-f", help="Overwrite existing Docker files."),
) -> None:
    """Add Dockerfile, docker-compose.yml, and .dockerignore."""
    project_root, config = _require_project_root(prompt_if_missing=True)
    if config.docker and not force:
        console.print("[#38BDF8]Docker configuration is already included. Use [#818CF8]--force[/#818CF8] to overwrite.[/#38BDF8]")
        return
    renderer = TemplateRenderer()
    created = apply_docker(project_root, config, renderer, overwrite=force)
    for path in created:
        console.print(f"  [#4ADE80]created[/#4ADE80] [#C4B5FD]{path.relative_to(project_root)}[/#C4B5FD]")
    console.print("[#4ADE80]✔ Configured Docker files.[/#4ADE80]")


@add_app.command("dir")
def add_dir_cmd(
    names: Optional[list[str]] = typer.Argument(
        None,
        help="Directory name(s) to create (prompts for missing/custom directories if omitted).",
    ),
) -> None:
    """Restore missing standard directories or create new custom directories."""
    project_root, config = _require_project_root(prompt_if_missing=True)
    dirs = list(names) if names else prompt_missing_directories(project_root, config)
    if not dirs:
        console.print("[#A1A1AA]No new directories were created.[/#A1A1AA]")
        return

    renderer = TemplateRenderer()
    try:
        created = apply_directories(project_root, config, renderer, dirs)
    except ValueError as exc:
        console.print(f"[#FB7185]Error:[/#FB7185] {exc}")
        raise typer.Exit(code=1)
    if not created:
        console.print("[#A1A1AA]All specified directories already exist.[/#A1A1AA]")
        return
    for path in created:
        console.print(f"  [#4ADE80]created[/#4ADE80] [#C4B5FD]{path.relative_to(project_root)}[/#C4B5FD]")


@app.command()
def check(
    path: Path = typer.Option(Path("."), "--path", "-p", help="Path to the FastAPI project root."),
    arch: Optional[Architecture] = typer.Option(
        None,
        "--arch",
        "-a",
        help="Architecture to validate against (auto-detected if omitted).",
    ),
) -> None:
    """Inspect an existing FastAPI project for structure, dependencies, and config issues."""
    report = validate_project(path, architecture=arch)

    table = Table(title=f"[bold #A78BFA]FASTORY Project Check[/bold #A78BFA] [#A1A1AA]({report.architecture.value})[/#A1A1AA]")
    table.add_column("Status", style="bold", width=8)
    table.add_column("Category", style="#818CF8", width=14)
    table.add_column("Message", style="#F9FAFB")
    table.add_column("Suggestion", style="#A1A1AA")

    status_styles = {
        "PASS": "[#4ADE80]PASS[/#4ADE80]",
        "WARN": "[#FBBF24]WARN[/#FBBF24]",
        "ERROR": "[#FB7185]ERROR[/#FB7185]",
    }

    for item in report.results:
        table.add_row(
            status_styles[item.status],
            item.category,
            item.message,
            item.suggestion or "",
        )

    console.print(table)
    console.print(
        f"[#A1A1AA]Summary:[/#A1A1AA] [#4ADE80]{report.passed_count} passed[/#4ADE80], "
        f"[#FBBF24]{report.warning_count} warning(s)[/#FBBF24], "
        f"[#FB7185]{report.error_count} error(s)[/#FB7185]"
    )

    if report.error_count > 0:
        raise typer.Exit(code=1)
