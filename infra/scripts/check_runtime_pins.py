"""Guard the platform lock against client-only runtime dependencies."""

import tomllib
from pathlib import Path

packages = tomllib.loads(Path("uv.lock").read_text())["package"]
if any(p["name"].startswith("vitruvio") for p in packages):
    raise SystemExit("Client packages must stay in the isolated compatibility job")
if not any(p["name"] == "pyboltzmann" for p in packages):
    raise SystemExit("Missing protocol SDK")
