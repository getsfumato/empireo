# Spikes

Throwaway scripts that answer one risky question each before the real module is written. They are kept so the
answer stays reproducible; none of them is imported by the API.

- `pull_external.py`: spike #1 of the plan. Pull a brain from an external registry through `vitruvio.runtime`
  with a registry client **we** authenticated (no `OrasRegistryClient.login()`, no `VITRUVIO_REGISTRY_*`), and
  prove `~/.docker/config.json` is untouched.
