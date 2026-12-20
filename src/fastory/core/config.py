"""Project configuration and metadata management (.fastory.json)."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional

from fastory import __version__

CONFIG_FILENAME = ".fastory.json"


class Architecture(str, Enum):
    """Supported FastAPI project architectures."""

    LAYERED = "layered"
    MINIMAL = "minimal"
    MODULAR = "modular"
    CUSTOM = "custom"


class DatabaseType(str, Enum):
    """Supported database backends."""

    POSTGRESQL = "postgresql"
    MYSQL = "mysql"
    SQLITE = "sqlite"
    NONE = "none"


class ORMType(str, Enum):
    """Supported ORM libraries."""

    SQLALCHEMY = "sqlalchemy"
    SQLMODEL = "sqlmodel"
    NONE = "none"


class AuthType(str, Enum):
    """Supported authentication mechanisms."""

    JWT = "jwt"
    NONE = "none"


@dataclass
class FastoryConfig:
    """Metadata stored in .fastory.json for a Fastory-managed project."""

    project_name: str
    architecture: Architecture = Architecture.LAYERED
    database: DatabaseType = DatabaseType.NONE
    orm: ORMType = ORMType.NONE
    auth: AuthType = AuthType.NONE
    docker: bool = False
    fastory_version: str = __version__
    components: list[str] = field(default_factory=list)
    custom_dirs: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        """Serialize configuration to a JSON-compatible dictionary."""
        data = asdict(self)
        data["architecture"] = self.architecture.value
        data["database"] = self.database.value
        data["orm"] = self.orm.value
        data["auth"] = self.auth.value
        return data

    @classmethod
    def from_dict(cls, data: dict) -> FastoryConfig:
        """Deserialize configuration from a dictionary."""
        return cls(
            project_name=data["project_name"],
            architecture=Architecture(data.get("architecture", Architecture.LAYERED.value)),
            database=DatabaseType(data.get("database", DatabaseType.NONE.value)),
            orm=ORMType(data.get("orm", ORMType.NONE.value)),
            auth=AuthType(data.get("auth", AuthType.NONE.value)),
            docker=bool(data.get("docker", False)),
            fastory_version=data.get("fastory_version", __version__),
            components=list(data.get("components", [])),
            custom_dirs=list(data.get("custom_dirs", [])),
        )

    def save(self, project_root: Path) -> Path:
        """Write configuration to .fastory.json in the project root."""
        config_path = project_root / CONFIG_FILENAME
        config_path.write_text(json.dumps(self.to_dict(), indent=2) + "\n", encoding="utf-8")
        return config_path

    @classmethod
    def load(cls, project_root: Path) -> FastoryConfig:
        """Load configuration from .fastory.json in the project root."""
        config_path = project_root / CONFIG_FILENAME
        if not config_path.exists():
            raise FileNotFoundError(f"No {CONFIG_FILENAME} found in {project_root}")
        data = json.loads(config_path.read_text(encoding="utf-8"))
        return cls.from_dict(data)


def find_project_root(start: Optional[Path] = None) -> Optional[Path]:
    """Walk upward from `start` (default cwd) to locate a directory with .fastory.json."""
    current = (start or Path.cwd()).resolve()
    for parent in [current, *current.parents]:
        if (parent / CONFIG_FILENAME).is_file():
            return parent
    return None
