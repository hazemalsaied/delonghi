"""Le graphe de dépendances déclaré ne peut pas divergier des étapes réelles.

`delonghi.core.steps.STEP_DEPENDS_ON` duplique, sous forme déclarative, le `depends_on`
de chaque étape. Cette duplication est voulue : ARCH-06 interdit à l'API d'importer un
module d'étape (importer une étape, c'est tenir de quoi l'exécuter), alors que
`POST /books/{slug}/steps/{step}/rerun` doit savoir ce qu'une relance invalide (STEP-09).

Ce fichier est le garde-fou de cette duplication : si une étape change ses dépendances
sans que la déclaration suive, c'est ici que cela échoue — et non silencieusement dans
une route qui invaliderait les mauvaises étapes.
"""

from __future__ import annotations

import pytest

from delonghi.core.steps import REGISTRY, STEP_DEPENDS_ON, transitive_dependents
from delonghi.core.steps.registry import register_all


@pytest.fixture(autouse=True)
def _registered() -> None:
    register_all()


def test_the_declared_graph_matches_the_registered_steps() -> None:
    """Vérifie STEP-09, ARCH-06 : la déclaration est exactement le `depends_on` des
    étapes enregistrées, ni plus ni moins."""
    declared = {step: tuple(deps) for step, deps in STEP_DEPENDS_ON.items()}
    real = {step_id: tuple(step.depends_on) for step_id, step in REGISTRY.items()}
    assert declared == real


def test_rerunning_the_cover_invalidates_nothing() -> None:
    """Vérifie STEP-09 : aucune étape ne dépend de P2 (la couverture), donc la relancer
    n'invalide rien — une règle positionnelle (« tout ce qui suit ») serait fausse."""
    assert transitive_dependents("P2") == []


def test_rerunning_the_toc_verification_invalidates_everything_built_on_it() -> None:
    """Vérifie STEP-09 : relancer P6 invalide P7 à P13, transitivement."""
    assert transitive_dependents("P6") == ["P7", "P8", "P9", "P10", "P11", "P12", "P13"]


def test_the_dependents_are_returned_in_pipeline_order() -> None:
    """Vérifie STEP-09 : l'ordre est celui du pipeline (`P9` avant `P10`), et non
    l'ordre lexicographique, qui placerait `P10` avant `P9`."""
    assert transitive_dependents("P8") == ["P9", "P10", "P11", "P12", "P13"]
