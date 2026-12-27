"""Proof that an account holds a key: a message of ours, signed with it by `ssh-keygen -Y sign`.

A public key is public. Until its private half signs, a listed key says nothing about who made a signature.
"""

from __future__ import annotations

import uuid

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from empireo_api.db import Signature, SshKey, TrustRootKey
from empireo_api.ssh_keys.fingerprint import parse_public_key

# Not the namespace of snapshots, so neither signature can be passed off as the other.
NAMESPACE = "key@empireo.studio"
# What the protocol verifies. Another type can sign nothing Empireo would attribute.
VERIFIABLE = "ssh-ed25519"


class ProofError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def challenge(key: SshKey, handle: str) -> str:
    """What the key signs. It names the account, so whoever signs reads who they vouch for, and this row, so a
    signature stops counting once the key is removed."""
    return f"@{handle} on Empireo holds this key ({key.id})"


def command(key: SshKey, handle: str) -> str:
    return f"printf '%s' '{challenge(key, handle)}' | ssh-keygen -Y sign -n {NAMESPACE} -f ~/.ssh/id_ed25519"


def check(key: SshKey, handle: str, armored: str) -> None:
    """Raise ProofError unless `armored` is this key's signature over its challenge."""
    from boltzmann.authenticity.sshsig import SshSignature, verify
    from boltzmann.exceptions import BoltzmannError, VerificationUnavailableError

    try:
        signature = SshSignature.parse(armored.strip())
        if signature.public_key.blob != parse_public_key(key.public_key).blob:
            raise ProofError("proof_other_key", f"that signature was made with {signature.fingerprint}")
        verify(signature, challenge(key, handle).encode(), namespace=NAMESPACE)
    except VerificationUnavailableError:
        raise  # ours to fix: it says nothing about the signature
    except BoltzmannError as exc:
        raise ProofError("proof_invalid", str(exc)) from exc


async def attribute(session: AsyncSession, fingerprint: str, user_id: uuid.UUID | None) -> None:
    """Say whose the signatures and trust-root keys already indexed under this fingerprint are, or that they are
    nobody's. A brain read later asks for itself (brains/indexer.py)."""
    made = (Signature.key_fingerprint == fingerprint, Signature.outcome == "valid")
    await session.execute(update(Signature).where(*made).values(user_id=user_id))
    await session.execute(update(TrustRootKey).where(TrustRootKey.fingerprint == fingerprint).values(user_id=user_id))
