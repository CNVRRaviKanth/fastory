"""Project Validator: inspects existing FastAPI projects for structure and config issues."""

from __future__ import annotations

import ast
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Optional

from fastory.core.config import (
    CONFIG_FILENAME,
    Architecture,
    AuthType,
    DatabaseType,
    FastoryConfig,
    ORMType,
)

StatusType = Literal["PASS", "WARN", "ERROR"]

IGNORED_DIRS = {".venv", "venv", "__pycache__", ".git", ".pytest_cache", "node_modules", "build", "dist"}


@dataclass
class CheckResult:
    """Single validation check outcome."""

    status: StatusType
    category: str
    message: str
    suggestion: Optional[str] = None


@dataclass
class ValidationReport:
    """Aggregated validation results for a project."""

    project_root: Path
    architecture: Architecture
    managed_by_fastory: bool
    results: list[CheckResult] = field(default_factory=list)

    @property
    def error_count(self) -> int:
        return sum(1 for r in self.results if r.status == "ERROR")

    @property
    def warning_count(self) -> int:
        return sum(1 for r in self.results if r.status == "WARN")

    @property
    def passed_count(self) -> int:
        return sum(1 for r in self.results if r.status == "PASS")


def _detect_architecture(project_root: Path) -> Architecture:
    if (project_root / "modules").is_dir():
        return Architecture.MODULAR
    if (project_root / "app" / "main.py").is_file() and not (project_root / "main.py").is_file():
        return Architecture.MINIMAL
    return Architecture.LAYERED


def _expected_dirs(architecture: Architecture) -> tuple[list[str], list[str]]:
    """Return `(required_dirs, recommended_dirs)` for the given architecture."""
    if architecture == Architecture.MINIMAL:
        return ["app"], ["tests"]
    if architecture == Architecture.MODULAR:
        return ["core", "modules"], ["tests"]
    return ["models", "schemas", "routes"], ["services", "repositories", "core", "middleware", "utils", "tests"]


def _parse_env_keys(env_path: Path) -> set[str]:
    keys: set[str] = set()
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key = line.split("=", 1)[0].strip()
        if key:
            keys.add(key)
    return keys


def _read_dependencies(project_root: Path) -> tuple[Optional[str], str]:
    req_file = project_root / "requirements.txt"
    if req_file.is_file():
        return "requirements.txt", req_file.read_text(encoding="utf-8").lower()
    pyproject = project_root / "pyproject.toml"
    if pyproject.is_file():
        return "pyproject.toml", pyproject.read_text(encoding="utf-8").lower()
    return None, ""


def _local_module_exists(project_root: Path, module_parts: list[str]) -> bool:
    """Check whether a dotted local module path exists in `project_root`."""
    target_dir = project_root.joinpath(*module_parts)
    target_file = project_root.joinpath(*module_parts[:-1], f"{module_parts[-1]}.py")
    return target_file.is_file() or (target_dir.is_dir() and (target_dir / "__init__.py").is_file())


def validate_project(
    project_root: Path,
    *,
    architecture: Optional[Architecture] = None,
) -> ValidationReport:
    """Inspect a FastAPI project and return a `ValidationReport` without modifying files."""
    project_root = project_root.resolve()
    config: Optional[FastoryConfig] = None
    managed = (project_root / CONFIG_FILENAME).is_file()

    if managed:
        config = FastoryConfig.load(project_root)
        arch = architecture or config.architecture
    else:
        arch = architecture or _detect_architecture(project_root)

    report = ValidationReport(
        project_root=project_root,
        architecture=arch,
        managed_by_fastory=managed,
    )

    # 1. Essential entrypoint & config files
    entrypoint = project_root / ("app/main.py" if arch == Architecture.MINIMAL else "main.py")
    if entrypoint.is_file():
        report.results.append(CheckResult("PASS", "Entrypoint", f"Found {entrypoint.relative_to(project_root)}"))
    else:
        report.results.append(
            CheckResult(
                "ERROR",
                "Entrypoint",
                f"Missing entrypoint {entrypoint.relative_to(project_root)}",
                suggestion="Create main.py with a FastAPI `app` instance or initialize with `fastory create`.",
            )
        )

    if arch == Architecture.MINIMAL:
        config_candidates = [project_root / "app/config.py"]
    elif arch == Architecture.MODULAR:
        config_candidates = [project_root / "core/config.py", project_root / "config.py"]
    else:
        config_candidates = [project_root / "config.py", project_root / "core/config.py"]

    if any(p.is_file() for p in config_candidates):
        found = next(p for p in config_candidates if p.is_file())
        report.results.append(CheckResult("PASS", "Config", f"Found {found.relative_to(project_root)}"))
    else:
        report.results.append(
            CheckResult(
                "WARN",
                "Config",
                "No configuration module found (expected config.py or core/config.py)",
                suggestion="Add a Pydantic BaseSettings config module.",
            )
        )

    # 2. Architecture directories & __init__.py
    if arch == Architecture.CUSTOM and config and config.custom_dirs:
        required_dirs, recommended_dirs = config.custom_dirs, []
    else:
        required_dirs, recommended_dirs = _expected_dirs(arch)
    for d in required_dirs:
        dir_path = project_root / d
        if dir_path.is_dir():
            report.results.append(CheckResult("PASS", "Structure", f"Directory '{d}/' present"))
            if not (dir_path / "__init__.py").is_file():
                report.results.append(
                    CheckResult(
                        "WARN",
                        "Packages",
                        f"Missing '{d}/__init__.py'",
                        suggestion=f"Create an empty '{d}/__init__.py' so Python treats '{d}' as a package.",
                    )
                )
        else:
            report.results.append(
                CheckResult(
                    "ERROR",
                    "Structure",
                    f"Missing required '{d}/' directory for {arch.value} architecture",
                    suggestion=f"Run `fastory add dir {d}` to create '{d}/'.",
                )
            )

    for d in recommended_dirs:
        dir_path = project_root / d
        if dir_path.is_dir():
            report.results.append(CheckResult("PASS", "Structure", f"Directory '{d}/' present"))
            if not (dir_path / "__init__.py").is_file():
                report.results.append(
                    CheckResult(
                        "WARN",
                        "Packages",
                        f"Missing '{d}/__init__.py'",
                        suggestion=f"Create '{d}/__init__.py'.",
                    )
                )
        else:
            report.results.append(
                CheckResult(
                    "WARN",
                    "Structure",
                    f"Missing '{d}/' directory for {arch.value} architecture",
                    suggestion=f"Run `fastory add dir {d}` or generate components with `fastory generate`.",
                )
            )

    if arch == Architecture.MINIMAL:
        for rel_file in ("app/models.py", "app/schemas.py", "app/routes.py"):
            if (project_root / rel_file).is_file():
                report.results.append(CheckResult("PASS", "Structure", f"Found {rel_file}"))
            else:
                report.results.append(
                    CheckResult(
                        "WARN",
                        "Structure",
                        f"Missing {rel_file}",
                        suggestion=f"Create {rel_file} or generate components with `fastory generate`.",
                    )
                )

    if arch == Architecture.MODULAR and (project_root / "modules").is_dir():
        for subdir in sorted((project_root / "modules").iterdir()):
            if subdir.is_dir() and subdir.name not in IGNORED_DIRS:
                if not (subdir / "__init__.py").is_file():
                    report.results.append(
                        CheckResult(
                            "WARN",
                            "Packages",
                            f"Missing 'modules/{subdir.name}/__init__.py'",
                            suggestion=f"Create 'modules/{subdir.name}/__init__.py'.",
                        )
                    )

    # 3. Dependencies check
    dep_file, dep_text = _read_dependencies(project_root)
    if dep_file is None:
        report.results.append(
            CheckResult(
                "WARN",
                "Dependencies",
                "No requirements.txt or pyproject.toml found",
                suggestion="Create requirements.txt with fastapi and uvicorn.",
            )
        )
    else:
        for pkg in ("fastapi", "uvicorn"):
            if pkg in dep_text:
                report.results.append(CheckResult("PASS", "Dependencies", f"'{pkg}' declared in {dep_file}"))
            else:
                report.results.append(
                    CheckResult(
                        "ERROR",
                        "Dependencies",
                        f"'{pkg}' is missing from {dep_file}",
                        suggestion=f"Add '{pkg}' to {dep_file}.",
                    )
                )
        if config:
            if config.orm in (ORMType.SQLALCHEMY, ORMType.SQLMODEL) and config.orm.value not in dep_text:
                report.results.append(
                    CheckResult(
                        "WARN",
                        "Dependencies",
                        f"Configured ORM '{config.orm.value}' not found in {dep_file}",
                        suggestion="Run `fastory add database` or add the ORM package manually.",
                    )
                )
            if config.database == DatabaseType.POSTGRESQL and "psycopg" not in dep_text:
                report.results.append(
                    CheckResult(
                        "WARN",
                        "Dependencies",
                        f"PostgreSQL driver ('psycopg') not found in {dep_file}",
                        suggestion="Run `fastory add database` or add 'psycopg[binary]' to dependencies.",
                    )
                )
            if config.database == DatabaseType.MYSQL and "pymysql" not in dep_text:
                report.results.append(
                    CheckResult(
                        "WARN",
                        "Dependencies",
                        f"MySQL driver ('pymysql') not found in {dep_file}",
                        suggestion="Run `fastory add database` or add 'pymysql' to dependencies.",
                    )
                )
            if config.auth == AuthType.JWT:
                if "jwt" not in dep_text:
                    report.results.append(
                        CheckResult(
                            "WARN",
                            "Dependencies",
                            f"Configured JWT auth dependency ('pyjwt') not found in {dep_file}",
                            suggestion="Run `fastory add auth` or add pyjwt to dependencies.",
                        )
                    )
                if "passlib" not in dep_text:
                    report.results.append(
                        CheckResult(
                            "WARN",
                            "Dependencies",
                            f"Configured auth password hashing dependency ('passlib') not found in {dep_file}",
                            suggestion="Run `fastory add auth` or add passlib[bcrypt] to dependencies.",
                        )
                    )

    # 3b. Configured integrations files (Database/ORM, Auth, Docker)
    if config:
        if config.orm in (ORMType.SQLALCHEMY, ORMType.SQLMODEL):
            db_file = "app/database.py" if arch == Architecture.MINIMAL else "core/database.py"
            if (project_root / db_file).is_file():
                report.results.append(CheckResult("PASS", "Database", f"Found {db_file} ({config.database.value}/{config.orm.value})"))
            else:
                report.results.append(
                    CheckResult(
                        "ERROR",
                        "Database",
                        f"Missing {db_file} for configured {config.orm.value} ORM",
                        suggestion="Run `fastory add database --force` to regenerate database setup.",
                    )
                )

        if config.auth == AuthType.JWT:
            if arch == Architecture.MINIMAL:
                auth_files = ["app/security.py", "app/auth_schemas.py", "app/auth_routes.py"]
            elif arch == Architecture.MODULAR:
                auth_files = ["core/security.py", "modules/auth/schemas.py", "modules/auth/router.py"]
            else:
                auth_files = ["core/security.py", "schemas/auth.py", "routes/auth.py"]

            for rel_file in auth_files:
                if (project_root / rel_file).is_file():
                    report.results.append(CheckResult("PASS", "Auth", f"Found {rel_file}"))
                else:
                    report.results.append(
                        CheckResult(
                            "ERROR",
                            "Auth",
                            f"Missing {rel_file} for configured JWT authentication",
                            suggestion="Run `fastory add auth --force` to regenerate auth files.",
                        )
                    )

        if config.docker:
            for rel_file in ("Dockerfile", "docker-compose.yml", ".dockerignore"):
                if (project_root / rel_file).is_file():
                    report.results.append(CheckResult("PASS", "Docker", f"Found {rel_file}"))
                else:
                    report.results.append(
                        CheckResult(
                            "WARN",
                            "Docker",
                            f"Missing {rel_file} for configured Docker setup",
                            suggestion="Run `fastory add docker --force` to regenerate Docker files.",
                        )
                    )

    # 4. Environment configuration check
    env_example = project_root / ".env.example"
    env_file = project_root / ".env"
    if env_example.is_file():
        report.results.append(CheckResult("PASS", "Environment", "Found .env.example"))
        expected_keys = _parse_env_keys(env_example)
        if config:
            if config.database != DatabaseType.NONE and "DATABASE_URL" not in expected_keys:
                report.results.append(
                    CheckResult(
                        "WARN",
                        "Environment",
                        "Missing 'DATABASE_URL' in .env.example for configured database",
                        suggestion="Add DATABASE_URL to .env.example or run `fastory add database --force`.",
                    )
                )
            if config.auth == AuthType.JWT and "SECRET_KEY" not in expected_keys:
                report.results.append(
                    CheckResult(
                        "WARN",
                        "Environment",
                        "Missing 'SECRET_KEY' in .env.example for configured JWT auth",
                        suggestion="Add SECRET_KEY to .env.example or run `fastory add auth --force`.",
                    )
                )
        if env_file.is_file():
            actual_keys = _parse_env_keys(env_file)
            missing_keys = sorted(expected_keys - actual_keys)
            if missing_keys:
                report.results.append(
                    CheckResult(
                        "WARN",
                        "Environment",
                        f"Missing keys in .env compared to .env.example: {', '.join(missing_keys)}",
                        suggestion="Add the missing environment variables to .env.",
                    )
                )
            else:
                report.results.append(CheckResult("PASS", "Environment", ".env contains all .env.example keys"))
    else:
        report.results.append(
            CheckResult(
                "WARN",
                "Environment",
                "Missing .env.example",
                suggestion="Add .env.example to document required environment variables.",
            )
        )

    # 5. Syntax & local import inspection
    local_roots = {"app", "core", "models", "schemas", "routes", "services", "repositories", "modules", "config", "middleware", "utils"}
    py_files: list[Path] = []
    for root, dirnames, filenames in os.walk(project_root):
        dirnames[:] = [d for d in dirnames if d not in IGNORED_DIRS]
        for fname in filenames:
            if fname.endswith(".py"):
                py_files.append(Path(root) / fname)

    syntax_errors = 0
    broken_imports: list[str] = []
    for py_file in py_files:
        rel = py_file.relative_to(project_root)
        try:
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(rel))
        except SyntaxError as exc:
            syntax_errors += 1
            report.results.append(
                CheckResult("ERROR", "Syntax", f"Syntax error in {rel}:{exc.lineno}: {exc.msg}")
            )
            continue

        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                parts = node.module.split(".")
                if parts[0] in local_roots and not _local_module_exists(project_root, parts):
                    broken_imports.append(f"{rel}: from {node.module}")

    if syntax_errors == 0 and py_files:
        report.results.append(CheckResult("PASS", "Syntax", f"Parsed {len(py_files)} Python file(s) with no syntax errors"))

    if broken_imports:
        for item in broken_imports:
            report.results.append(
                CheckResult(
                    "ERROR",
                    "Imports",
                    f"Potentially broken local import in {item}",
                    suggestion="Verify the target module exists and has __init__.py if it is a package.",
                )
            )
    elif py_files:
        report.results.append(CheckResult("PASS", "Imports", "No broken local imports detected"))

    return report
