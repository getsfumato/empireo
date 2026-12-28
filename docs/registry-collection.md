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

4. The registry's configuration has no `storage.cache.blobdescriptor`. The one inside the `registry:3` image has it, and
   the registry then accepts a push whose layers were just deleted. The script refuses to run with it, but it cannot see
   one set by an environment variable of the registry's own container (`REGISTRY_STORAGE_CACHE_...`).

## Every week

```
EMPIREO_COLLECT=--apply docker compose -f infra/compose.yaml --profile collect up -d registry-collect
```

It runs when it starts and then every `EMPIREO_COLLECT_EVERY` seconds (a week). Start it at an hour with few pushes:
they get a 503 while it runs. With Compose's app overlay, add `-f infra/compose.app.yaml`.

After a failure it tries again in ten minutes. It needs the API and the hook secret (`EMPIREO_REGISTRY_HOOK_SECRET`). In a deployment whose registry stores in S3
or R2, run the same image with the registry's own configuration and no volume.

`docker compose logs registry-collect` ends with `collected`. If it says that the pause was lost, nothing is wrong with
the registry: the next one finishes the work. The pause ends by itself two minutes after
the collection does. If it says that the pause was lost *before the end*, look for pushes made in those minutes.

## Media left from before

Installs evicted before ADR-0017 left their media in `EMPIREO_MEDIA_DIR` or its bucket, with nothing that says whose it
was. It is a copy: emptying `media/sha256/` is safe, and reads use the installs until they are made again.

## Repositories left from before

A brain deleted before ADR-0017 left its tags. This marks them, and the worker empties them:

```sql
UPDATE repository_names n SET gone_at = now()
WHERE gone_at IS NULL AND NOT EXISTS (SELECT 1 FROM brains b WHERE b.repository = n.name);
```
