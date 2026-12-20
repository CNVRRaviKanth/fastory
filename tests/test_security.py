"""Security and input-validation tests for Fastory."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from fastory.cli import app

runner = CliRunner()


def test_create_rejects_path_traversal(tmp_path: Path) -> None:
    res = runner.invoke(app, ["create", "../../escaped_dir", "--no-input", "--dir", str(tmp_path)])
    assert res.exit_code != 0
    assert not (tmp_path.parent.parent / "escaped_dir").exists()


def test_add_dir_rejects_path_traversal(tmp_path: Path, monkeypatch) -> None:
    res = runner.invoke(app, ["create", "safe_app", "--no-input", "--dir", str(tmp_path)])
    assert res.exit_code == 0, res.output
    monkeypatch.chdir(tmp_path / "safe_app")

    bad = runner.invoke(app, ["add", "dir", "../../evil"])
    assert bad.exit_code != 0
    assert not (tmp_path / "evil").exists()


def test_generate_rejects_invalid_identifier_and_keyword(tmp_path: Path, monkeypatch) -> None:
    res = runner.invoke(app, ["create", "safe_gen", "--no-input", "--dir", str(tmp_path)])
    assert res.exit_code == 0, res.output
    monkeypatch.chdir(tmp_path / "safe_gen")

    for bad_name in ("123item", "class", "../secret"):
        bad = runner.invoke(app, ["generate", "model", bad_name])
        assert bad.exit_code != 0
