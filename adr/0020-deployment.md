# ADR-0020 — One machine per environment, and the web on Vercel

Decided 2027-01-01, for #25, #54 and #58.

## Context

The API and the worker share a disk, where brains are installed, and the registry sits behind Nginx, which asks the API
about every request. What is sold first is the registry and the `vitruvio` CLI. The remote runtime comes right after.

## Decision

- **The web is on Vercel**, and everything else on **one DigitalOcean machine per environment**, in New York, with Docker
  Compose (`infra/compose.deploy.yaml`). Production's PostgreSQL is managed; staging's is a container.
- **`main` is production and `development` is staging.** A push runs the checks and deploys what changed since the last
  deployment that worked. A version that does not answer is replaced by the one before.
- **A migration only adds**, because going back does not undo it. Removing a column takes two deployments.
- **Downloads go from R2 to whoever asks**, with an address that expires. Uploads go through the machine.
- **Caddy names what the internet reaches.** `/internal/*` and `/hooks/registry*` do not exist outside.
- **GitHub holds a key that can only deploy**: on the machine it runs `infra/deploy/ctl.sh` and nothing else. The secrets
  of the application are on the machine and not in GitHub.
- **Each environment has a private network from the first day**, since a machine cannot be moved to another later. The
  runtime gets a machine and a Redis of its own in it.

## Consequences

- Deploying the API interrupts it for some seconds, pushes and pulls included.
- One machine is one point of failure. What is lost with it is the installs, which are made again, and the queue.
- An upload through the web has to end, or say something, within two minutes: it is how long Vercel waits.

## Rejected

- **Fly.io**: a volume belongs to one Machine, so the API and the worker could not be apart either, and it is leaving São
  Paulo in 2027.
- **Railway** cuts a request at five minutes, and **Render** costs more than twice as much.
- **Hetzner** is the cheapest, without managed PostgreSQL and farther from South America.
- **The web on the same machine**: previews of each pull request and the CDN are worth the 20 dollars.
