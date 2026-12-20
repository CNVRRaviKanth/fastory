"""Tests for `fastory check` (Project Validator)."""

from __future__ import annotations

from pathlib import Path

import pytest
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


def _create(tmp_path: Path, name: str, arch: str) -> Path:
    res = runner.invoke(app, ["create", name, "--arch", arch, "--no-input", "--dir", str(tmp_path)])
    assert res.exit_code == 0, res.output
    return tmp_path / name


def test_check_fresh_custom_project_passes(tmp_path: Path) -> None:
    project = _create(tmp_path, "custom_app", "custom")

    report = validate_project(project)
    assert report.error_count == 0, [r.message for r in report.results]
    assert report.warning_count == 0, [r.message for r in report.results]


def test_check_from_subdirectory_uses_project_root(tmp_path: Path, monkeypatch) -> None:
    project = _create(tmp_path, "sub_app", "layered")
    monkeypatch.chdir(project / "routes")

    res = runner.invoke(app, ["check"])
    assert res.exit_code == 0, res.output


def test_check_rejects_nonexistent_path(tmp_path: Path) -> None:
    res = runner.invoke(app, ["check", "--path", str(tmp_path / "nope")])
    assert res.exit_code == 2, res.output


@pytest.mark.parametrize("content", ["{bad", "{}", "[]", '{"project_name": "x", "architecture": "zzz"}'])
def test_check_reports_invalid_config(tmp_path: Path, content: str) -> None:
    (tmp_path / ".fastory.json").write_text(content, encoding="utf-8")

    report = validate_project(tmp_path)
    assert any(r.status == "ERROR" and ".fastory.json" in r.message for r in report.results)
