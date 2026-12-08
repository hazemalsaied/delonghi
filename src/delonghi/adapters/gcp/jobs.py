"""`JobLauncher` on the Cloud Run Admin API v2 (ARCH-03, ADR-031).

`POST .../jobs/{job}:run` with `overrides.containerOverrides[]` — the same call and
the same body shape as the Cloud Scheduler task of `infra/modules/scheduler`, so
there is one trigger mechanism in the system, not two.

The exact response of that endpoint has not been exercised against a live API from
this environment (see `infra/README.md`): only its documented shape is relied upon.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from delonghi.core.errors import DelonghiError

RUN_API = "https://run.googleapis.com/v2"
SCOPE = "https://www.googleapis.com/auth/cloud-platform"


class JobLaunchError(DelonghiError):
    """Cloud Run refused to start the job."""

    code = "JOB_LAUNCH_FAILED"


class CloudRunJobLauncher:
    """Starts a Cloud Run Job with per-execution overrides (ADR-031)."""

    def __init__(self, *, project_id: str, region: str, session: Any | None = None) -> None:
        self._project_id = project_id
        self._region = region
        self._session = session

    def _authorized_session(self) -> Any:
        if self._session is not None:
            return self._session
        import google.auth
        from google.auth.transport.requests import AuthorizedSession

        credentials, _ = google.auth.default(scopes=[SCOPE])
        self._session = AuthorizedSession(credentials)
        return self._session

    def launch(
        self,
        job: str,
        *,
        args: Sequence[str] = (),
        env: Mapping[str, str] = {},
    ) -> str:
        override: dict[str, Any] = {}
        if args:
            override["args"] = list(args)
        if env:
            override["env"] = [{"name": key, "value": value} for key, value in env.items()]

        url = f"{RUN_API}/projects/{self._project_id}/locations/{self._region}/jobs/{job}:run"
        body: dict[str, Any] = {}
        if override:
            body["overrides"] = {"containerOverrides": [override]}

        response = self._authorized_session().post(url, json=body, timeout=30)
        if response.status_code >= 400:
            raise JobLaunchError(
                f"Cloud Run refused to run {job!r}: {response.status_code} {response.text}"
            )
        payload = response.json()
        return str(payload.get("name") or payload.get("metadata", {}).get("name", ""))
