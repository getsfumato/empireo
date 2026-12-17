# Phase one verification

Track progress in [#43](https://github.com/getsfumato/empireo/issues/43) and [#84](https://github.com/getsfumato/empireo/issues/84). The phase stays open until the packaged workflow, performance budgets and the two-person acceptance run pass. Use only synthetic material in shared tests.

## Reproduce on a second machine

Use Git, GitHub CLI, OpenSSH (ssh-agent, ssh-keygen and ssh-add), Docker Desktop with Compose supporting !override, Python 3.11+ and uv. Run from the Empireo checkout. The test creates a temporary archive from tracked sources, generates a fresh Ed25519 key and starts a randomly named stack. It needs free loopback ports 13002, 15552 and 18002. It never reads the development env files, mounts existing brains or forwards webhooks to the development API. Cleanup removes only the test project's volumes, containers and local Compose images. If interrupted by a hard kill, identify the exact empireo-phase-* project in docker compose ls before removing its resources.

### While the Empireo PRs are independent

Use fresh clones. The named branches below refer to PRs #80, #79, #82 and #83. The script applies only the application and infrastructure changes to an untracked temporary copy. Running it does not merge branches. Use this candidate mode while those PRs are independent.

```sh
git fetch origin main
git fetch origin \
  refs/pull/80/head:refs/heads/chore/released-runtime \
  refs/pull/79/head:refs/heads/feat/tenant-isolation \
  refs/pull/82/head:refs/heads/feat/oci-short-lived-auth \
  refs/pull/83/head:refs/heads/feat/proposal-job-access
```

For the published client, use the same verified bundle as the server. This example runs from the #85 branch and keeps all generated files under a fresh temporary directory.

```sh
set -eu
client=$(mktemp -d)
git archive chore/released-runtime infra/runtime.env infra/scripts/released-runtime.sh | tar -x -C "$client"
uv venv --python 3.11 "$client/cli"
(
  cd "$client"
  mkdir wheels
  PATH="$client/cli/bin:$PATH" sh infra/scripts/released-runtime.sh
  . ./infra/runtime.env
  uv pip install --python "$client/cli/bin/python" --find-links "$client/wheels" \
    "$client/wheels/vitruvio-$VITRUVIO_VERSION-py3-none-any.whl" requests cryptography
  uv pip check --python "$client/cli/bin/python"
)
VITRUVIO_PYTHON="$client/cli/bin/python" infra/scripts/phase-one.sh --candidate --released-client
```

The published client check compares runtime and SDK versions with the API and rejects editable installs. The verified pair is Vitruvio 0.33.1 and pyboltzmann 0.11.0. It submits a hand-annotated candidate through the released task API. This covers the private registry, worker and reader independently of the passage importer.

To additionally exercise rendition import, use a separate checkout of Vitruvio #146 and omit --released-client. With no flags, the script uses the published client and the current checkout. Candidate mode adds the strict proxy and expiry checks.

```sh
(cd ../vitruvio && gh pr checkout 146 && uv sync --all-packages)
export VITRUVIO_PYTHON="$(cd ../vitruvio && pwd)/.venv/bin/python"
infra/scripts/phase-one.sh --candidate
```

### After releases

After the maintainer merges each dependency PR, verify its publication before updating downstream pins. Use a clean client environment installed from the official wheel bundle, set VITRUVIO_PYTHON to that interpreter and run `infra/scripts/phase-one.sh` on the integrated branch. Verify the SDK pin in both applications, the bundle checksum and the resolved environment. A successful candidate check alone cannot close the official installation gate.

The script starts a dedicated SSH agent with one ephemeral signing key. It signs the snapshot and checks the installed digest, authorized signature and verified actor. This proves attribution under the test brain's governance policy. External trust in a production signing identity is a separate decision.

The stack test seeds two disposable identities and CLI-scoped PATs inside the isolated API, then creates a private project over HTTP. A synthetic WAV and a manually annotated time span test the publication, webhook, worker, installation, integrity check, search and Range paths without downloading models. Expected access sequence for the second account is denied, reader, maintainer, removed. The final request verifies that device logout does not affect the first identity. The web container starts, but browser onboarding is tested separately.

### Other gates

- Run the opt-in Docker transfer test from #82 with EMPIREO_TEST_DATABASE_URL pointing to a **disposable** Postgres database, EMPIREO_TEST_REDIS_URL to isolated Redis, VITRUVIO_TEST_PYTHON to a client including Vitruvio #142 and SDK 0.11+, and EMPIREO_LONG_TRANSFER=1. The API test suite drops and recreates tables. Never use a development URL.
- Run the PDF and audio workers from Vitruvio #144 and #145. Register originals with normalization disabled. Use `vitruvio ingest passages SOURCE DERIVATIVE.jsonl` from #146, supplying the recording time with timezone for audio. Only use --reviewed after checking flagged pages. Build indices, push and pull into an initialized empty brain. Check lexical audio search, a cross-language semantic page query, original bytes, signature trust and reported model tags.
- For Clerk Development, use independent profiles and two account holders. Each approves their own device login. Check own private projects, crossed reads, reader and maintainer changes, removal, scoped token renewal, old bearer expiry and device logout. Record elapsed times, HTTP statuses and versions only. Keep tokens and personal media out of reports.
- Roll back application images and schema together. Stop ingress before changing the proxy or rolling back the proposal identity migration. That downgrade drops the requester and source bindings. Re-upgrade and verify permissions before reopening access. Keep Distribution private throughout.

### Recover a private upload after a lost acknowledgment

Use a client with the passage importer, file staging and registry resume support (Vitruvio #146, #143 and #142) and a pyboltzmann build with UploadJournal (#76). Set VITRUVIO_PYTHON to that isolated interpreter. While the server changes are independent, run the following from the Empireo checkout.

```sh
infra/scripts/phase-one.sh --candidate --interrupt-upload
```

The test adds 9 MiB of synthetic random data to the signed brain. It discards the second successful PATCH response, repeats the push and checks the three byte offsets (0, 4194304 and 8388608). It then runs the same signature, search, Range and role checks as the normal suite. The script scopes the journal to the disposable registry and discards the temporary client state on exit. A missing journal must fail this test. Use the default run without the interruption flag for older clients.

After the compatible releases and server integration, use a fresh packaged client and run `infra/scripts/phase-one.sh --candidate --interrupt-upload`. This uses the annotated candidate API for the time span and checks matching client and server versions.
