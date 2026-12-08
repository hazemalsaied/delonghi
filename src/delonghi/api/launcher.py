"""Starting a Cloud Run Job from the API, and authenticating Pub/Sub (API-06, ADR-031).

Both abstractions are `Protocol`s of the API layer, like `TokenVerifier`
(`delonghi.api.auth`), and deliberately **not** ports of the core: the core never
launches a job and never authenticates a caller. Their real implementations live in
`delonghi.adapters.gcp.jobs` and here (`GoogleOidcVerifier`); unit tests inject
fakes, so no test ever calls Google (QA-06).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Protocol


class JobLauncher(Protocol):
    def launch(
        self,
        job: str,
        *,
        args: Sequence[str] = (),
        env: Mapping[str, str] = {},
    ) -> str:
        """Start `job`, overriding its entry point `args` and adding `env`.

        Returns the name Cloud Run gives the execution.

        ADR-031: this is how the trigger passes `DELONGHI_JOB_IDS` to the worker,
        the same `overrides.containerOverrides` mechanism Cloud Scheduler uses.
        A plain `str` is returned on purpose: a shared return type would force the
        GCP adapter to import this module, and an adapter must not depend on the
        API layer (`.claude/rules/adapters.md`).
        """
        ...


class OidcVerifier(Protocol):
    def verify(self, token: str, *, audience: str) -> str:
        """Verify a Google OIDC token and return the caller's service-account email.

        Raises on an invalid, expired or wrongly-addressed token. API-06 forbids
        accepting a Firebase token here, which this rejects naturally: a Firebase
        token is not signed by Google's OIDC token issuer for this audience.
        """
        ...


class GoogleOidcVerifier:
    """Real `OidcVerifier`, backed by `google.oauth2.id_token` (API-06)."""

    def verify(self, token: str, *, audience: str) -> str:
        import google.auth.transport.requests
        from google.oauth2 import id_token

        request = google.auth.transport.requests.Request()
        claims = id_token.verify_oauth2_token(token, request, audience)
        email = claims.get("email")
        if not email or not claims.get("email_verified", False):
            raise ValueError("OIDC token carries no verified email claim")
        return str(email)
