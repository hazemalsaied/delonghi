"""Vérifie NFR-32 : une demande d'ingestion d'un `tester` doit comporter une
déclaration de droits horodatée. Teste ici directement les modèles
`delonghi.core.models.jobs.RightsDeclaration` / `IngestionRequest` (pas une
route HTTP : `/requests` est hors périmètre de ce ticket, voir T-043)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from delonghi.core.models import IngestionRequest, RightsDeclaration


def test_rights_declaration_requires_declared_at() -> None:
    """Vérifie NFR-32 : construire une `RightsDeclaration` sans `declared_at` échoue."""
    with pytest.raises(ValidationError):
        RightsDeclaration(text="I own the rights")  # type: ignore[call-arg]


def test_ingestion_request_requires_rights_declaration_with_declared_at() -> None:
    """Vérifie NFR-32 : une `IngestionRequest` dont `rights_declaration` n'a pas de `declared_at` ne peut pas être construite."""
    with pytest.raises(ValidationError):
        IngestionRequest(
            id="r-1",
            user_id="u-1",
            upload_uri="uploads/x.pdf",
            rights_declaration={"text": "I own the rights"},  # type: ignore[arg-type]
        )
