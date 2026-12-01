"""Where the code lives versus where run data lives.

Code (this package, the FastAPI app, tests, main.py) is under ``fast_api/``.
Run data — ``.env``, ``assets/`` and ``output/`` — stays at the repository
root so other backends (e.g. ``rust_api/``) can share it. Set
``VIDEO_MAKER_ROOT`` to point the code at a different data root.
"""
import os
from pathlib import Path

CODE_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = Path(os.environ.get("VIDEO_MAKER_ROOT") or CODE_ROOT.parent).resolve()
CLI_SCRIPT = CODE_ROOT / "main.py"
