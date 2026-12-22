from __future__ import annotations

import os
from functools import lru_cache

from sdlc.application.bootstrap import create_service, project_root
from sdlc.presentation.api import create_app

from pathlib import Path


@lru_cache(maxsize=1)
def get_service():
    return create_service()


def get_app():
    static_env = os.environ.get("SDLC_STATIC_DIR")
    static_dir = Path(static_env) if static_env else project_root() / "dist"
    return create_app(get_service(), static_dir=static_dir if (static_dir / "index.html").is_file() else None)


app = get_app()


def main() -> None:
    import uvicorn

    host = os.environ.get("SDLC_HOST", "0.0.0.0")
    port = int(os.environ.get("SDLC_PORT", "8080"))
    uvicorn.run("sdlc.presentation.server:app", host=host, port=port, log_level="info")


if __name__ == "__main__":
    main()
