<h1>
  <img src="assets/logo.png" alt="Fastory Logo" width="72" align="absmiddle" />
  Fastory
</h1>

**Version:** 0.2.2 | **Python:** >=3.10 | **License:** MIT

**A Python-based CLI developer toolkit designed to simplify, standardize, and accelerate FastAPI backend development.**

Fastory eliminates repetitive project setup, reduces manual boilerplate coding, and helps teams maintain clean, consistent FastAPI architectures from initial scaffolding through ongoing feature development and project validation.

---

## Table of Contents

- [About & Purpose](#about--purpose)
- [Problems Fastory Solves](#problems-fastory-solves)
- [Core Features](#core-features)
- [Installation](#installation)
- [Commands](#commands)
- [License](#license)

---

## About & Purpose

While **FastAPI** is fast and expressive, it intentionally leaves project layout, database wiring, authentication setup, and code organization up to the developer. Every time a new backend service is started—or a new entity is added—developers end up repeating the same setup steps across projects.

**Fastory** provides a structured, interactive CLI workflow (`fastory`) that scaffolds runnable FastAPI applications, generates multi-layer CRUD components, configures databases/auth/Docker integrations, and validates existing FastAPI projects against architectural conventions.

---

## Problems Fastory Solves

| Pain Point in Manual FastAPI Setup | How Fastory Handles It |
| --- | --- |
| **Repetitive folder & file boilerplate** | Generates complete project layouts (`main.py`, `config.py`, `.env.example`, `requirements.txt`, `tests/`, etc.) in a single command. |
| **Inconsistent architectures across projects** | Offers repeatable templates (`layered`, `minimal`, `modular`, and `custom`) and tracks project metadata in `.fastory.json`. |
| **Tedious multi-file CRUD wiring** | `fastory generate` creates matching `model`, `schema`, `repository`, `service`, and `route` files and registers routers automatically. |
| **Error-prone DB, ORM, and JWT setup** | Generates ready-to-use SQLAlchemy/SQLModel sessions, PostgreSQL/MySQL/SQLite config, JWT auth utilities, and Dockerfiles. |
| **Structural drift over time** | `fastory check` audits FastAPI projects (including non-Fastory repos) for missing layers, `__init__.py` files, broken local imports, and env mismatches. |
| **Missing or deleted directories** | `fastory add dir` restores missing standard packages or creates new custom directories cleanly without touching existing code. |

---

## Core Features

### 1. Project Generator
Creates a complete, runnable FastAPI project through a single interactive or flag-driven command (`fastory create`).
- **Four architecture modes**:
  - **`layered`**: `models/`, `schemas/`, `routes/`, `services/`, `repositories/`, `core/`, `middleware/`, `utils/`, `tests/`
  - **`minimal`**: Compact `app/` package (`main.py`, `config.py`, `routes.py`, `models.py`, `schemas.py`) + `tests/`
  - **`modular`**: Domain-driven `modules/<feature>/` + `core/` + `tests/`
  - **`custom`**: Choose **Yes/No** for each standard directory and add your own custom-named directories
- **Runnable out of the box**: Includes a `/health` endpoint, `pydantic-settings` configuration, `.env.example`, `.gitignore`, `requirements.txt`, `README.md`, and `tests/test_health.py`.
- **Interactive arrow-key UI**: Clean `npm`-style prompts with keyboard navigation (`↑`/`↓` + `Enter`) that only advance when you press **Enter**.

### 2. Component Generator
Generates backend components for new entities (such as `User`, `Product`, or `Order`) inside an existing Fastory project (`fastory generate`).
- **Full-stack CRUD generation**: Creates `model`, `schema` (`Base`, `Create`, `Update`, `Read`), `repository`, `service`, and `route` (with `GET`, `POST`, `PUT`, `DELETE` endpoints).
- **Selective generation**: Generate a single layer (`fastory generate schema Product`) or pick specific layers with `--only model,schema,route`.
- **Architecture & ORM aware**: Adapts file paths and imports automatically to `layered`, `minimal`, or `modular` layouts and `sqlalchemy`, `sqlmodel`, or in-memory repositories.
- **Automatic router registration**: Wires newly generated routers into `main.py` (or `app/main.py`).

### 3. Configuration Manager
Handles technical integrations both interactively during `fastory create` and post-creation via `fastory add`.
- **Databases & ORMs**: Supports `postgresql`, `mysql`, and `sqlite` with `sqlalchemy` or `sqlmodel` (engine, session dependency `get_db`, `DATABASE_URL` placeholder in `.env.example`, and driver dependencies in `requirements.txt`).
- **JWT Authentication**: Generates password hashing (`passlib[bcrypt]`), JWT token encode/decode utilities (`pyjwt`), OAuth2 Bearer `get_current_user` dependency, and `/auth/register`, `/auth/login`, `/auth/me` routes.
- **Docker**: Generates `Dockerfile`, `docker-compose.yml` (including a `db` service for PostgreSQL or MySQL), and `.dockerignore`.
- **Smart filtering & directory management**: Running `fastory add` only lists integrations not yet included in your project, and `fastory add dir` lets you restore missing standard folders or add new custom directories anytime.

### 4. Project Validator
Inspects existing FastAPI projects—both Fastory-managed and manually created—without modifying user files (`fastory check`).
- **Structure & entrypoints**: Verifies `main.py` / `app/main.py`, configuration modules, and expected architecture directories.
- **Python packages**: Checks for missing `__init__.py` files in package directories.
- **Dependencies & environment**: Verifies `fastapi`, `uvicorn`, and configured ORM/auth packages in `requirements.txt` / `pyproject.toml`, and compares `.env` against `.env.example`.
- **Syntax & import checks**: Parses `.py` files with Python's `ast` module to detect syntax errors and broken local imports, providing actionable remediation suggestions (such as `fastory add dir <name>`).

---

## Installation

```bash
pip install fastory
```

---

## Commands

### `fastory create [PROJECT_NAME]`
Scaffolds a new FastAPI project with your chosen architecture (`layered`, `minimal`, `modular`, or `custom`) and optional database, ORM, JWT auth, and Docker setup. Prompts interactively for any omitted options (including the project name).


### `fastory generate <COMPONENT_TYPE> <NAME>`
Generates backend components (`model`, `schema`, `repository`, `service`, `route`) for an entity inside a Fastory project and registers new routers automatically. Use `model`/`resource` for a full CRUD stack, or `--only` for specific layers.


### `fastory add [SUBCOMMAND]`
Adds integrations or directories to an existing Fastory project. Running `fastory add` with no subcommand shows an interactive menu of only what isn't configured yet.


### `fastory check`
Inspects a FastAPI project for missing entrypoints, architecture folders, `__init__.py` files, dependencies, `.env` keys, syntax errors, and broken local imports without modifying files.


### `fastory --version` / `fastory --help`
Displays the installed Fastory version or lists available CLI commands and flags.

---

## License

This project is licensed under the **MIT License** — you are free to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of this software, provided the copyright notice and permission notice are included.

See the [LICENSE](LICENSE) file for the full license text.
