"""Tests for `fastory generate` (Component Generator)."""

from __future__ import annotations

import ast
from pathlib import Path

from typer.testing import CliRunner

from fastory.cli import app
from fastory.core.config import FastoryConfig

runner = CliRunner()


def test_generate_full_crud_layered(tmp_path: Path, monkeypatch) -> None:
    res = runner.invoke(
        app,
        [
            "create",
            "store",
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
    project = tmp_path / "store"
    monkeypatch.chdir(project)

    gen = runner.invoke(app, ["generate", "model", "Product"])
    assert gen.exit_code == 0, gen.output

    for rel in (
        "models/product.py",
        "schemas/product.py",
        "repositories/product.py",
        "services/product.py",
        "routes/product.py",
    ):
        file_path = project / rel
        assert file_path.is_file(), f"Missing {rel}"
        ast.parse(file_path.read_text(encoding="utf-8"))

    main_text = (project / "main.py").read_text(encoding="utf-8")
    assert "from routes.product import router as product_router" in main_text
    assert "app.include_router(product_router)" in main_text

    cfg = FastoryConfig.load(project)
    assert "Product" in cfg.components


def test_generate_selective_modular(tmp_path: Path, monkeypatch) -> None:
    res = runner.invoke(
        app,
        ["create", "mod_store", "--arch", "modular", "--no-input", "--dir", str(tmp_path)],
    )
    assert res.exit_code == 0, res.output
    project = tmp_path / "mod_store"
    monkeypatch.chdir(project)

    gen = runner.invoke(app, ["generate", "resource", "Order", "--only", "model,schema", "--no-crud"])
    assert gen.exit_code == 0, gen.output
    assert (project / "modules/order/models.py").is_file()
    assert (project / "modules/order/schemas.py").is_file()
    assert not (project / "modules/order/router.py").exists()
