# Using empireo

The whole loop, from a brain on your disk to a merged proposal from someone else. Every command here is one the
pages themselves print; the web never writes a brain and never holds a private key.

The examples use the development stack: the web on `localhost:3000`, the registry on `localhost:5050` (plain HTTP,
hence `--insecure`). A brain called `simulacion` in a project called `facultad` belongs to the handle `alex`.

## 1. Arrive

1. **Sign in** with GitHub, Google or a passkey. Identity is Clerk's; empireo never sees a password.
2. **Choose a handle.** It is permanent: it is the namespace of every repository you push
   (`<registry>/alex/...`) and the subject your trust roots should name (`empireo.studio/alex`).
3. **Register the SSH key you sign with** under Settings › SSH keys. Paste the public key, or import the ones
   GitHub publishes for your account. Then **verify** it: run the `ssh-keygen -Y sign` command the page shows and
   paste the signature. From then on, any trust root or signature that names that fingerprint reads `@alex`
   instead of "claimed". Only `ssh-ed25519` keys can be verified, the type that signs snapshots.
4. **Mint an access token** under Settings › Tokens with `registry:write`. It is shown once. The CLI presents it
   to the registry as a password.

## 2. Publish a brain

1. **Create the project** (`facultad`) and **register the brain** in it (`simulacion`). The repository is
   `<registry>/alex/facultad-simulacion`; the page shows the exact push command until the first snapshot arrives.
2. **Log the CLI in once**, with the token on stdin:

   ```console
   vitruvio registry login localhost:5050 --username alex --token-stdin < token.txt
   ```

   For the plain-HTTP development registry, the brain's `vitruvio.toml` needs `insecure = true` under
   `[registry]`.
3. **Sign, then push:**

   ```console
   vitruvio auth sign <key-fingerprint>
   vitruvio dist push localhost:5050/alex/facultad-simulacion --tag latest --insecure
   ```

   The registry notifies empireo and the page fills in within seconds: head, modules, history, trust root and
   signatures. An unsigned push is accepted too; the page will say so (see below).

## 3. Read what you published

The overview answers one question in two parts, and keeps them apart on purpose.

- **Integrity** says whether the bytes are the snapshot: every block hashes to its id and every module recomputes
  to its Merkle root. The registry alone cannot vouch for that, so the stamp reads "unverified" until a signed-in
  visitor opens the brain and empireo installs it; then it reads `intact` or `failed`.
- **Authenticity** says who stands behind the snapshot, as the protocol judges it against the trust root that
  travels inside it:
  - `authorized`: signed by a key the trust root lists, with the scope the change required.
  - `unsigned`: no signature refers to the head. The page counts the earlier snapshots that are signed and, to a
    maintainer, shows how to sign and push again.
  - `attributable`: signed, but by a key the trust root does not hold. The signature names who, not with what
    authority.
  - `unauthorized`: signed by a trust-root key that lacks the scope.

A brain can be `intact` and `unsigned` at once. That is the usual state of a brain nobody has signed yet, and the
reason the two are never folded into one badge.

The tabs go deeper once the brain is installed: **Modules** lists blocks per module with their provenance,
**Catalog** browses the canonical evidence by its classification axes, **History** is the snapshot chain with each
snapshot's verdict and declared actors, **Trust** lists the keys in force and every signature, and **Search**
answers with evidence: each match carries the canonical sources it rests on and whether they verified. Press `/`
anywhere to search.

## 4. Decide who reads it

Under the brain's Settings (owners and maintainers only):
Only the owner can change visibility. Private pulls require a member with registry:read or registry:write on their device token.

- **Visibility.** Public brains are readable by anyone, on the web and with `vitruvio dist pull`. Private brains
  are readable by project members only; the change takes effect on the next registry token, so an anonymous pull
  fails from then on.
- **Members** are managed on the project page, by handle: `maintainer` can push, `reader` can pull a private
  brain. The owner is always both.

## 5. Link a brain that lives elsewhere

A brain already published to Docker Hub, GHCR, Harbor or Amazon ECR can be linked into a project instead of
pushed: empireo reads it where it is, and your pushes keep going there. Read anonymously, or attach a
repository-scoped token saved under Settings › Registries; a saved token is only ever offered to the host it
was saved for. Settings › Registries lets you pick Docker Hub, GHCR, Amazon ECR, Harbor or generic OCI,
test the connection, rotate the secret, and remove a credential. A credential in use asks before Empireo
forgets it. The page shows `Read-only` or `Read + Write` from the last probe and never shows the stored
secret. Harbor uses a project robot account on a custom HTTPS host. The operator can allow every
custom host with `EMPIREO_ALLOW_CUSTOM_EXTERNAL_REGISTRIES=true`, or list specific hosts in
`EMPIREO_EXTERNAL_REGISTRY_HOSTS` while that flag stays off. ECR uses an IAM access key that can call
`ecr:GetAuthorizationToken` and the target repository. Empireo polls the linked tag with a conditional `HEAD`
and re-reads when the digest changes. The brain Settings page shows the last sync, any sync error, and
webhook controls. You can also point a Harbor `PUSH_ARTIFACT` webhook, or a CI HMAC
webhook, at `POST /api/webhooks/registry/{brain_id}` after creating a secret from that page or with
`POST /api/b/{owner}/{project}/{brain}/webhook`. Harbor's Auth Header is the `Authorization` value Empireo
returns once (`Bearer <secret>`); Harbor does not send an HMAC signature. The webhook only asks Empireo to
re-check the registry. Manual re-read from Settings still works. Remote search and explain against a linked
registry stay off until the operator sets `EMPIREO_EXTERNAL_RUNTIME_ENABLED=true`. The brain owner needs a
`runtime` or `complete` plan; a missing plan or a used-up query allowance is reported on the search page.
When that flag is on and the stored credential can push to the linked repository, Empireo mirrors the
pinned head into an Empireo staging repository and stages the unsigned draft beside it. Ingest workers
read that temporary Empireo mirror. Drafts and the mirror expire after seven days when
`EMPIREO_DRAFT_RETENTION_ENABLED=true`. Publication still needs a human
signature. Write controls appear only for a write-capable brain, and they point at the existing signing
inbox. OCI tags have no atomic compare-and-swap, so use a dedicated Empireo-only push account and a
managed tag. Ingest workers never receive the user's registry credentials. Pages and embedding tokens
are plan limits and are not enforced yet. The `runtime` plan stays off sale until Polar product IDs
are verified.

## 6. Propose knowledge to someone else's brain

The contributor never pushes to the target. They publish their version in their own namespace and offer it.

1. **Contributor:** pull the target into a project of your own, add knowledge, push to your repository:

   ```console
   vitruvio dist pull localhost:5050/alex/facultad-simulacion --tag latest --insecure
   # ingest, commit, sign
   vitruvio dist push localhost:5050/maria/facultad-simulacion --tag latest --insecure
   ```

2. **Contributor:** on the target brain, open a proposal naming your repository and tag. empireo fetches your
   snapshot beside the target's history and plans the reconciliation: the common ancestor, what each module gains
   and loses, a verdict per incoming block (validated, contradicted, pending review, rejected), and what each merge
   strategy keeps of your signatures. Your snapshot is judged as an offer: signed by a key the target's trust root
   does not list, it reads `attributable`, not forged.
3. **Maintainer:** review it on the page, then merge from the CLI with the commands the proposal prints:

   ```console
   vitruvio --brain simulacion dist fetch localhost:5050/maria/facultad-simulacion --tag latest --no-reconcile
   vitruvio --brain simulacion reconcile plan <offered-digest>
   vitruvio --brain simulacion reconcile merge <offered-digest> --reason "PR #1: ..."
   vitruvio --brain simulacion dist push localhost:5050/alex/facultad-simulacion --tag latest --insecure
   ```

   When the pushed head's history contains the offered snapshot, empireo marks the proposal merged by itself.
   A proposal can also be closed without merging.

## When something reads wrong

| What the page says | What it means | What to do |
|---|---|---|
| Key "claimed" in the trust root | The key is in the trust root but no empireo user proved it is theirs | Register it, and verify it, under Settings › SSH keys |
| Head "unsigned" over a signed history | The last push went out without `auth sign` | Sign the head and push again |
| "The head names X as its author, but no signing key vouches for that name" | The snapshot declares an actor its signatures do not stand behind | Sign with a key whose subject is that actor |
| Integrity "unverified" | Not installed yet | Sign in and open the brain; the install starts by itself |
| Install failed | The registry refused or the brain is over the size limit | Retry from the row under the tabs; for a linked brain, check the saved token |
