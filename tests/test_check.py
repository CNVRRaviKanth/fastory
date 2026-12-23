"""Tests for `fastory check` (Project Validator)."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from fastory.cli import app
from fastory.core.config import Architecture
from fastory.features.project_validator import validate_project

runner = CliRunner()


def test_check_valid_fastory_project(tmp_path: Path) -> None:
    res = runner.invoke(
        app,
        ["create", "healthy_app", "--arch", "layered", "--no-input", "--dir", str(tmp_path)],
    )
    assert res.exit_code == 0, res.output

    check_res = runner.invoke(app, ["check", "--path", str(tmp_path / "healthy_app")])
    assert check_res.exit_code == 0, check_res.output


def test_check_manual_project_detects_missing_layers(tmp_path: Path) -> None:
    manual = tmp_path / "manual_api"
    (manual / "models").mkdir(parents=True)
    (manual / "routes").mkdir(parents=True)
    (manual / "schemas").mkdir(parents=True)
    (manual / "models/__init__.py").write_text("", encoding="utf-8")
    (manual / "routes/__init__.py").write_text("", encoding="utf-8")
    (manual / "schemas/__init__.py").write_text("", encoding="utf-8")
    (manual / "main.py").write_text(
        "from fastapi import FastAPI\nfrom routes.missing import router\napp = FastAPI()\n",
        encoding="utf-8",
    )
    (manual / "requirements.txt").write_text("fastapi\nuvicorn\n", encoding="utf-8")

    report = validate_project(manual, architecture=Architecture.LAYERED)
    messages = [r.message for r in report.results]
    assert any("services/" in m for m in messages)
    assert any("routes.missing" in m for m in messages)
    assert report.error_count >= 1


def test_check_minimal_checks_schemas_file(tmp_path: Path) -> None:
    res = runner.invoke(
        app,
        ["create", "mini_chk", "--arch", "minimal", "--no-input", "--dir", str(tmp_path)],
    )
    assert res.exit_code == 0, res.output
    project = tmp_path / "mini_chk"
    (project / "app/schemas.py").unlink()

    report = validate_project(project)
    messages = [r.message for r in report.results]
    assert any("app/schemas.py" in m for m in messages)


def test_check_validates_configured_integrations(tmp_path: Path) -> None:
    res = runner.invoke(
        app,
        [
            "create",
            "full_chk",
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
    assert res.exit_code == 0, res.output
    project = tmp_path / "full_chk"

    # Healthy project passes with 0 errors
    ok_report = validate_project(project)
    assert ok_report.error_count == 0
    categories = {r.category for r in ok_report.results}
    assert {"Database", "Auth", "Docker"}.issubset(categories)

    # Deleting core/database.py and Dockerfile should be detected
    (project / "core/database.py").unlink()
    (project / "Dockerfile").unlink()

    bad_report = validate_project(project)
    messages = [r.message for r in bad_report.results]
    assert any("core/database.py" in m for m in messages)
    assert any("Dockerfile" in m for m in messages)
    assert bad_report.error_count >= 1


def test_check_custom_empty_dirs_does_not_fallback_to_layered(tmp_path: Path) -> None:
    from fastory.core.config import AuthType, DatabaseType, ORMType
    from fastory.features.project_generator import create_project

    custom_root, _ = create_project(
        "empty_custom",
        tmp_path,
        architecture=Architecture.CUSTOM,
        database=DatabaseType.NONE,
        orm=ORMType.NONE,
        auth=AuthType.NONE,
        docker=False,
        custom_dirs=[],
    )
    report = validate_project(custom_root)
    assert report.error_count == 0
    assert not any("models/" in r.message for r in report.results)
