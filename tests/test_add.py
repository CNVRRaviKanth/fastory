"""Tests for `fastory add` (Configuration Manager)."""

from __future__ import annotations

import ast
from pathlib import Path

from typer.testing import CliRunner

from fastory.cli import app
from fastory.core.config import AuthType, DatabaseType, FastoryConfig, ORMType

runner = CliRunner()


def test_add_integrations_post_create(tmp_path: Path, monkeypatch) -> None:
    res = runner.invoke(
        app,
        ["create", "base_app", "--arch", "layered", "--no-input", "--dir", str(tmp_path)],
    )
    assert res.exit_code == 0, res.output
    project = tmp_path / "base_app"
    monkeypatch.chdir(project)

    res_db = runner.invoke(app, ["add", "database", "--db", "postgresql", "--orm", "sqlalchemy"])
    assert res_db.exit_code == 0, res_db.output
    assert (project / "core/database.py").is_file()
    ast.parse((project / "core/database.py").read_text(encoding="utf-8"))

    res_auth = runner.invoke(app, ["add", "auth"])
    assert res_auth.exit_code == 0, res_auth.output
    assert (project / "core/security.py").is_file()
    assert (project / "routes/auth.py").is_file()
    assert (project / "schemas/auth.py").is_file()

    res_docker = runner.invoke(app, ["add", "docker"])
    assert res_docker.exit_code == 0, res_docker.output
    assert (project / "Dockerfile").is_file()
    assert (project / "docker-compose.yml").is_file()
    assert "postgres:16-alpine" in (project / "docker-compose.yml").read_text(encoding="utf-8")

    cfg = FastoryConfig.load(project)
    assert cfg.database == DatabaseType.POSTGRESQL
    assert cfg.orm == ORMType.SQLALCHEMY
    assert cfg.auth == AuthType.JWT
    assert cfg.docker is True

    # Running `fastory add` when db/auth/docker are already included only offers `dir`
    from fastory import cli as cli_module
    from fastory.features import config_manager

    offered: list[str] = []

    def fake_select(message, choices, default=None):
        offered.extend(c.value for c in choices)
        return "dir"

    monkeypatch.setattr(config_manager, "_ask_select", fake_select)
    monkeypatch.setattr(cli_module, "prompt_missing_directories", lambda *args, **kwargs: [])
    res_all = runner.invoke(app, ["add"])
    assert res_all.exit_code == 0, res_all.output
    assert offered == ["dir"]


def test_add_dir_creates_and_restores_directories(tmp_path: Path, monkeypatch) -> None:
    import shutil
    from fastory.features import config_manager

    res = runner.invoke(
        app,
        ["create", "dir_app", "--arch", "layered", "--no-input", "--dir", str(tmp_path)],
    )
    assert res.exit_code == 0, res.output
    project = tmp_path / "dir_app"
    monkeypatch.chdir(project)

    # Simulate deleting services/
    shutil.rmtree(project / "services")
    assert not (project / "services").exists()

    # Restore via `fastory add dir services` and also add custom folder `events`
    res_dir = runner.invoke(app, ["add", "dir", "services", "events"])
    assert res_dir.exit_code == 0, res_dir.output
    assert (project / "services/__init__.py").is_file()
    assert (project / "events/__init__.py").is_file()

    # Interactive `fastory add dir` only asks about missing standard dirs
    shutil.rmtree(project / "utils")
    asked_messages: list[str] = []

    def fake_confirm(msg, default=False):
        asked_messages.append(msg)
        return "utils/" in msg

    monkeypatch.setattr(config_manager, "_ask_confirm", fake_confirm)
    res_interactive = runner.invoke(app, ["add", "dir"])
    assert res_interactive.exit_code == 0, res_interactive.output
    assert (project / "utils/__init__.py").is_file()
    assert any("utils/" in m for m in asked_messages)
    assert not any("models/" in m for m in asked_messages)


def test_add_shows_database_when_orm_none_and_updates_custom_dirs_on_auth(tmp_path: Path, monkeypatch) -> None:
    from fastory.core.config import Architecture, AuthType, DatabaseType, FastoryConfig, ORMType
    from fastory.features import config_manager
    from fastory.features.project_generator import create_project

    project, _ = create_project(
        "custom_orm_none",
        tmp_path,
        architecture=Architecture.CUSTOM,
        database=DatabaseType.SQLITE,
        orm=ORMType.NONE,
        auth=AuthType.NONE,
        docker=False,
        custom_dirs=["routes"],
    )
    monkeypatch.chdir(project)

    offered: list[str] = []

    def fake_select(message, choices, default=None):
        offered.extend(c.value for c in choices)
        return "auth"

    monkeypatch.setattr(config_manager, "_ask_select", fake_select)
    res = runner.invoke(app, ["add"])
    assert res.exit_code == 0, res.output
    assert "database" in offered

    cfg = FastoryConfig.load(project)
    assert {"routes", "core", "schemas"}.issubset(set(cfg.custom_dirs))

    # Adding database+ORM on custom project also records "core" in custom_dirs
    custom_db, _ = create_project(
        "custom_db_app",
        tmp_path,
        architecture=Architecture.CUSTOM,
        database=DatabaseType.NONE,
        orm=ORMType.NONE,
        auth=AuthType.NONE,
        docker=False,
        custom_dirs=["routes"],
    )
    monkeypatch.chdir(custom_db)
    res_db = runner.invoke(app, ["add", "database", "--db", "sqlite", "--orm", "sqlalchemy"])
    assert res_db.exit_code == 0, res_db.output
    cfg_db = FastoryConfig.load(custom_db)
    assert "core" in cfg_db.custom_dirs


def test_add_only_shows_missing_integrations(tmp_path: Path, monkeypatch) -> None:
    from fastory.features import config_manager

    res = runner.invoke(
        app,
        [
            "create",
            "partial_app",
            "--arch",
            "layered",
            "--db",
            "sqlite",
            "--orm",
            "sqlalchemy",
            "--no-auth",
            "--no-docker",
            "--dir",
            str(tmp_path),
        ],
    )
    assert res.exit_code == 0, res.output
    project = tmp_path / "partial_app"
    monkeypatch.chdir(project)

    offered_choices: list[str] = []

    def fake_select(message, choices, default=None):
        offered_choices.extend(c.value for c in choices)
        return "auth"

    monkeypatch.setattr(config_manager, "_ask_select", fake_select)
    res_add = runner.invoke(app, ["add"])
    assert res_add.exit_code == 0, res_add.output
    assert "database" not in offered_choices
    assert offered_choices == ["auth", "docker", "dir"]
    assert (project / "routes/auth.py").is_file()
