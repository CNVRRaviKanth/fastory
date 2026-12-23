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

    gen = runner.invoke(app, ["generate", "model", "Product", "--standard-only"])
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


def test_generate_all_dirs_layered_and_custom(tmp_path: Path, monkeypatch) -> None:
    # 1. Layered project with --all-dirs creates files in middleware/ and utils/ too
    res = runner.invoke(
        app,
        ["create", "full_dirs_app", "--arch", "layered", "--no-input", "--dir", str(tmp_path)],
    )
    assert res.exit_code == 0, res.output
    project = tmp_path / "full_dirs_app"
    monkeypatch.chdir(project)

    gen = runner.invoke(app, ["generate", "model", "Product", "--all-dirs"])
    assert gen.exit_code == 0, gen.output
    for rel in (
        "models/product.py",
        "schemas/product.py",
        "repositories/product.py",
        "services/product.py",
        "routes/product.py",
        "middleware/product.py",
        "utils/product.py",
    ):
        file_path = project / rel
        assert file_path.is_file(), f"Missing {rel}"
        ast.parse(file_path.read_text(encoding="utf-8"))

    # 2. Custom project with interactive scope selection creates files in selected + custom dirs only
    from fastory import cli as cli_module
    from fastory.core.config import Architecture, DatabaseType, ORMType, AuthType
    from fastory.features.project_generator import create_project

    custom_root, _ = create_project(
        "custom_gen",
        tmp_path,
        architecture=Architecture.CUSTOM,
        database=DatabaseType.NONE,
        orm=ORMType.NONE,
        auth=AuthType.NONE,
        docker=False,
        custom_dirs=["models", "routes", "events", "workers"],
    )
    monkeypatch.chdir(custom_root)
    monkeypatch.setattr(cli_module, "prompt_generate_scope", lambda: True)

    gen_custom = runner.invoke(app, ["generate", "resource", "Invoice"])
    assert gen_custom.exit_code == 0, gen_custom.output
    assert (custom_root / "models/invoice.py").is_file()
    assert (custom_root / "routes/invoice.py").is_file()
    assert (custom_root / "events/invoice.py").is_file()
    assert (custom_root / "workers/invoice.py").is_file()
    assert not (custom_root / "services").exists()
