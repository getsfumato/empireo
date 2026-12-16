"""Check the editable lock before the release sync replaces its path sources."""

import json
import re
import sys
import tomllib
from importlib.metadata import distribution
from pathlib import Path


def check(installed: bool) -> None:
    env = dict(line.split("=", 1) for line in Path("infra/runtime.env").read_text().splitlines() if "=" in line)
    release = env["VITRUVIO_VERSION"]
    project = tomllib.loads(Path("apps/api/pyproject.toml").read_text())["project"]
    pins = [dep for dep in project["dependencies"] if dep.startswith("pyboltzmann")]
    if len(pins) != 1 or not (pin := re.fullmatch(r"pyboltzmann(?:\[[^]]+\])?==([\d.]+)", pins[0])):
        raise SystemExit("API must pin exactly one pyboltzmann release")
    sdk = pin[1]
    packages = tomllib.loads(Path("uv.lock").read_text())["package"]
    seen = set()
    for package in packages:
        name = package["name"]
        for dep in package.get("metadata", {}).get("requires-dist", []):
            if dep["name"] == "pyboltzmann" and dep.get("specifier") != f"=={sdk}":
                raise SystemExit(f"{name} requires a different SDK in uv.lock")
        if name != "pyboltzmann" and not name.startswith("vitruvio-"):
            continue
        expected = sdk if name == "pyboltzmann" else release
        if name in seen or package["version"] != expected:
            raise SystemExit(f"expected a single {name} {expected} in uv.lock")
        seen.add(name)
        if installed:
            dist = distribution(name)
            origin = json.loads(dist.read_text("direct_url.json") or "{}")
            if dist.version != expected or origin.get("dir_info", {}).get("editable"):
                raise SystemExit(f"expected published {name} {expected}")
        elif name != "pyboltzmann" and not list(Path("wheels").glob(f"{name.replace('-', '_')}-{release}-*.whl")):
            raise SystemExit(f"missing {name} {release} in verified wheel bundle")
    if not {"vitruvio-runtime", "pyboltzmann"} <= seen:
        raise SystemExit("missing runtime or SDK in uv.lock")


if __name__ == "__main__":
    check(installed=sys.argv[1:] == ["--installed"])
