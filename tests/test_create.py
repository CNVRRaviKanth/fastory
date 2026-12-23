"""Tests for `fastory create` (Project Generator)."""

from __future__ import annotations

import ast
from pathlib import Path

from typer.testing import CliRunner

from fastory.cli import app
from fastory.core.config import Architecture, AuthType, DatabaseType, FastoryConfig, ORMType

runner = CliRunner()


def _assert_all_python_valid(project_root: Path) -> None:
    py_files = list(project_root.rglob("*.py"))
    assert py_files, "Expected generated Python files"
    for py_file in py_files:
        ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))


def test_create_layered_with_integrations(tmp_path: Path) -> None:
    result = runner.invoke(
        app,
        [
            "create",
            "shop_api",
            "--arch",
            "layered",
            "--db",
            "postgresql",
            "--orm",
            "sqlalchemy",
            "--auth",
            "--docker",
            "--dir",
            str(tmp_path),
        ],
    )
    assert result.exit_code == 0, result.output
    project = tmp_path / "shop_api"
    assert (project / "main.py").is_file()
    assert (project / "config.py").is_file()
    assert (project / "core/database.py").is_file()
    assert (project / "core/security.py").is_file()
    assert (project / "routes/auth.py").is_file()
    assert (project / "Dockerfile").is_file()
    assert (project / "docker-compose.yml").is_file()
    assert (project / ".env.example").is_file()

    cfg = FastoryConfig.load(project)
    assert cfg.architecture == Architecture.LAYERED
    assert cfg.database == DatabaseType.POSTGRESQL
    assert cfg.orm == ORMType.SQLALCHEMY
    assert cfg.auth == AuthType.JWT
    assert cfg.docker is True

    _assert_all_python_valid(project)


def test_create_minimal_no_input(tmp_path: Path) -> None:
    result = runner.invoke(
        app,
        ["create", "mini_app", "--arch", "minimal", "--no-input", "--dir", str(tmp_path)],
    )
    assert result.exit_code == 0, result.output
    project = tmp_path / "mini_app"
    assert (project / "app/main.py").is_file()
    assert (project / "app/routes.py").is_file()
    assert (project / "tests/test_health.py").is_file()
    _assert_all_python_valid(project)


def test_create_modular_sqlmodel(tmp_path: Path) -> None:
    result = runner.invoke(
        app,
        [
            "create",
            "mod_app",
            "--arch",
            "modular",
            "--db",
            "sqlite",
            "--orm",
            "sqlmodel",
            "--no-auth",
            "--no-docker",
            "--dir",
            str(tmp_path),
        ],
    )
    assert result.exit_code == 0, result.output
    project = tmp_path / "mod_app"
    assert (project / "main.py").is_file()
    assert (project / "core/config.py").is_file()
    assert (project / "core/database.py").is_file()
    assert (project / "modules/health/router.py").is_file()
    _assert_all_python_valid(project)


def test_interactive_prompts_include_architecture(tmp_path: Path, monkeypatch) -> None:
    from fastory.features import config_manager

    select_answers = iter(["modular", "postgresql", "sqlalchemy"])
    confirm_answers = iter([True, False])

    monkeypatch.setattr(config_manager, "_ask_select", lambda *args, **kwargs: next(select_answers))
    monkeypatch.setattr(config_manager, "_ask_confirm", lambda *args, **kwargs: next(confirm_answers))

    result = runner.invoke(app, ["create", "interactive_app", "--dir", str(tmp_path)])
    assert result.exit_code == 0, result.output

    cfg = FastoryConfig.load(tmp_path / "interactive_app")
    assert cfg.architecture == Architecture.MODULAR
    assert cfg.database == DatabaseType.POSTGRESQL
    assert cfg.orm == ORMType.SQLALCHEMY
    assert cfg.auth == AuthType.JWT
    assert cfg.docker is False


def test_custom_architecture_with_named_dirs(tmp_path: Path, monkeypatch) -> None:
    from fastory.features import config_manager

    # architecture="custom", db="none", auth=False, docker=False
    select_answers = iter(["custom", "none"])
    # 9 standard dirs (include routes, models, tests; skip others) + add_more=True + auth=False + docker=False
    confirm_answers = iter(
        [
            True,   # models
            False,  # schemas
            True,   # routes
            False,  # services
            False,  # repositories
            False,  # core
            False,  # middleware
            False,  # utils
            True,   # tests
            True,   # add custom directories? -> Yes
            False,  # JWT auth? -> No
            False,  # Docker? -> No
        ]
    )
    text_answers = iter(["2", "events", "workers"])

    monkeypatch.setattr(config_manager, "_ask_select", lambda *args, **kwargs: next(select_answers))
    monkeypatch.setattr(config_manager, "_ask_confirm", lambda *args, **kwargs: next(confirm_answers))
    monkeypatch.setattr(config_manager, "_ask_text", lambda *args, **kwargs: next(text_answers))

    result = runner.invoke(app, ["create", "custom_app", "--dir", str(tmp_path)])
    assert result.exit_code == 0, result.output

    project = tmp_path / "custom_app"
    assert (project / "models/__init__.py").is_file()
    assert (project / "routes/health.py").is_file()
    assert (project / "events/__init__.py").is_file()
    assert (project / "workers/__init__.py").is_file()
    assert not (project / "services").exists()

    cfg = FastoryConfig.load(project)
    assert cfg.architecture == Architecture.CUSTOM
    assert cfg.custom_dirs == ["models", "routes", "tests", "events", "workers"]
    _assert_all_python_valid(project)


def test_create_without_name_prompts_for_project_name(tmp_path: Path, monkeypatch) -> None:
    from fastory import cli as cli_module

    monkeypatch.setattr(cli_module, "ask_text", lambda *args, **kwargs: "prompted_app")
    monkeypatch.setattr(
        cli_module,
        "prompt_configuration",
        lambda **kwargs: (
            Architecture.MINIMAL,
            [],
            DatabaseType.NONE,
            ORMType.NONE,
            AuthType.NONE,
            False,
        ),
    )

    result = runner.invoke(app, ["create", "--dir", str(tmp_path)])
    assert result.exit_code == 0, result.output
    assert (tmp_path / "prompted_app/app/main.py").is_file()


def test_create_rejects_existing_directory(tmp_path: Path) -> None:
    # Empty existing directory should be rejected
    empty_dir = tmp_path / "existing_app"
    empty_dir.mkdir()
    res_empty = runner.invoke(app, ["create", "existing_app", "--no-input", "--dir", str(tmp_path)])
    assert res_empty.exit_code != 0
    assert "already exists" in res_empty.output

    # Non-empty existing project directory should also be rejected
    res_first = runner.invoke(app, ["create", "dup_app", "--no-input", "--dir", str(tmp_path)])
    assert res_first.exit_code == 0, res_first.output
    res_dup = runner.invoke(app, ["create", "dup_app", "--no-input", "--dir", str(tmp_path)])
    assert res_dup.exit_code != 0
    assert "already exists" in res_dup.output
