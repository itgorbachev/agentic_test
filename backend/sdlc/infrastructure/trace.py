from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class JsonlTraceSink:
    def __init__(self, directory: str | Path):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)

    def path_for(self, run_id: str) -> Path:
        return self.directory / f"{run_id}.jsonl"

    def write(self, run_id: str, event: dict[str, Any]) -> None:
        path = self.path_for(run_id)
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(event, ensure_ascii=False) + "\n")
