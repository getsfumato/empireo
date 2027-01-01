"""Platform projections over a single installed SDK snapshot."""

from __future__ import annotations

import json
import math
import sqlite3
import threading
import time

from boltzmann.authenticity.authenticator import SnapshotStance
from boltzmann.authenticity.record import read_index
from boltzmann.blocks.memory_type import MemoryType
from boltzmann.brain import Brain
from boltzmann.exceptions import BoltzmannError, CatalogError
from boltzmann.identity.digest import BlockId, OciDigest
from boltzmann.module.composition import Composition
from boltzmann.module.snapshot import Snapshot
from fastapi import HTTPException

from empireo_api.brains.reader.projection import (
    SnapshotProjection,
    claim_error_rebuild,
    ensure_projection,
    present_row,
    projection_identity,
)

# a row verified in one hold of the lock; between two of them another reader's page can go ahead
BATCH = 5
# how long a row that could not be read whole stands before it is verified again
RETRY_SECONDS = 60
# gaps an install never fills: what the brain dropped is not in it
FINAL = frozenset({"blocks", "content"})
_MISSING = object()


class Audits:
    """The history rows of one installed brain, each verified once. An install never changes, so neither does the order
    of its history nor what verifying a row found. What could not be read is a fault of the moment or a pruned
    document: it is kept briefly and asked again."""

    def __init__(self, brain: Brain):
        self._brain = brain
        self._rows = {}  # digest -> (row, when it stops standing)
        self._order = None
        self._lock = threading.Lock()

    def order(self):
        """The digests of the whole history in the order `Brain.audit_history` pages them, read from the snapshot
        documents alone."""
        known = self._order
        if known and time.monotonic() < known[1]:
            return known[0]
        store, head = self._brain.store, self._brain.snapshot().digest
        documents = {}

        def read(identity):
            documents[identity] = None
            try:
                if store.is_resolvable(identity):
                    documents[identity] = Snapshot.from_document(store.get_bytes(identity))
            except (BoltzmannError, ValueError, OSError, KeyError):
                pass
            return documents[identity]

        pending = [head]
        while pending:
            if (identity := pending.pop()) not in documents and (document := read(identity)):
                pending.extend(document.parents)
        # a retained snapshot is listed, but the SDK does not follow its parents
        for identity in map(OciDigest.parse, self._brain.state().get("retained", [])):
            if identity not in documents:
                read(identity)
        rest = [key for key in documents if key != head]
        dated = sorted((k for k in rest if documents[k]), key=lambda k: (documents[k].created_at, str(k)), reverse=True)
        order = [head, *dated, *sorted((k for k in rest if not documents[k]), key=str)]
        whole = all(documents.values())
        self._order = (order, math.inf if whole else time.monotonic() + RETRY_SECONDS)
        return order

    def place(self, digest):
        """How many rows come before this snapshot; None when the history does not hold it."""
        return next((i for i, key in enumerate(self.order()) if str(key) == digest), None)

    def _standing(self, digest):
        row, until = self._rows.get(digest, (None, 0))
        return row if time.monotonic() < until else None

    def page(self, *, offset, limit):
        wanted = self.order()[offset : offset + limit]
        rows = {}
        for start in range(0, len(wanted), BATCH):
            batch = wanted[start : start + BATCH]
            found = {digest: self._standing(digest) for digest in batch}
            if not all(found.values()):
                # one reader verifies while the others wait for the same rows instead of verifying them again
                with self._lock:
                    found = {digest: self._standing(digest) for digest in batch}
                    missing = [i for i, digest in enumerate(batch) if not found[digest]]
                    if missing:
                        first, last = missing[0], missing[-1]
                        audited = self._brain.audit_history(offset=offset + start + first, limit=last - first + 1)
                        if [row.digest for row in audited] != batch[first : last + 1]:
                            # what can be read changed under the order: answer from the SDK alone and start over
                            self._order = None
                            return self._brain.audit_history(offset=offset, limit=limit)
                        for row in audited:
                            whole = (
                                row.document is not None and row.integrity is not None and FINAL.issuperset(row.gaps)
                            )
                            until = math.inf if whole else time.monotonic() + RETRY_SECONDS
                            self._rows[row.digest] = (row, until)
                            found[row.digest] = row
            rows.update(found)
        return [rows[digest] for digest in wanted]


class Reader:
    def __init__(
        self,
        brain: Brain,
        *,
        trusted=True,
        audits: Audits | None = None,
        shared: Reader | None = None,
        root=None,
    ):
        self.trusted = trusted
        self.brain = brain
        self.audits = audits or Audits(brain)
        # Digest-derived projections live on the shared trusted reader for this install.
        self._shared = shared
        self._root = root
        self._projection_lock = threading.RLock()
        self.projection_written = False

    def untrusted(self):
        """Trust-stripped view of this install. Cached bytes stay on the shared reader."""
        return Reader(self.brain, trusted=False, audits=self.audits, shared=self._shared or self, root=self._root)

    def close(self):
        if self._shared is not None:
            return
        cached = self.__dict__.pop("projection", None)
        if isinstance(cached, SnapshotProjection):
            cached.close()

    @property
    def projection(self) -> SnapshotProjection:
        if self._shared is not None:
            return self._shared.projection
        return self._cached("projection", self._open_projection)

    def _open_projection(self) -> SnapshotProjection:
        opened, written = ensure_projection(self, self._root)
        if written:
            self.projection_written = True
        return opened

    def ensure_ready(self):
        """Open or rebuild the persisted projection before the first browse."""
        return self.projection

    def _recover_projection(self):
        owner = self._shared or self
        if not claim_error_rebuild(projection_identity(owner._root)):
            return False
        cached = owner.__dict__.pop("projection", None)
        if isinstance(cached, SnapshotProjection):
            cached.close()
        owner.__dict__.pop("records", None)
        owner.__dict__.pop("canonical_blobs", None)
        opened, written = ensure_projection(owner, owner._root, force=True)
        if written:
            owner.projection_written = True
        owner.__dict__["projection"] = opened
        return True

    def _projection_call(self, name, *args, **kwargs):
        try:
            return getattr(self.projection, name)(*args, **kwargs)
        except (sqlite3.Error, json.JSONDecodeError, UnicodeDecodeError):
            if self._root is None and (self._shared is None or self._shared._root is None):
                raise
            if not self._recover_projection():
                raise
            try:
                return getattr(self.projection, name)(*args, **kwargs)
            except (sqlite3.Error, json.JSONDecodeError, UnicodeDecodeError):
                owner = self._shared or self
                claim_error_rebuild(projection_identity(owner._root))
                raise

    def _cached(self, name, build):
        cached = self.__dict__.get(name, _MISSING)
        if cached is not _MISSING:
            return cached
        with self._projection_lock:
            cached = self.__dict__.get(name, _MISSING)
            if cached is not _MISSING:
                return cached
            value = build()
            self.__dict__[name] = value
            return value

    def auth_status(self, *, integrity, offered=None):
        report = self.brain.authenticate(offered, stance=SnapshotStance.OFFERED if offered else SnapshotStance.HEAD)
        return {**report.model_dump(mode="json"), "state": report.state.value, "integrity": integrity}

    def resolve(self, block_id):
        block = self.brain.resolve(BlockId.parse(block_id))
        return dict(
            block_id=block_id,
            memory_type=block.MEMORY_TYPE.value,
            schema_version=block.SCHEMA_VERSION,
            payload=block.payload(),
        )

    def available(self, kind, identity):
        module = self.brain.module(kind)
        return identity in module and identity not in module.tombstones and self.brain.store.is_resolvable(identity)

    def live_ids(self, kind):
        for identity in self.brain.module(kind).block_ids:
            if self.available(kind, identity):
                yield identity

    def _build_records(self):
        return self._projection_call("records")

    @property
    def records(self):
        if self._shared is not None:
            return self._shared.records
        return self._cached("records", self._build_records)

    def _build_canonical_blobs(self):
        return self._projection_call("canonical_blobs")

    @property
    def canonical_blobs(self):
        if self._shared is not None:
            return self._shared.canonical_blobs
        return self._cached("canonical_blobs", self._build_canonical_blobs)

    def has_content(self, digest):
        return digest in self.canonical_blobs

    def related(self, block_id, *, limit):
        # the block's own registration names its origin, so a cut list never loses it; one that carries an origin leads
        def place(entry):
            record = entry["record"]
            own = record.get("record_type") == "registration" and record.get("block") == block_id
            return 0 if own and record.get("origin") else 1 if own else 2

        records = sorted(self.records.get(block_id, []), key=place)
        return dict(block=block_id, records=records[:limit], count=len(records), truncated=len(records) > limit)

    def _provenance_ids(self, snapshot):
        ref = snapshot.modules.get(MemoryType.PROVENANCE)
        if not ref:
            return set()
        composition = Composition.from_document(self.brain.store.get_bytes(ref.composition))
        if composition.root != ref.root or composition.memory_type != MemoryType.PROVENANCE:
            raise ValueError("Unexpected provenance composition")
        return set(composition)

    def _build_verified_records(self):
        """Match SDK first-parent attribution only where both compositions are available."""
        verified = {}
        store = self.brain.store
        signed = read_index(store).entries
        if not signed:
            return verified
        current = self.brain.snapshot()
        try:
            members = self._provenance_ids(current)
            while members:
                parent = Snapshot.from_document(store.get_bytes(current.first_parent)) if current.first_parent else None
                inherited = self._provenance_ids(parent) if parent else set()
                if str(current.digest) in signed and (added := members - inherited):
                    report = self.brain.authenticate(current.digest)
                    if report.attribution and report.state.value == "authorized":
                        for identity in added:
                            verified[str(identity)] = report.attribution.verified
                if not parent:
                    break
                current, members = parent, inherited
        except (BoltzmannError, ValueError):
            # Pruned history cannot establish which snapshot introduced older claims.
            pass
        return verified

    @property
    def verified_records(self):
        """Signature-derived attribution. An untrusted view never reads the shared trusted map."""
        if not self.trusted:
            return {}
        return self._cached("verified_records", self._build_verified_records)

    def row(self, identity, memory_type=MemoryType.CANONICAL):
        if not self.available(memory_type, identity):
            return dict(block_id=str(identity), memory_type=memory_type.value, title=str(identity), resolvable=False)
        item = self.resolve(str(identity))
        payload = item.pop("payload")
        if memory_type == MemoryType.CANONICAL and payload["blob"] not in self.canonical_blobs:
            payload.pop("blob")
        fields = payload.get("record", payload)
        claims = []
        origin = fields.get("origin")
        for entry in self.records.get(str(identity), []):
            record = entry["record"]
            if record.get("block") != str(identity):
                continue
            if record.get("record_type") == "registration":
                origin = origin or record.get("origin")
            if actor := record.get("actor"):
                claims.append(
                    dict(
                        actor=actor,
                        assisted_by=record.get("assisted_by", []),
                        actor_verified=actor["id"] in self.verified_records.get(entry["block_id"], ()),
                    )
                )
        title = next(
            (
                fields[key]
                for key in ("label", "title", "name", "statement", "record_type", "media_type")
                if isinstance(fields.get(key), str)
            ),
            str(identity),
        )
        return dict(
            **item,
            title=title,
            origin=origin,
            authorship={"claims": claims},
            detail=fields.get("statement", ""),
            kind=fields.get("kind", fields.get("record_type")),
            resolvable=True,
            **{k: payload[k] for k in ("blob", "media_type", "size", "evidence") if k in payload},
        )

    def blocks(self, memory_type, *, limit=100, offset=0, contains=None):
        kind = MemoryType(memory_type)
        ref = self.brain.snapshot().modules.get(kind)
        ids = self.brain.module(kind).block_ids if ref else []
        matches = ids
        rows = None
        if contains and ref:
            matches = self._projection_call("match", kind.value, contains.casefold())
            rows = [
                present_row(stored, self.verified_records)
                for block_id in matches[offset : offset + limit]
                if (stored := self._projection_call("stored_row", block_id)) is not None
            ]
        return dict(
            memory_type=memory_type,
            root=str(ref.root) if ref else None,
            block_count=len(ids),
            matched=len(matches),
            offset=offset,
            limit=limit,
            rows=rows if rows is not None else [self.row(i, kind) for i in matches[offset : offset + limit]],
            truncated=offset + limit < len(matches),
        )

    def place(self, digest):
        return self.audits.place(digest)

    def history(self, *, offset, limit):
        commits = []
        for entry in self.audits.page(offset=offset, limit=limit):
            doc = entry.document
            auth = entry.authentication if self.trusted else None
            claims = entry.attribution if self.trusted else None
            commits.append(
                dict(
                    digest=str(entry.digest),
                    head=entry.head,
                    integrity=entry.integrity,
                    parents=list(map(str, doc.parents)) if doc else [],
                    created_at=doc.created_at if doc else None,
                    trust_root=str(doc.trust_root.digest) if doc and doc.trust_root else None,
                    labels=doc.labels if doc else None,
                    block_count=doc.block_count if doc else 0,
                    modules={
                        k.value: dict(
                            root=str(v.root),
                            block_count=v.block_count,
                            composition=str(v.composition),
                            embedding_model=v.embedding_model,
                            tombstones=len(v.tombstones or []),
                        )
                        for k, v in doc.modules.items()
                    }
                    if doc
                    else {},
                    authenticity=auth.state.value if auth else "unknown",
                    gaps=entry.gaps + (claims.evidence_gaps if claims else ()),
                    authorized=auth.state.value == "authorized" if auth else None,
                    retained=entry.retained,
                    reachable=entry.reachable,
                    first_parent_chain=entry.first_parent_chain,
                    actors=[
                        {"id": a, "verified": a in claims.verified}
                        for a in (*claims.verified, *claims.asserted, *claims.legacy)
                    ]
                    if claims
                    else None,
                )
            )
        return {"commits": commits}

    def catalog_browse(self, classes):
        try:
            return self._catalog_browse(classes)
        except (sqlite3.Error, json.JSONDecodeError, UnicodeDecodeError, KeyError):
            return self._retry_catalog(lambda: self._catalog_browse(classes))

    def _catalog_browse(self, classes):
        nodes = []
        source_ids: set[str] | None = None
        for reference in classes:
            record = self._class_record(reference, missing="protocol")
            direct = self._projection_call("all_class_source_ids", record["class_id"], "direct")
            effective = self._projection_call("all_class_source_ids", record["class_id"], "effective")
            nodes.append(
                dict(
                    class_id=record["class_id"],
                    scheme=record["scheme"],
                    label=record["label"],
                    broader=record["broader"],
                    narrower=record["narrower"],
                    direct_sources=direct,
                    sources=effective,
                )
            )
            chosen = set(effective)
            source_ids = chosen if source_ids is None else source_ids & chosen
        sources = sorted(source_ids or [])
        return dict(
            classes=[node["class_id"] for node in nodes],
            nodes=nodes,
            sources=sources,
            source_rows=[self._present_stored(block_id) for block_id in sources],
        )

    def catalog_sources(
        self,
        reference: str | None = None,
        *,
        membership: str = "effective",
        limit: int = 80,
        offset: int = 0,
    ):
        try:
            return self._catalog_sources(reference, membership=membership, limit=limit, offset=offset)
        except (sqlite3.Error, json.JSONDecodeError, UnicodeDecodeError, KeyError):
            return self._retry_catalog(
                lambda: self._catalog_sources(reference, membership=membership, limit=limit, offset=offset)
            )

    def _catalog_sources(self, reference, *, membership, limit, offset):
        if membership == "unclassified":
            ids, matched = self._projection_call("unclassified_ids", limit=limit, offset=offset)
            class_id = None
        else:
            if membership not in {"direct", "effective"}:
                raise HTTPException(422, {"code": "bad_membership", "message": "membership is direct or effective"})
            record = self._class_record(reference or "")
            class_id = record["class_id"]
            ids, matched = self._projection_call(
                "class_source_ids", class_id, membership, limit=limit, offset=offset
            )
        rows = [self._present_stored(block_id) for block_id in ids]
        return dict(
            reference=reference,
            class_id=class_id,
            membership=membership,
            rows=rows,
            matched=matched,
            offset=offset,
            limit=limit,
            truncated=offset + len(rows) < matched,
        )

    def catalog_tree(self):
        try:
            return self._catalog_tree()
        except (sqlite3.Error, json.JSONDecodeError, UnicodeDecodeError, KeyError):
            return self._retry_catalog(self._catalog_tree)

    def _retry_catalog(self, read):
        if self._root is None and (self._shared is None or self._shared._root is None):
            raise
        if not self._recover_projection():
            raise
        try:
            return read()
        except (sqlite3.Error, json.JSONDecodeError, UnicodeDecodeError, KeyError):
            owner = self._shared or self
            claim_error_rebuild(projection_identity(owner._root))
            raise

    def _class_record(self, reference: str, *, missing: int | str = 404):
        scheme, sep, label = reference.partition("/")
        if not sep or not scheme or not label:
            raise HTTPException(422, "Expected scheme/label")
        record = self._projection_call("class_by_reference", reference)
        if record is None:
            if missing == "protocol":
                raise CatalogError(f"catalog class {label!r} is not declared in scheme {scheme!r}")
            raise HTTPException(missing, {"code": "no_class", "message": f"no class {reference}"})
        return record

    def _present_stored(self, block_id: str):
        stored = self._projection_call("stored_row", block_id)
        if stored is None:
            raise KeyError(block_id)
        return present_row(stored, self.verified_records)

    def _catalog_tree(self):
        catalog = self._projection_call("catalog")
        schemes = []
        for scheme in catalog["schemes"]:
            nodes = {}
            for item in scheme["classes"]:
                nodes[item["class_id"]] = dict(
                    class_id=item["class_id"],
                    scheme=item["scheme"],
                    label=item["label"],
                    reference=item["reference"],
                    broader=item["broader"],
                    narrower=item["narrower"],
                    direct_source_count=item["direct_source_count"],
                    effective_source_count=item["effective_source_count"],
                )
            schemes.append(
                dict(
                    name=scheme["name"],
                    exclusive=scheme["exclusive"],
                    classes=list(nodes.values()),
                    roots=[_branch(nodes, i, set()) for i, n in nodes.items() if not n["broader"]],
                )
            )
        return dict(
            snapshot=catalog["snapshot"],
            schemes=schemes,
            source_count=catalog["source_count"],
            unclassified_count=len(catalog["unclassified_ids"]),
        )


def _branch(nodes, identity, seen):
    node = nodes[identity]
    if identity in seen:
        return dict(node, cycle=True, children=[])
    return dict(node, children=[_branch(nodes, i, seen | {identity}) for i in node["narrower"] if i in nodes])
