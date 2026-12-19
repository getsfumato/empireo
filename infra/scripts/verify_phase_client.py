"""Verify installed client files against the v0.37.1 bundle and its locked SDK."""

import hashlib
import io
import sys
import tarfile
import zipfile
from importlib.metadata import distributions
from importlib.util import find_spec
from pathlib import Path

BUNDLE = "31c30df9a518f1a91a5122de8fbe2275e1eed213eea53cedfb92447ba67baed2"
SDK = "dccb8f8c25932413690ea78dd19cdaadc7688fc7a63b5b7ecc93b8bc978719cb"


def checked(path: str, digest: str) -> io.BytesIO:
    data = Path(path).read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise SystemExit(f"Release checksum mismatch for {path}")
    return io.BytesIO(data)


def verify(bundle: str, sdk: str) -> None:
    wheels = {"pyboltzmann": checked(sdk, SDK)}
    with tarfile.open(fileobj=checked(bundle, BUNDLE)) as archive:
        for member in archive:
            if member.isfile() and member.name.endswith(".whl"):
                name = Path(member.name).name.split("-")[0].replace("_", "-")
                wheels[name] = io.BytesIO(archive.extractfile(member).read())

    verified = set()
    seen = set()
    for dist in distributions():
        name = dist.name.lower().replace("_", "-")
        if name != "pyboltzmann" and name != "vitruvio" and not name.startswith("vitruvio-"):
            continue
        if name in seen or name not in wheels:
            raise SystemExit(f"Unexpected distribution {name}")
        seen.add(name)
        with zipfile.ZipFile(wheels[name]) as wheel:
            for path in wheel.namelist():
                # Installers regenerate RECORD and add their own metadata.
                if path.endswith(("/", ".dist-info/RECORD")):
                    continue
                installed = Path(dist.locate_file(path))
                if not installed.is_file() or installed.read_bytes() != wheel.read(path):
                    raise SystemExit(f"Installed release file mismatch for {path}")
                verified.add(installed.resolve())
    if not {"vitruvio", "vitruvio-runtime", "pyboltzmann"} <= seen:
        raise SystemExit("Incomplete phase-one client")
    for module in ("boltzmann", "vitruvio.cli", "vitruvio.kernel", "vitruvio.runtime", "vitruvio.ingest.evidence"):
        spec = find_spec(module)
        if not spec or not spec.origin or Path(spec.origin).resolve() not in verified:
            raise SystemExit(f"Unexpected client import origin for {module}")


if __name__ == "__main__":
    verify(*sys.argv[1:])
