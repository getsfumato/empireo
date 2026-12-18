# Phase one verification

Track progress in [#43](https://github.com/getsfumato/empireo/issues/43) and [#84](https://github.com/getsfumato/empireo/issues/84). The phase stays open until the packaged workflow, performance budgets and the two-person acceptance run pass. Use only synthetic material in shared tests.

## Reproduce on a second machine

Use Git, GitHub CLI, OpenSSH (ssh-agent, ssh-keygen and ssh-add), Docker Desktop with Compose supporting !override, Python 3.11+ and uv. Run from the Empireo checkout. The test creates a temporary archive from tracked sources, generates a fresh Ed25519 key and starts a randomly named stack. It needs free loopback ports 13002, 15552 and 18002. It never reads the development env files, mounts existing brains or forwards webhooks to the development API. Cleanup removes only the test project's volumes, containers and local Compose images. If interrupted by a hard kill, identify the exact empireo-phase-* project in docker compose ls before removing its resources.

### Published client and standalone platform

Run from the PR checkout. Build the platform from the tracked application code and install the client separately.

```sh
set -eu
client=$(mktemp -d)
bundle=vitruvio-v0.37.0-wheels
gh release download v0.37.0 -R getsfumato/vitruvio -p "$bundle.tar.gz" -D "$client"
(
  cd "$client"
  echo "50c00ca5f0dfb4b7e4b47a429cd18f9a0e0ec20b8f6fa3ae36b2bc4d74c68991  $bundle.tar.gz" | sha256sum -c -
  tar xzf "$bundle.tar.gz"
  uv venv --python 3.12 cli
  uv pip install --python cli/bin/python --find-links "$bundle" vitruvio==0.37.0 requests cryptography
)
export VITRUVIO_PYTHON="$client/cli/bin/python"
export VITRUVIO_BUNDLE="$client/$bundle.tar.gz"
export VITRUVIO_SDK_WHEEL="$client/pyboltzmann-0.12.1-py3-none-any.whl"
curl -fsSL https://files.pythonhosted.org/packages/c4/cc/fc786542084a0a55ef4b4923a970ada642305973f63715447d38d6b7315a/pyboltzmann-0.12.1-py3-none-any.whl -o "$VITRUVIO_SDK_WHEEL"
infra/scripts/phase-one.sh
```

The harness uses the active local Docker Unix socket and a temporary Docker configuration. Remote engines are unsupported because the registry and API bind to loopback. The released client runs in Python isolated mode and its import paths must resolve to files from the verified wheels.

Set `PHASE_CONFIG_ONLY=1` to validate Compose or `PHASE_SKIP_WEB=1` for the API and registry suite without the browser smoke check. The API and jobs images must contain PyBoltzmann and exclude Vitruvio. The script reports the client and platform versions separately. The optional `--candidate` flag selects an unpublished client without applying any branch patches.

The script starts a dedicated SSH agent with one ephemeral signing key. It signs the snapshot and checks the installed digest, authorized signature and verified actor. This proves attribution under the test brain's governance policy. External trust in a production signing identity is a separate decision.

The stack test seeds two disposable identities and CLI-scoped PATs inside the isolated API, then creates a private project over HTTP. A synthetic WAV and a manually annotated time span test the publication, webhook, worker, installation, integrity check, unavailable search (503) and Range paths without downloading models. Expected access sequence for the second account is denied, reader, maintainer, removed. The final request verifies that device logout does not affect the first identity. The web container starts, but browser onboarding is tested separately.

### Other gates

- Run the opt-in Docker transfer test from #82 with EMPIREO_TEST_DATABASE_URL pointing to a **disposable** Postgres database, EMPIREO_TEST_REDIS_URL to isolated Redis, VITRUVIO_TEST_PYTHON to a client including Vitruvio #142 and SDK 0.11+, and EMPIREO_LONG_TRANSFER=1. The API test suite drops and recreates tables. Never use a development URL.
- Run the PDF and audio workers from Vitruvio #144 and #145. Register originals with normalization disabled. Use `vitruvio ingest passages SOURCE DERIVATIVE.jsonl` from #146, supplying the recording time with timezone for audio. Only use --reviewed after checking flagged pages. Build indices, push and pull into an initialized empty brain. Check lexical audio search, a cross-language semantic page query, original bytes, signature trust and reported model tags.
- For Clerk Development, use independent profiles and two account holders. Each approves their own device login. Check own private projects, crossed reads, reader and maintainer changes, removal, scoped token renewal, old bearer expiry and device logout. Record elapsed times, HTTP statuses and versions only. Keep tokens and personal media out of reports.
- Roll back application images and schema together. Stop ingress before changing the proxy or rolling back the proposal identity migration. That downgrade drops the requester and source bindings. Re-upgrade and verify permissions before reopening access. Keep Distribution private throughout.

### Recover a private upload after a lost acknowledgment

Use a client with the passage importer, file staging and registry resume support (Vitruvio #146, #143 and #142) and a pyboltzmann build with UploadJournal (#76). Set VITRUVIO_PYTHON to that isolated interpreter. Run the following from the Empireo checkout.

```sh
infra/scripts/phase-one.sh --candidate --interrupt-upload
```

The test adds 9 MiB of synthetic random data to the signed brain. It discards the second successful PATCH response, repeats the push and checks the three byte offsets (0, 4194304 and 8388608). It then runs the same signature, offline, Range and role checks as the normal suite. The script scopes the journal to the disposable registry and discards the temporary client state on exit. A missing journal must fail this test. Use the default run without the interruption flag for older clients.
