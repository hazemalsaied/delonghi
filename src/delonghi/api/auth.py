"""Firebase Authentication (ARCH-06, API-02, ROLE-11): verifies the bearer token.

`FirebaseTokenVerifier` wraps `firebase_admin.auth.verify_id_token`; it is never
called by unit tests (QA-06), which inject a fake `TokenVerifier` instead.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from fastapi import Request

from delonghi.api.errors import APIError


@dataclass
class Identity:
    """The authenticated caller, decoded from a verified token."""

    uid: str
    email: str | None


class TokenVerifier(Protocol):
    def verify(self, token: str) -> Identity:
        """Decode and verify a bearer token; raise on an invalid or expired one."""
        ...


class FirebaseTokenVerifier:
    """Real `TokenVerifier`, backed by Firebase Authentication (ROLE-11)."""

    def verify(self, token: str) -> Identity:
        from firebase_admin import auth as firebase_auth

        decoded = firebase_auth.verify_id_token(token)
        return Identity(uid=decoded["uid"], email=decoded.get("email"))


def get_deps(request: Request) -> Any:
    """FastAPI dependency: the `ApiDeps` injected into `create_app` (`delonghi.api.app`).

    Typed `Any` (not `ApiDeps`) to avoid a circular import at module load time:
    FastAPI resolves every dependency's type hints eagerly, and `app.py` is the
    module that imports the route modules that use this dependency.
    """
    return request.app.state.deps


def get_identity(request: Request) -> Identity:
    """FastAPI dependency: the caller's identity from `Authorization: Bearer <token>`.

    Raises a 401 `APIError` (API-05) if the header is missing, malformed, or the
    token fails verification. Routes that skip this dependency (`/public/*`) need
    no authentication at all (ROLE-12).
    """
    header = request.headers.get("Authorization")
    if header is None or not header.startswith("Bearer "):
        raise APIError(401, "UNAUTHENTICATED", "missing or malformed Authorization header")
    token = header.removeprefix("Bearer ").strip()
    deps = get_deps(request)
    try:
        return deps.verifier.verify(token)
    except Exception as exc:
        raise APIError(401, "UNAUTHENTICATED", "invalid or expired token") from exc
