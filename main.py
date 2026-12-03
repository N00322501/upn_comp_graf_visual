from __future__ import annotations

import logging
import sys
from pathlib import Path

LOG_FORMAT = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"


def _configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO, format=LOG_FORMAT, datefmt="%H:%M:%S", stream=sys.stderr
    )
    logging.getLogger("OpenGL").setLevel(logging.WARNING)


def main() -> int:
    _configure_logging()
    log = logging.getLogger("main")
    root = Path(__file__).resolve().parent
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    try:
        from core.application import Application
    except ImportError as exc:
        log.error(
            "Faltan dependencias o módulos del proyecto: %s. Instale con: python -m pip install pygame-ce PyOpenGL PyOpenGL-accelerate numpy",
            exc,
        )
        return 2
    try:
        application = Application()
    except Exception as exc:
        log.exception("No se pudo inicializar la aplicación")
        print(f"No se pudo iniciar Galería de Tiro 3D: {exc}", file=sys.stderr)
        return 3
    try:
        return application.run()
    except Exception as exc:
        log.exception("La aplicación terminó con un error")
        print(f"Galería de Tiro 3D se cerró por un error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
