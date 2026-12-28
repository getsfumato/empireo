# Collecting what the registry no longer needs

`infra/registry/collect.sh` deletes from the registry's storage what no tag reaches (ADR-0017). What it deletes cannot be
brought back.

## Before the first one

1. Have a backup of the registry's storage, and have restored it once (ADR-0009).
2. Run it dry. It says how much would go:

   ```
   docker compose -f infra/compose.yaml run --rm --entrypoint /collect.sh registry-collect
   ```

3. Check that the proxy sends `X-Original-Method` (`infra/registry/proxy.conf.template`). With a proxy that does not, reads
   are refused too during a collection.

## Every week

```
EMPIREO_COLLECT=--apply docker compose -f infra/compose.yaml --profile collect up -d registry-collect
```

It runs when it starts and then every `EMPIREO_COLLECT_EVERY` seconds (a week). Start it at an hour with few pushes:
they get a 503 while it runs. With Compose's app overlay, add `-f infra/compose.app.yaml`.

It needs the API, Redis and the hook secret (`EMPIREO_REGISTRY_HOOK_SECRET`). In a deployment whose registry stores in S3
or R2, run the same image with the registry's own configuration and no volume.

`docker compose logs registry-collect` ends with `collected`. If it says that the pause was lost, nothing is wrong with
the registry: the next one finishes the work. To open the pushes by hand, delete `empireo:registry:paused` in Redis, and
only when no collection is running.

## Repositories left from before

A brain deleted before ADR-0017 left its tags. This marks them, and the worker empties them:

```sql
UPDATE repository_names n SET gone_at = now()
WHERE gone_at IS NULL AND NOT EXISTS (SELECT 1 FROM brains b WHERE b.repository = n.name);
```
