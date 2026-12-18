# Spikes

Throwaway scripts that answer one risky question each before the real module is written. They are kept so the
answer stays reproducible; none of them is imported by the API.

- `pull_external.py`: spike #1 of the plan. Pull a brain from an external registry through `vitruvio.runtime`
  with a registry client **we** authenticated (no `OrasRegistryClient.login()`, no `VITRUVIO_REGISTRY_*`), and
  prove `~/.docker/config.json` is untouched.

- `structural_reader.py` exercises a local OCI push and pull, module verification, linked evidence,
  original bytes, the derivation record and history in an SDK-only interpreter. Run from the repository root
  with `uv run --no-project --with 'pyboltzmann[oci,authenticity]==0.12.1' python -I apps/api/spikes/structural_reader.py`.
  The input is a disposable unsigned fixture. No server, credentials or model are required.
