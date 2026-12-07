"""Vérifie NFR-33 : la suppression automatique des PDF sources après un délai
configurable PEUT être activée, et est désactivée par défaut.

Ce champ n'existe pas encore sur `LimitsConfig`
(`src/delonghi/core/config.py`) : l'implémentation devra l'ajouter,
par exemple `delete_sources_after_days: PositiveInt | None = None`."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from delonghi.core.config import LimitsConfig


def test_delete_sources_after_days_defaults_to_none() -> None:
    """Vérifie NFR-33 : la suppression automatique des PDF sources est désactivée par défaut."""
    limits = LimitsConfig()
    assert limits.delete_sources_after_days is None


def test_delete_sources_after_days_accepts_a_positive_integer() -> None:
    """Vérifie NFR-33 : l'option accepte un délai positif en jours quand elle est activée."""
    limits = LimitsConfig(delete_sources_after_days=30)
    assert limits.delete_sources_after_days == 30


def test_delete_sources_after_days_rejects_non_positive_values() -> None:
    """Vérifie NFR-33 : l'option n'accepte pas une valeur nulle ou négative."""
    with pytest.raises(ValidationError):
        LimitsConfig(delete_sources_after_days=0)
