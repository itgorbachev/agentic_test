from __future__ import annotations

from pathlib import Path


class WorkspaceError(ValueError):
    pass


class FileSystemWorkspace:
    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _resolve(self, rel: str) -> Path:
        if not rel:
            raise WorkspaceError("empty workspace path")
        if Path(rel).is_absolute():
            raise WorkspaceError(f"absolute workspace path is not allowed: {rel}")
        target = (self.root / rel).resolve()
        try:
            target.relative_to(self.root)
        except ValueError as exc:
            raise WorkspaceError(f"path escapes workspace: {rel}") from exc
        return target

    def read_text(self, rel: str) -> str:
        return self._resolve(rel).read_text(encoding="utf-8")

    def write_text(self, rel: str, content: str) -> str:
        target = self._resolve(rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return target.relative_to(self.root).as_posix()

    def exists(self, rel: str) -> bool:
        try:
            return self._resolve(rel).is_file()
        except WorkspaceError:
            return False

    def glob(self, pattern: str) -> list[str]:
        results: list[str] = []
        for path in self.root.glob(pattern):
            if not path.is_file():
                continue
            resolved = path.resolve()
            try:
                rel = resolved.relative_to(self.root)
            except ValueError:
                continue
            results.append(rel.as_posix())
        return sorted(results)
