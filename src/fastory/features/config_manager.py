"""Configuration Manager: interactive setup and post-creation integrations."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import questionary
import typer
from questionary import Choice, Style
from rich.console import Console

from fastory.core.config import (
    Architecture,
    AuthType,
    DatabaseType,
    FastoryConfig,
    ORMType,
)
from fastory.core.renderer import TemplateRenderer
from fastory.core.utils import (
    append_unique_lines,
    to_snake_case,
    validate_python_identifier,
)

_console = Console()

# Fastory interactive prompt theme
PROMPT_STYLE = Style(
    [
        ("qmark", "fg:#A78BFA bold"),
        ("question", "fg:#F9FAFB bold"),
        ("answer", "fg:#C4B5FD bold"),
        ("pointer", "bg:#2E264D fg:#A78BFA bold"),
        ("highlighted", "bg:#2E264D fg:#C4B5FD bold"),
        ("selected", "fg:#C4B5FD"),
        ("instruction", "fg:#A1A1AA"),
        ("text", "fg:#F9FAFB"),
    ]
)

STANDARD_CUSTOM_DIRS: list[tuple[str, str]] = [
    ("models", "Database/ORM models"),
    ("schemas", "Pydantic request/response schemas"),
    ("routes", "API route endpoints"),
    ("services", "Business logic layer"),
    ("repositories", "Data access / CRUD repository layer"),
    ("core", "Core config, database & security"),
    ("middleware", "Custom FastAPI middleware"),
    ("utils", "Shared helper utilities"),
    ("tests", "Pytest test suite"),
]


def _ask_select(message: str, choices: list[Choice], default: object = None) -> object:
    answer = questionary.select(
        message,
        choices=choices,
        default=default,
        style=PROMPT_STYLE,
        qmark="?",
        pointer="❯",
        use_arrow_keys=True,
        use_shortcuts=False,
        instruction="(↑/↓ to move, Enter to confirm)",
    ).ask()
    if answer is None:
        raise typer.Abort()
    return answer


def _ask_confirm(message: str, default: bool = True) -> bool:
    """Yes/No selector that requires pressing Enter (never auto-advances on keypress)."""
    choices = [
        Choice("Yes", value=True),
        Choice("No", value=False),
    ]
    return bool(_ask_select(message, choices=choices, default=default))


def ask_text(message: str, validate: object = None, default: str = "") -> str:
    answer = questionary.text(
        message,
        default=default,
        validate=validate,
        style=PROMPT_STYLE,
        qmark="?",
    ).ask()
    if answer is None:
        raise typer.Abort()
    return answer.strip()


def _ask_text(message: str, validate: object = None, default: str = "") -> str:
    return ask_text(message, validate=validate, default=default)


def prompt_missing_directories(project_root: Path, config: FastoryConfig) -> list[str]:
    """Prompt to restore missing standard directories and/or add custom-named directories."""
    missing_standard = [
        (dir_name, desc)
        for dir_name, desc in STANDARD_CUSTOM_DIRS
        if not (project_root / dir_name).is_dir()
    ]

    selected: list[str] = []
    if missing_standard:
        _console.print("\n[bold #A78BFA]Missing Standard Directories[/bold #A78BFA]")
        for dir_name, desc in missing_standard:
            if _ask_confirm(f"Create missing {dir_name}/ ({desc})?", default=False):
                selected.append(dir_name)
    else:
        _console.print("\n[#A1A1AA]All standard directories already exist.[/#A1A1AA]")

    add_more = _ask_confirm("Do you want to create custom directories with your own names?", default=not bool(missing_standard))
    if add_more:
        count_str = ask_text(
            "How many custom directories do you want to create?",
            validate=lambda val: (val.strip().isdigit() and int(val.strip()) > 0) or "Please enter a positive number (e.g. 1, 2, 3)",
        )
        count = int(count_str)
        for idx in range(1, count + 1):
            custom_name = ask_text(
                f"Name for custom directory {idx}/{count}:",
                validate=lambda val: _validate_custom_dir_input(val, selected, project_root),
            )
            selected.append(validate_python_identifier(custom_name))

    return selected


def apply_directories(
    project_root: Path,
    config: FastoryConfig,
    renderer: TemplateRenderer,
    directories: list[str],
) -> list[Path]:
    """Create one or more package directories with __init__.py in an existing project."""
    created: list[Path] = []
    updated_config = False
    resolved_root = project_root.resolve()

    for raw_name in directories:
        dir_name = validate_python_identifier(raw_name)
        init_path = (resolved_root / dir_name / "__init__.py").resolve()
        if not init_path.is_relative_to(resolved_root):
            raise ValueError(f"Unsafe directory path: {raw_name}")
        if renderer.render_to_file("base/init.py.j2", init_path, {"package_doc": f"{dir_name} package."}):
            created.append(init_path)
        if config.architecture == Architecture.CUSTOM and dir_name not in config.custom_dirs:
            config.custom_dirs.append(dir_name)
            updated_config = True

    if updated_config:
        config.save(project_root)

    return created


def prompt_generate_scope() -> bool:
    """Ask whether to generate only standard layers or files across all project directories."""
    return bool(
        _ask_select(
            "Select generation scope:",
            choices=[
                Choice(
                    "Standard layers (default) — Generates files only for models, schemas, repositories, services, and routes",
                    value=False,
                ),
                Choice(
                    "All project directories   — Generates standard layers plus <name>.py in all other project directories",
                    value=True,
                ),
            ],
            default=False,
        )
    )


def prompt_add_integration(config: FastoryConfig) -> Optional[str]:
    """Prompt user to pick from integrations not yet included in the project."""
    choices: list[Choice] = []
    if config.database == DatabaseType.NONE or config.orm == ORMType.NONE:
        choices.append(Choice("database     — Configure PostgreSQL, MySQL, or SQLite + ORM", value="database"))
    if config.auth == AuthType.NONE:
        choices.append(Choice("auth         — Add JWT authentication & /auth routes", value="auth"))
    if not config.docker:
        choices.append(Choice("docker       — Add Dockerfile & docker-compose.yml", value="docker"))
    choices.append(Choice("dir          — Restore missing or add custom directories", value="dir"))

    return str(
        _ask_select(
            "Select what to add to your project:",
            choices=choices,
            default=choices[0].value,
        )
    )


def _validate_custom_dir_input(
    val: str,
    selected: list[str],
    project_root: Optional[Path] = None,
) -> bool | str:
    """Validate custom directory name upfront (valid Python identifier and unique)."""
    try:
        snake = validate_python_identifier(val)
    except ValueError as exc:
        return str(exc)
    if snake in selected:
        return f"'{snake}' is already selected"
    if project_root is not None and (project_root / snake).exists():
        return f"'{snake}' already exists in {project_root}"
    return True


def prompt_custom_directories() -> list[str]:
    """Prompt user to pick standard directories (Yes/No) and add custom named directories."""
    _console.print("\n[bold #A78BFA]Custom Directory Structure[/bold #A78BFA]")
    _console.print("[#A1A1AA]Choose which standard directories to include, then add any custom ones.[/#A1A1AA]\n")

    selected: list[str] = []
    for dir_name, desc in STANDARD_CUSTOM_DIRS:
        include = _ask_confirm(f"Include {dir_name}/ ({desc})?", default=True)
        if include:
            selected.append(dir_name)

    add_more = _ask_confirm("Do you want to create custom directories with your own names?", default=False)
    if add_more:
        count_str = _ask_text(
            "How many custom directories do you want to create?",
            validate=lambda val: (val.strip().isdigit() and int(val.strip()) > 0) or "Please enter a positive number (e.g. 1, 2, 3)",
        )
        count = int(count_str)
        for idx in range(1, count + 1):
            custom_name = _ask_text(
                f"Name for custom directory {idx}/{count}:",
                validate=lambda val: _validate_custom_dir_input(val, selected),
            )
            selected.append(validate_python_identifier(custom_name))

    return selected


def prompt_database_and_orm(
    *,
    database: Optional[DatabaseType] = None,
    orm: Optional[ORMType] = None,
) -> tuple[DatabaseType, ORMType]:
    """Interactively select database and ORM using arrow keys."""
    if database is None:
        db_choice = _ask_select(
            "Select a database:",
            choices=[
                Choice("SQLite       — Local file database (zero setup)", value=DatabaseType.SQLITE.value),
                Choice("PostgreSQL   — Production relational database", value=DatabaseType.POSTGRESQL.value),
                Choice("MySQL        — Popular relational database", value=DatabaseType.MYSQL.value),
                Choice("None         — Skip database setup", value=DatabaseType.NONE.value),
            ],
            default=DatabaseType.SQLITE.value,
        )
        database = DatabaseType(str(db_choice))

    if orm is None:
        if database == DatabaseType.NONE:
            orm = ORMType.NONE
        else:
            orm_choice = _ask_select(
                "Select an ORM:",
                choices=[
                    Choice("SQLAlchemy   — Mature 2.0 ORM & session management", value=ORMType.SQLALCHEMY.value),
                    Choice("SQLModel     — Pydantic + SQLAlchemy combined", value=ORMType.SQLMODEL.value),
                    Choice("None         — Raw driver / custom queries", value=ORMType.NONE.value),
                ],
                default=ORMType.SQLALCHEMY.value,
            )
            orm = ORMType(str(orm_choice))

    return database, orm


def prompt_configuration(
    *,
    architecture: Optional[Architecture] = None,
    database: Optional[DatabaseType] = None,
    orm: Optional[ORMType] = None,
    auth: Optional[AuthType] = None,
    docker: Optional[bool] = None,
) -> tuple[Architecture, list[str], DatabaseType, ORMType, AuthType, bool]:
    """Interactively prompt for any unspecified configuration options (npm-style)."""
    custom_dirs: list[str] = []

    if architecture is None:
        arch_choice = _ask_select(
            "Select project architecture:",
            choices=[
                Choice(
                    "Layered  — Gets: models/, schemas/, routes/, services/, repositories/, core/, middleware/, utils/, tests/",
                    value=Architecture.LAYERED.value,
                ),
                Choice(
                    "Minimal  — Gets: compact app/ (main.py, config.py, routes.py, models.py, schemas.py) + tests/",
                    value=Architecture.MINIMAL.value,
                ),
                Choice(
                    "Modular  — Gets: feature-based modules/<feature>/ + core/ + tests/",
                    value=Architecture.MODULAR.value,
                ),
                Choice(
                    "Custom   — Pick standard folders (Yes/No) + create your own custom directories",
                    value=Architecture.CUSTOM.value,
                ),
            ],
            default=Architecture.LAYERED.value,
        )
        architecture = Architecture(str(arch_choice))

    if architecture == Architecture.CUSTOM:
        custom_dirs = prompt_custom_directories()

    database, orm = prompt_database_and_orm(database=database, orm=orm)

    if auth is None:
        use_jwt = _ask_confirm("Enable JWT authentication?", default=False)
        auth = AuthType.JWT if use_jwt else AuthType.NONE

    if docker is None:
        docker = _ask_confirm("Include Docker configuration (Dockerfile & docker-compose.yml)?", default=True)

    return architecture, custom_dirs, database, orm, auth, docker


def register_router(
    project_root: Path,
    architecture: Architecture,
    import_stmt: str,
    router_alias: str,
) -> bool:
    """Insert an import and `app.include_router(...)` into main.py if marker exists."""
    main_path = project_root / ("app/main.py" if architecture == Architecture.MINIMAL else "main.py")
    if not main_path.exists():
        return False

    content = main_path.read_text(encoding="utf-8")
    if import_stmt in content or f"app.include_router({router_alias})" in content:
        return False

    lines = content.splitlines()
    new_lines: list[str] = []
    inserted_import = False
    inserted_router = False

    # Insert import after the last top-level import
    last_import_idx = -1
    for idx, line in enumerate(lines):
        if line.startswith(("import ", "from ")):
            last_import_idx = idx

    for idx, line in enumerate(lines):
        new_lines.append(line)
        if idx == last_import_idx and not inserted_import:
            new_lines.append(import_stmt)
            inserted_import = True
        if line.strip() == "# fastory:routers" and not inserted_router:
            new_lines.pop()  # place router call before marker
            new_lines.append(f"app.include_router({router_alias})")
            new_lines.append(line)
            inserted_router = True

    if not inserted_router:
        new_lines.append(f"app.include_router({router_alias})")

    main_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    return True


def _database_url_placeholder(database: DatabaseType, project_snake: str) -> str:
    if database == DatabaseType.POSTGRESQL:
        return f"postgresql+psycopg://postgres:postgres@localhost:5432/{project_snake}"
    if database == DatabaseType.MYSQL:
        return f"mysql+pymysql://root:password@localhost:3306/{project_snake}"
    if database == DatabaseType.SQLITE:
        return f"sqlite:///./{project_snake}.db"
    return ""


def _ensure_settings_fields(
    project_root: Path,
    architecture: Architecture,
    fields: list[tuple[str, str]],
) -> bool:
    """Ensure Settings fields exist in config.py when adding integrations post-create."""
    if architecture == Architecture.MINIMAL:
        config_path = project_root / "app/config.py"
    elif architecture == Architecture.MODULAR:
        config_path = project_root / "core/config.py"
    else:
        config_path = project_root / "config.py"

    if not config_path.exists():
        return False

    content = config_path.read_text(encoding="utf-8")
    missing = [(name, decl) for name, decl in fields if f"{name}:" not in content]
    if not missing:
        return False

    marker = "    model_config = SettingsConfigDict("
    if marker in content:
        insertion = "".join(f"    {decl}\n" for _, decl in missing)
        content = content.replace(marker, f"{insertion}\n{marker}", 1)
        config_path.write_text(content, encoding="utf-8")
        return True
    return False


def apply_database(
    project_root: Path,
    config: FastoryConfig,
    renderer: TemplateRenderer,
    database: DatabaseType,
    orm: ORMType,
    *,
    overwrite: bool = False,
) -> list[Path]:
    """Generate database configuration files and update dependencies/env."""
    created: list[Path] = []
    if database == DatabaseType.NONE:
        return created

    project_snake = to_snake_case(config.project_name)
    context = {
        "project_name": config.project_name,
        "project_snake": project_snake,
        "architecture": config.architecture.value,
        "database": database.value,
        "orm": orm.value,
    }

    if orm in (ORMType.SQLALCHEMY, ORMType.SQLMODEL):
        template_name = f"integrations/database/{orm.value}.py.j2"
        if config.architecture == Architecture.MINIMAL:
            dest = project_root / "app/database.py"
        else:
            dest = project_root / "core/database.py"
            init_file = dest.parent / "__init__.py"
            if not init_file.exists():
                renderer.render_to_file("base/init.py.j2", init_file, {"package_doc": "Core utilities."})
        if renderer.render_to_file(template_name, dest, context, overwrite=overwrite):
            created.append(dest)

    # Update requirements.txt
    reqs: list[str] = []
    if orm == ORMType.SQLALCHEMY:
        reqs.append("sqlalchemy>=2.0.30")
    elif orm == ORMType.SQLMODEL:
        reqs.append("sqlmodel>=0.0.22")
    if database == DatabaseType.POSTGRESQL:
        reqs.append("psycopg[binary]>=3.2.0")
    elif database == DatabaseType.MYSQL:
        reqs.append("pymysql>=1.1.0")
    if reqs:
        append_unique_lines(project_root / "requirements.txt", reqs)

    # Update .env.example & config.py
    db_url = _database_url_placeholder(database, project_snake)
    if db_url:
        append_unique_lines(project_root / ".env.example", [f"DATABASE_URL={db_url}"])
    _ensure_settings_fields(project_root, config.architecture, [("DATABASE_URL", 'DATABASE_URL: str = ""')])

    if orm in (ORMType.SQLALCHEMY, ORMType.SQLMODEL) and config.architecture == Architecture.CUSTOM:
        if "core" not in config.custom_dirs:
            config.custom_dirs.append("core")

    config.database = database
    config.orm = orm
    config.save(project_root)
    return created


def apply_auth(
    project_root: Path,
    config: FastoryConfig,
    renderer: TemplateRenderer,
    auth: AuthType,
    *,
    overwrite: bool = False,
) -> list[Path]:
    """Generate JWT authentication utilities, schemas, and routes."""
    created: list[Path] = []
    if auth == AuthType.NONE:
        return created

    context = {
        "project_name": config.project_name,
        "project_snake": to_snake_case(config.project_name),
        "architecture": config.architecture.value,
    }

    if config.architecture == Architecture.MINIMAL:
        sec_dest = project_root / "app/security.py"
        schema_dest = project_root / "app/auth_schemas.py"
        route_dest = project_root / "app/auth_routes.py"
        import_stmt = "from app.auth_routes import router as auth_router"
    elif config.architecture == Architecture.MODULAR:
        sec_dest = project_root / "core/security.py"
        schema_dest = project_root / "modules/auth/schemas.py"
        route_dest = project_root / "modules/auth/router.py"
        init_dest = project_root / "modules/auth/__init__.py"
        if not init_dest.exists():
            renderer.render_to_file("base/init.py.j2", init_dest, {"package_doc": "Auth module."})
        import_stmt = "from modules.auth.router import router as auth_router"
    else:
        sec_dest = project_root / "core/security.py"
        schema_dest = project_root / "schemas/auth.py"
        route_dest = project_root / "routes/auth.py"
        import_stmt = "from routes.auth import router as auth_router"

    for tmpl, dest in [
        ("integrations/auth/security.py.j2", sec_dest),
        ("integrations/auth/auth_schemas.py.j2", schema_dest),
        ("integrations/auth/auth_routes.py.j2", route_dest),
    ]:
        if renderer.render_to_file(tmpl, dest, context, overwrite=overwrite):
            created.append(dest)

    register_router(project_root, config.architecture, import_stmt, "auth_router")

    append_unique_lines(
        project_root / "requirements.txt",
        ["pyjwt>=2.9.0", "passlib[bcrypt]>=1.7.4", "python-multipart>=0.0.12"],
    )
    append_unique_lines(
        project_root / ".env.example",
        [
            "SECRET_KEY=change-this-secret-key-in-production",
            "ALGORITHM=HS256",
            "ACCESS_TOKEN_EXPIRE_MINUTES=30",
        ],
    )
    _ensure_settings_fields(
        project_root,
        config.architecture,
        [
            ("SECRET_KEY", 'SECRET_KEY: str = "change-this-secret-key-in-production"'),
            ("ALGORITHM", 'ALGORITHM: str = "HS256"'),
            ("ACCESS_TOKEN_EXPIRE_MINUTES", "ACCESS_TOKEN_EXPIRE_MINUTES: int = 30"),
        ],
    )

    if config.architecture == Architecture.CUSTOM:
        for auth_dir in ("core", "schemas", "routes"):
            if auth_dir not in config.custom_dirs:
                config.custom_dirs.append(auth_dir)

    config.auth = auth
    config.save(project_root)
    return created


def apply_docker(
    project_root: Path,
    config: FastoryConfig,
    renderer: TemplateRenderer,
    *,
    overwrite: bool = False,
) -> list[Path]:
    """Generate Dockerfile, docker-compose.yml, and .dockerignore."""
    created: list[Path] = []
    context = {
        "project_name": config.project_name,
        "project_snake": to_snake_case(config.project_name),
        "architecture": config.architecture.value,
        "database": config.database.value,
    }

    for tmpl, dest in [
        ("integrations/docker/Dockerfile.j2", project_root / "Dockerfile"),
        ("integrations/docker/docker-compose.yml.j2", project_root / "docker-compose.yml"),
        ("integrations/docker/dockerignore.j2", project_root / ".dockerignore"),
    ]:
        if renderer.render_to_file(tmpl, dest, context, overwrite=overwrite):
            created.append(dest)

    config.docker = True
    config.save(project_root)
    return created
