"""Standard data locations for a project inside the repo."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


def repo_root(start: Path | None = None) -> Path:
    """Walk up from `start` (default: cwd) to the directory holding `.git`."""
    here = (start or Path.cwd()).resolve()
    for p in (here, *here.parents):
        if (p / ".git").exists():
            return p
    raise FileNotFoundError(f"no git repo above {here}")


@dataclass(frozen=True)
class ProjectPaths:
    root: Path

    @classmethod
    def for_project(cls, name: str, start: Path | None = None) -> ProjectPaths:
        return cls(repo_root(start) / "projects" / name)

    @property
    def raw(self) -> Path:
        return self.root / "data" / "raw"

    @property
    def processed(self) -> Path:
        return self.root / "data" / "processed"
