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


def test_generate_warns_on_missing_dirs_and_generates_remaining(tmp_path: Path, monkeypatch) -> None:
    import shutil

    res = runner.invoke(
        app,
        ["create", "partial_gen", "--arch", "layered", "--no-input", "--dir", str(tmp_path)],
    )
    assert res.exit_code == 0, res.output
    project = tmp_path / "partial_gen"
    monkeypatch.chdir(project)

    # Delete services/ and utils/
    shutil.rmtree(project / "services")
    shutil.rmtree(project / "utils")

    # 1. Standard-only warns about services/ and generates remaining standard layers
    gen_std = runner.invoke(app, ["generate", "model", "Item", "--standard-only"])
    assert gen_std.exit_code == 0, gen_std.output
    assert "Missing directory(s) skipped: services/" in gen_std.output
    assert "fastory add dir services" in gen_std.output
    assert not (project / "services").exists()
    assert (project / "models/item.py").is_file()
    assert (project / "routes/item.py").is_file()

    # 2. All-dirs warns about both services/ and utils/ and generates remaining dirs
    gen_all = runner.invoke(app, ["generate", "model", "Order", "--all-dirs"])
    assert gen_all.exit_code == 0, gen_all.output
    assert "services/" in gen_all.output
    assert "utils/" in gen_all.output
    assert not (project / "services").exists()
    assert not (project / "utils").exists()
    assert (project / "middleware/order.py").is_file()
    assert (project / "models/order.py").is_file()


def test_generate_rejects_duplicate_without_force(tmp_path: Path, monkeypatch) -> None:
    res = runner.invoke(
        app,
        ["create", "dup_gen", "--arch", "layered", "--no-input", "--dir", str(tmp_path)],
    )
    assert res.exit_code == 0, res.output
    project = tmp_path / "dup_gen"
    monkeypatch.chdir(project)

    first = runner.invoke(app, ["generate", "model", "Product", "--standard-only"])
    assert first.exit_code == 0, first.output

    dup = runner.invoke(app, ["generate", "model", "Product", "--standard-only"])
    assert dup.exit_code != 0
    assert "already exists" in dup.output
    assert "choose another name" in dup.output

    forced = runner.invoke(app, ["generate", "model", "Product", "--standard-only", "--force"])
    assert forced.exit_code == 0, forced.output


def test_generate_no_broken_imports_when_layers_omitted_and_no_input(tmp_path: Path, monkeypatch) -> None:
    import shutil
    from fastory.core.config import Architecture, AuthType, DatabaseType, ORMType
    from fastory.features.project_generator import create_project

    custom_root, _ = create_project(
        "no_svc_app",
        tmp_path,
        architecture=Architecture.CUSTOM,
        database=DatabaseType.NONE,
        orm=ORMType.NONE,
        auth=AuthType.NONE,
        docker=False,
        custom_dirs=["models", "routes"],
    )
    monkeypatch.chdir(custom_root)

    # --no-input skips interactive prompt and defaults to standard layers
    res = runner.invoke(app, ["generate", "model", "Widget", "--no-input"])
    assert res.exit_code == 0, res.output
    route_text = (custom_root / "routes/widget.py").read_text(encoding="utf-8")
    ast.parse(route_text)
    assert "from services." not in route_text
    assert "from schemas." not in route_text

    # When all target directories are missing, generate exits non-zero
    shutil.rmtree(custom_root / "models")
    shutil.rmtree(custom_root / "routes")
    res_empty = runner.invoke(app, ["generate", "model", "Ghost", "--no-input"])
    assert res_empty.exit_code != 0


def test_generate_single_route_modular_and_minimal_no_broken_imports(tmp_path: Path, monkeypatch) -> None:
    # Modular single route without schema/service
    res_mod = runner.invoke(app, ["create", "mod_single", "--arch", "modular", "--no-input", "--dir", str(tmp_path)])
    assert res_mod.exit_code == 0, res_mod.output
    mod_root = tmp_path / "mod_single"
    monkeypatch.chdir(mod_root)

    gen_mod = runner.invoke(app, ["generate", "route", "Tag"])
    assert gen_mod.exit_code == 0, gen_mod.output
    mod_route = (mod_root / "modules/tag/router.py").read_text(encoding="utf-8")
    ast.parse(mod_route)
    assert "modules.tag.service" not in mod_route
    assert "modules.tag.schemas" not in mod_route

    # Minimal single route without schema
    res_min = runner.invoke(app, ["create", "min_single", "--arch", "minimal", "--no-input", "--dir", str(tmp_path)])
    assert res_min.exit_code == 0, res_min.output
    min_root = tmp_path / "min_single"
    monkeypatch.chdir(min_root)

    gen_min = runner.invoke(app, ["generate", "route", "Tag"])
    assert gen_min.exit_code == 0, gen_min.output
    min_route = (min_root / "app/routes_tag.py").read_text(encoding="utf-8")
    ast.parse(min_route)
    assert "app.schemas_tag" not in min_route
