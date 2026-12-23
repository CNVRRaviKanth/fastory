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
        console.print(f"fastory v{__version__}")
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
            "[red]Error:[/red] Not inside a Fastory project (no .fastory.json found). "
            "Run this command from a project created with `fastory create`."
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
            f"[red]✖[/red] A project or directory named '{project_name}' already exists in {resolved_target}. "
            "Please choose a different name."
        )
        raise typer.Exit(code=1)

    if no_input:
        if not project_name:
            console.print("[red]Error:[/red] Project name is required when using --no-input.")
            raise typer.Exit(code=1)
        resolved_arch = arch or Architecture.LAYERED
        custom_dirs: list[str] = []
        resolved_db = db or DatabaseType.NONE
        resolved_orm = orm or ORMType.NONE
        resolved_auth = auth_type or AuthType.NONE
        resolved_docker = bool(docker) if docker is not None else False
    else:
        console.print(f"\n[bold cyan]fastory[/bold cyan] [dim]v{__version__}[/dim] — FastAPI Project Generator\n")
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
        console.print(f"[red]✖[/red] {exc}")
        raise typer.Exit(code=1)

    run_cmd = "uvicorn app.main:app --reload" if resolved_arch == Architecture.MINIMAL else "uvicorn main:app --reload"
    console.print(
        f"\n[green]✔[/green] Scaffolding project in [cyan]{project_root}[/cyan] "
        f"([bold]{resolved_arch.value}[/bold], {len(created_files)} files)\n"
        f"\n[bold]Done.[/bold] Now run:\n\n"
        f"  [cyan]cd {project_name}[/cyan]\n"
        f"  [cyan]pip install -r requirements.txt[/cyan]\n"
        f"  [cyan]{run_cmd}[/cyan]\n"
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
            f"[red]Error:[/red] Unknown component type '{component_type}'. "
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
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1)

    if missing_dirs:
        dirs_display = ", ".join(f"{d}/" for d in missing_dirs)
        restore_cmd = " ".join(missing_dirs)
        console.print(f"  [yellow]warning[/yellow] Missing directory(s) skipped: {dirs_display}")
        console.print(f"  [dim]Run `fastory add dir {restore_cmd}` to restore them.[/dim]")

    for path in created:
        console.print(f"  [green]created[/green] {path.relative_to(project_root)}")
    for path in skipped:
        console.print(
            f"  [yellow]exists[/yellow]  {path.relative_to(project_root)} "
            "(a file with this name already exists; choose another name or use --force)"
        )

    if skipped and not created:
        console.print(
            f"[red]✖[/red] Component '{name}' already exists. Please choose another name or pass --force to overwrite."
        )
        raise typer.Exit(code=1)

    if missing_dirs and not created and not skipped:
        console.print(
            "[red]✖[/red] No files were generated because all target directories are missing."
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
        console.print("[cyan]All integrations (database, auth, docker) are already included in this project.[/cyan]")
        return

    renderer = TemplateRenderer()
    if choice == "database":
        db, orm = prompt_database_and_orm()
        created = apply_database(project_root, config, renderer, db, orm)
        for path in created:
            console.print(f"  [cyan]created[/cyan] {path.relative_to(project_root)}")
        console.print(f"[cyan]Configured database:[/cyan] {db.value} ({orm.value})")
    elif choice == "auth":
        created = apply_auth(project_root, config, renderer, AuthType.JWT)
        for path in created:
            console.print(f"  [cyan]created[/cyan] {path.relative_to(project_root)}")
        console.print("[cyan]Configured JWT authentication.[/cyan]")
    elif choice == "docker":
        created = apply_docker(project_root, config, renderer)
        for path in created:
            console.print(f"  [cyan]created[/cyan] {path.relative_to(project_root)}")
        console.print("[cyan]Configured Docker files.[/cyan]")
    elif choice == "dir":
        dirs = prompt_missing_directories(project_root, config)
        created = apply_directories(project_root, config, renderer, dirs)
        if not created:
            console.print("[dim]No new directories were created.[/dim]")
        else:
            for path in created:
                console.print(f"  [cyan]created[/cyan] {path.relative_to(project_root)}")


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
            f"[cyan]Database ({config.database.value}/{config.orm.value}) is already included. "
            "Use --force to reconfigure.[/cyan]"
        )
        return

    db, orm = prompt_database_and_orm(database=db, orm=orm)

    renderer = TemplateRenderer()
    created = apply_database(project_root, config, renderer, db, orm, overwrite=force)
    for path in created:
        console.print(f"  [cyan]created[/cyan] {path.relative_to(project_root)}")
    console.print(f"[cyan]Configured database:[/cyan] {db.value} ({orm.value})")


@add_app.command("auth")
def add_auth_cmd(
    force: bool = typer.Option(False, "--force", "-f", help="Overwrite existing auth files."),
) -> None:
    """Add JWT authentication utilities, schemas, and routes."""
    project_root, config = _require_project_root(prompt_if_missing=True)
    if config.auth != AuthType.NONE and not force:
        console.print("[cyan]JWT authentication is already included. Use --force to overwrite.[/cyan]")
        return
    renderer = TemplateRenderer()
    created = apply_auth(project_root, config, renderer, AuthType.JWT, overwrite=force)
    for path in created:
        console.print(f"  [cyan]created[/cyan] {path.relative_to(project_root)}")
    console.print("[cyan]Configured JWT authentication.[/cyan]")


@add_app.command("docker")
def add_docker_cmd(
    force: bool = typer.Option(False, "--force", "-f", help="Overwrite existing Docker files."),
) -> None:
    """Add Dockerfile, docker-compose.yml, and .dockerignore."""
    project_root, config = _require_project_root(prompt_if_missing=True)
    if config.docker and not force:
        console.print("[cyan]Docker configuration is already included. Use --force to overwrite.[/cyan]")
        return
    renderer = TemplateRenderer()
    created = apply_docker(project_root, config, renderer, overwrite=force)
    for path in created:
        console.print(f"  [cyan]created[/cyan] {path.relative_to(project_root)}")
    console.print("[cyan]Configured Docker files.[/cyan]")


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
        console.print("[dim]No new directories were created.[/dim]")
        return

    renderer = TemplateRenderer()
    try:
        created = apply_directories(project_root, config, renderer, dirs)
    except ValueError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1)
    if not created:
        console.print("[dim]All specified directories already exist.[/dim]")
        return
    for path in created:
        console.print(f"  [cyan]created[/cyan] {path.relative_to(project_root)}")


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

    table = Table(title=f"Fastory Project Check ({report.architecture.value})")
    table.add_column("Status", style="bold", width=8)
    table.add_column("Category", width=14)
    table.add_column("Message")
    table.add_column("Suggestion")

    status_styles = {
        "PASS": "[green]PASS[/green]",
        "WARN": "[yellow]WARN[/yellow]",
        "ERROR": "[red]ERROR[/red]",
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
        f"Summary: [green]{report.passed_count} passed[/green], "
        f"[yellow]{report.warning_count} warning(s)[/yellow], "
        f"[red]{report.error_count} error(s)[/red]"
    )

    if report.error_count > 0:
        raise typer.Exit(code=1)
