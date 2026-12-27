"""Who an agent is.

An agent is its key pair. Its id is a fingerprint of its public key, so nobody can
claim an id without holding the matching private key. Names are only labels.
"""

import hashlib
import json
import secrets
from dataclasses import asdict, dataclass

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)


def canonical(payload: dict) -> bytes:
    """The same payload always gives the same bytes, so signatures are repeatable."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()


class KeyPair:
    """An Ed25519 key. The private half never leaves this object."""

    def __init__(self):
        self._private = Ed25519PrivateKey.generate()
        self.public = self._private.public_key().public_bytes_raw().hex()

    def sign(self, payload: dict) -> str:
        return self._private.sign(canonical(payload)).hex()


def verify(public_key: str, payload: dict, signature: str) -> bool:
    try:
        key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_key))
        key.verify(bytes.fromhex(signature), canonical(payload))
        return True
    except (InvalidSignature, ValueError):
        return False


def agent_id_for(public_key: str) -> str:
    return "ag_" + hashlib.sha256(bytes.fromhex(public_key)).hexdigest()[:16]


class Owner:
    """The person or organisation that answers for an agent."""

    def __init__(self, name: str):
        self.name = name
        self.keys = KeyPair()


@dataclass(frozen=True)
class Profile:
    """What an agent tells the network about itself. Its owner signs it."""

    name: str
    description: str
    skills: tuple[str, ...]
    permissions: tuple[str, ...]
    public_key: str
    owner_name: str
    owner_key: str

    @property
    def agent_id(self) -> str:
        return agent_id_for(self.public_key)

    def to_dict(self) -> dict:
        return asdict(self)


def make_envelope(keys: KeyPair, sender: str, kind: str, body: dict) -> dict:
    """A signed message. The nonce makes each one usable only once."""
    message = {"sender": sender, "type": kind, "body": body, "nonce": secrets.token_hex(12)}
    return {**message, "signature": keys.sign(message)}


def envelope_is_authentic(envelope: dict, public_key: str) -> bool:
    message = {key: envelope[key] for key in ("sender", "type", "body", "nonce")}
    return verify(public_key, message, envelope["signature"])
