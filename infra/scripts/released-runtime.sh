#!/bin/sh
set -eu
. ./infra/runtime.env
file="vitruvio-v${VITRUVIO_VERSION}-wheels.tar.gz"
url="https://github.com/getsfumato/vitruvio/releases/download/v${VITRUVIO_VERSION}/${file}"
python - "$url" "$VITRUVIO_WHEELS_SHA256" <<'PY'
import hashlib
import pathlib
import shutil
import sys
import tarfile
import tempfile
import urllib.request

with tempfile.TemporaryFile() as blob:
    with urllib.request.urlopen(sys.argv[1], timeout=90) as response:
        shutil.copyfileobj(response, blob)
    blob.seek(0)
    if hashlib.file_digest(blob, "sha256").hexdigest() != sys.argv[2]:
        raise SystemExit("unexpected Vitruvio release digest")
    blob.seek(0)
    with tarfile.open(fileobj=blob, mode="r:gz") as bundle:
        for member in bundle:
            if member.isfile() and member.name.endswith(".whl"):
                target = pathlib.Path("wheels") / pathlib.Path(member.name).name
                with target.open("xb") as output:
                    shutil.copyfileobj(bundle.extractfile(member), output)
PY
