# Deploying

`main` is production (`empireo.studio`) and `development` is staging (`staging.empireo.studio`). Why it is like this is in
ADR-0020.

| | Production | Staging |
| --- | --- | --- |
| Web | Vercel, production | Vercel, environment `staging` |
| API, worker, registry | `api.` and `registry.empireo.studio` | `api.staging.` and `registry.staging.empireo.studio` |
| PostgreSQL | DigitalOcean, managed | a container |
| Storage | `empireo-registry-prod`, `empireo-media-prod` | `empireo-registry-staging`, `empireo-media-staging` |
| Backup | `empireo-backup-prod`, locked for 30 days | none |
| Clerk | the production instance | the development instance |
| Polar | the real organization | the sandbox |

## Every day

Open a pull request to `development`. Merged, it is on staging when `deploy` ends. A pull request from `development` to
`main` takes it to production. Only what changed is deployed, and the web after the API.

A migration only adds: the version before has to run on the new schema.

To go back to the version before, or to see how a machine is:

```
ssh ops@<ip> sudo empireo rollback
ssh ops@<ip> sudo empireo status
```

`rollback` is undone by the next push. To stay, revert the commit.

## Making an environment

Staging first. Every script says what it would do, and does it with `--apply`.

1. **Buckets.** `infra/deploy/r2.sh`, and the keys it lists at its top.
2. **A key for the deployments**: `ssh-keygen -t ed25519 -N '' -C empireo-staging -f <file outside the repository>`.
3. **The machine.** `infra/deploy/digitalocean.sh staging <fingerprint> <email>`, and then, once:

   ```
   ssh root@<ip> 'bash -s' -- staging "'$(cat <file>.pub)'" <infra/deploy/setup-server.sh
   ```

   Afterwards root does not log in: `ops` does, with the same key. Check it before closing that session.
4. **Names.** `infra/deploy/dns.sh staging <ip>`. Caddy gets the certificates when it first starts.
5. **Secrets.** `infra/deploy/secrets.example` says which file holds what. They go in through the input:

   ```
   infra/deploy/put.sh ops@<ip> registry.env <file-with-NAME=value-lines
   ```

6. **Clerk.** For production `infra/clerk/setup.sh create`, `config` and, in its dashboard, the credentials of Google and
   GitHub and the webhook. Staging uses the development instance and a webhook of its own.
7. **Web.** `infra/deploy/vercel.sh`, and Clerk's two keys with `infra/deploy/vercel.sh clerk staging`.
8. **GitHub.** `infra/deploy/github.sh staging <ip> <key file> <Vercel token file>`, and then the switch:

   ```
   gh variable set EMPIREO_DEPLOY --repo getsfumato/empireo --body staging
   ```

   `"staging production"` once production is ready.
9. Push to `development`.

Billing is in `docs/plans.md`. It is switched on in `secrets.env`.

## Backups

Every day at 05:00 UTC the `backup` service copies what is new to `empireo-backup-prod`: the blobs and the media once, and
one folder per day with the dump of the database and the registry's tags. Nothing there can be deleted or overwritten for
30 days. `infra/backup/backup.sh` says how it is arranged, and what it deletes afterwards. To make one now:

```
ssh ops@<ip> sudo docker exec empireo-backup-1 backup.sh
```

It does not cover losing the Cloudflare account (ADR-0009).

### Restoring

Into a new bucket and an empty database: it refuses anything else. Add `EMPIREO_RESTORE_BUCKET`,
`EMPIREO_RESTORE_DATABASE_URL` and the remote `RCLONE_CONFIG_INTO_*` to `backup.env`, and then, on the machine, run
`restore.sh` in a container of the image `empireo-backup` with that file:

```
sudo docker run --rm --network empireo_default --env-file /etc/empireo/backup.env empireo-backup restore.sh
```

To go on from there, point `registry.env` and `secrets.env` at them and deploy. Take the key that writes `INTO` away.

Do it once before the first collection, and note here the day and how long it took.

## Collecting

`EMPIREO_COLLECT` of `deploy.env` is empty: every week it only says what it would delete. Once a restore was proven:

```
infra/deploy/put.sh ops@<ip> deploy.env <<<'EMPIREO_COLLECT=--apply'
```

## Before opening to everybody

- Polar approved the organization, and a real purchase was made and refunded.
- The legal pages are in force (`docs/legal.md`).
- A backup was restored, and the weekly collection works.
- Then `sign_up_mode` of `infra/clerk/config.json` changes to `public`.

## What tells when something is wrong

DigitalOcean writes when the disk, the memory or the CPU are high. The workflow `watch` fails when a container is down,
nothing answers, the disk is over 80 % or the last backup is over 30 hours old.

## The remote runtime

Not deployed yet. It gets a machine of its own in the same private network, with its own compose file and its own Redis,
and only the API reaches it, over HTTPS with a private authority (`EMPIREO_RUNTIME_CA_FILE`).
