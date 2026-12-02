"""Tests de l'étape P10 — métadonnées thématiques (métadonnées implicites) :
champs produits, bornes des mots-clés, sources limitées à la TDM vérifiée et au
résumé général, forme d'origine des entités, provenance `generated` et
préservation des entrées `manual` lors d'une relance (P10-01 à P10-05, GEN-17)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from delonghi.core import paths
from delonghi.core.artifacts import read_model, write_json
from delonghi.core.config import load_config
from delonghi.core.container import Ports, build_ports
from delonghi.core.errors import InvalidModelOutputError
from delonghi.core.models import (
    Book,
    GeneratedBy,
    ImplicitEntity,
    ImplicitMetadata,
    ImplicitMetadataProposal,
    ImplicitMetadataResult,
    NamedEntityDraft,
    NodeKind,
    Provenance,
    Summary,
    SummaryLevel,
    SummaryResult,
    TocEntry,
    VerifiedToc,
)
from delonghi.core.models.metadata import ExplicitMetadata
from delonghi.core.models.provenance import Field
from delonghi.core.prompts import PromptRegistry
from delonghi.core.steps.base import StepContext
from delonghi.core.steps.p10_thematic import ThematicStep
from tests.fakes import FakeLLMProvider, fake_registry

SLUG = "republique-syrienne-a71c0e94"
NOW = datetime(2026, 1, 1, tzinfo=UTC)


def _field(value: object) -> Field:
    return Field(value=value, source="page:1", updated_at=NOW)


def _metadata(
    *, title: str = "La République syrienne", authors: str = "Michel Seurat"
) -> ExplicitMetadata:
    return ExplicitMetadata(
        slug=SLUG,
        version=1,
        fields={
            "title": _field(title),
            "authors": _field([authors]),
            "language": _field("fra"),
        },
    )


def _toc(titles: list[str]) -> VerifiedToc:
    return VerifiedToc(
        entries=[
            TocEntry(
                id=f"e{i}",
                title=title,
                level=1,
                kind=NodeKind.CHAPTER,
                source=Provenance.EXTRACTED,
            )
            for i, title in enumerate(titles)
        ]
    )


def _summaries(book_text: str) -> SummaryResult:
    return SummaryResult(
        slug=SLUG,
        version=1,
        summaries=[
            Summary(
                id="s-book",
                target_id="book",
                level=SummaryLevel.BOOK,
                language="fra",
                text=book_text,
                generated_by=GeneratedBy(provider="fake", model="fake-model", prompt_version="v1"),
            )
        ],
    )


def _proposal(**overrides: object) -> ImplicitMetadataProposal:
    data: dict[str, object] = {
        "themes": ["autoritarisme"],
        "subjects": ["révolution syrienne"],
        "disciplines": ["science politique"],
        "keywords": ["État", "autoritarisme", "révolution", "société civile", "Syrie"],
        "periods": ["2011-2020"],
        "places": [NamedEntityDraft(name="Damas")],
        "persons": [
            NamedEntityDraft(
                name="ألكسيس دو توكفيل",
                original_form="Alexis de Tocqueville",
                original_language="fra",
                type="person",
            )
        ],
        "organizations": [],
        "works": [],
    }
    data.update(overrides)
    return ImplicitMetadataProposal(**data)


def _setup(
    *,
    toc_titles: list[str] | None = None,
    book_text: str = "Résumé général du livre sur la révolution syrienne.",
    metadata: ExplicitMetadata | None = None,
    book: Book | None = None,
) -> tuple[StepContext, Ports, FakeLLMProvider]:
    registry = fake_registry()
    config = load_config({})
    ports = build_ports(config, registry)
    strong = ports.llm["strong"]
    assert isinstance(strong, FakeLLMProvider)
    meta = metadata or _metadata()
    ports.state_store.save_book(
        book
        or Book(
            slug=SLUG,
            sha256="a" * 64,
            original_filename="x.pdf",
            owner_id="u1",
            main_language="fra",
        )
    )
    write_json(ports.storage, paths.step_file(SLUG, 1, "P3", "explicit.json"), meta)
    write_json(
        ports.storage,
        paths.step_file(SLUG, 1, "P6", "verified.json"),
        _toc(toc_titles or ["Chapitre Un", "Chapitre Deux"]),
    )
    write_json(
        ports.storage, paths.step_file(SLUG, 1, "P9", "summaries.json"), _summaries(book_text)
    )
    ctx = StepContext(
        slug=SLUG,
        version=1,
        step_id="P10",
        config=config,
        ports=ports,
        prompts=PromptRegistry.from_repository(),
    )
    return ctx, ports, strong  # type: ignore[return-value]


def _result(ports: Ports) -> ImplicitMetadataResult:
    path = paths.step_file(SLUG, 1, "P10", "implicit.json")
    return read_model(ports.storage, path, ImplicitMetadataResult)


def _user(call: object) -> str:
    return next(m.content for m in call.messages if m.role == "user")  # type: ignore[attr-defined]


# --- P10-01 : champs produits, bornes des mots-clés ---------------------------------------------


def test_result_has_all_nine_fields_populated_from_the_proposal() -> None:
    """Vérifie P10-01 : l'étape produit les neuf champs (`themes`, `subjects`,
    `disciplines`, `keywords`, `periods`, `places`, `persons`, `organizations`,
    `works`), chacun rempli à partir de la proposition du modèle."""
    ctx, ports, strong = _setup()
    strong.script([_proposal()])

    ThematicStep().run(ctx)

    metadata = _result(ports).metadata
    assert [e.name for e in metadata.themes] == ["autoritarisme"]
    assert [e.name for e in metadata.subjects] == ["révolution syrienne"]
    assert [e.name for e in metadata.disciplines] == ["science politique"]
    assert len(metadata.keywords) == 5
    assert [e.name for e in metadata.periods] == ["2011-2020"]
    assert [e.name for e in metadata.places] == ["Damas"]
    assert [e.name for e in metadata.persons] == ["ألكسيس دو توكفيل"]
    assert metadata.organizations == []
    assert metadata.works == []


@pytest.mark.parametrize("count", [4, 11])
def test_keywords_outside_five_to_ten_are_rejected(count: int) -> None:
    """Vérifie P10-01 : le schéma de sortie structurée rejette une liste de mots-clés
    de moins de 5 ou plus de 10 éléments."""
    with pytest.raises(ValidationError):
        ImplicitMetadataProposal(keywords=[f"mot{i}" for i in range(count)])


@pytest.mark.parametrize("count", [5, 10])
def test_keywords_at_the_five_to_ten_boundary_are_accepted(count: int) -> None:
    """Vérifie P10-01 : 5 et 10 mots-clés, les deux bornes, sont acceptés."""
    proposal = ImplicitMetadataProposal(keywords=[f"mot{i}" for i in range(count)])
    assert len(proposal.keywords) == count


# --- P10-02 : sources limitées à la TDM vérifiée et au résumé général ----------------------------


def test_single_model_call_fed_only_with_verified_toc_and_book_summary() -> None:
    """Vérifie P10-02 : un seul appel au modèle est effectué, dont les variables sont la
    TDM vérifiée (`toc_outline`) et le résumé général (`book_summary`) ; aucun texte
    intégral n'est disponible ni nécessaire (aucun artefact de texte brut n'est fourni)."""
    ctx, _ports, strong = _setup(
        toc_titles=["Introduction", "La rupture consacrée"],
        book_text="Le pays traverse une crise politique majeure et durable.",
    )
    strong.script([_proposal()])

    ThematicStep().run(ctx)

    assert len(strong.calls) == 1
    call = strong.calls[0]
    assert call.prompt_name == "p10_thematic"
    user = _user(call)
    assert "Introduction" in user
    assert "La rupture consacrée" in user
    assert "Le pays traverse une crise politique majeure et durable." in user


def test_invalid_model_output_raises() -> None:
    """Vérifie P10-02 : si la réponse structurée n'est pas une `ImplicitMetadataProposal`,
    une `InvalidModelOutputError` est levée plutôt que d'être acceptée silencieusement."""
    ctx, _ports, strong = _setup()
    strong.script([NamedEntityDraft(name="pas une proposition")])

    with pytest.raises(InvalidModelOutputError):
        ThematicStep().run(ctx)


# --- P10-03 : forme d'origine des entités -------------------------------------------------------


def test_named_entity_keeps_original_form_language_and_type() -> None:
    """Vérifie P10-03 : chaque entité nommée conserve `name`, `original_form`,
    `original_language` et `type` tels que proposés par le modèle."""
    ctx, ports, strong = _setup()
    strong.script([_proposal()])

    ThematicStep().run(ctx)

    person = _result(ports).metadata.persons[0]
    assert person.name == "ألكسيس دو توكفيل"
    assert person.original_form == "Alexis de Tocqueville"
    assert person.original_language == "fra"
    assert person.type == "person"


def test_entity_without_known_original_form_keeps_it_null() -> None:
    """Vérifie P10-03 : une entité dont la forme d'origine n'est pas connue avec
    confiance garde `original_form` et `original_language` à `None`."""
    ctx, ports, strong = _setup()
    strong.script([_proposal(places=[NamedEntityDraft(name="Damas", type="place")])])

    ThematicStep().run(ctx)

    place = _result(ports).metadata.places[0]
    assert place.original_form is None
    assert place.original_language is None


# --- P10-04 : provenance `generated` et `generated_by` (GEN-17) ---------------------------------


def test_every_entry_is_labelled_generated_with_generated_by() -> None:
    """Vérifie P10-04, GEN-17 : chaque valeur produite (chaîne simple ou entité nommée)
    porte la provenance `generated` et un `generated_by` complet (provider, model,
    prompt_version)."""
    ctx, ports, strong = _setup()
    strong.script([_proposal()])

    ThematicStep().run(ctx)

    metadata = _result(ports).metadata
    all_entries: list[ImplicitEntity] = [
        entry
        for field_name in (
            "themes",
            "subjects",
            "disciplines",
            "keywords",
            "periods",
            "places",
            "persons",
            "organizations",
            "works",
        )
        for entry in getattr(metadata, field_name)
    ]
    assert all_entries, "expected at least one entry to check"
    for entry in all_entries:
        assert entry.source is Provenance.GENERATED
        assert entry.generated_by is not None
        assert entry.generated_by.provider == strong.provider
        assert entry.generated_by.model == strong.model
        assert entry.generated_by.prompt_version == "v1"


# --- P10-05, GEN-15 : édition manuelle conservée lors d'une relance -----------------------------


def _manual_entity(name: str) -> ImplicitEntity:
    return ImplicitEntity(
        name=name,
        source=Provenance.MANUAL,
        generated_by=GeneratedBy(provider="human", model="human", prompt_version="manual"),
    )


def _generated_entity(name: str) -> ImplicitEntity:
    return ImplicitEntity(
        name=name,
        source=Provenance.GENERATED,
        generated_by=GeneratedBy(provider="fake", model="fake-model", prompt_version="v0"),
    )


def test_manual_entries_survive_a_rerun_while_old_generated_entries_do_not() -> None:
    """Vérifie P10-05, GEN-15 : une entrée `manual` déjà enregistrée est conservée telle
    quelle lors d'une relance de l'étape, tandis que les anciennes entrées `generated`
    sont remplacées par les nouvelles entrées produites par le modèle."""
    existing = ImplicitMetadata(
        keywords=[_manual_entity("mot-clé édité"), _generated_entity("ancien mot-clé")],
        persons=[_manual_entity("Personne éditée")],
    )
    book = Book(
        slug=SLUG,
        sha256="a" * 64,
        original_filename="x.pdf",
        owner_id="u1",
        main_language="fra",
        metadata_implicit=existing,
    )
    ctx, ports, strong = _setup(book=book)
    strong.script([_proposal()])

    ThematicStep().run(ctx)

    metadata = _result(ports).metadata
    keyword_names = [e.name for e in metadata.keywords]
    assert "mot-clé édité" in keyword_names
    assert "ancien mot-clé" not in keyword_names
    manual_keyword = next(e for e in metadata.keywords if e.name == "mot-clé édité")
    assert manual_keyword.source is Provenance.MANUAL
    for name in ("État", "autoritarisme", "révolution", "société civile", "Syrie"):
        assert name in keyword_names

    person_names = [e.name for e in metadata.persons]
    assert "Personne éditée" in person_names
    assert "ألكسيس دو توكفيل" in person_names
    manual_person = next(e for e in metadata.persons if e.name == "Personne éditée")
    assert manual_person.source is Provenance.MANUAL

    saved_book = ports.state_store.get_book(SLUG)
    assert saved_book is not None
    assert saved_book.metadata_implicit == metadata


# --- Contrat de l'étape (STEP-01) ----------------------------------------------------------------


def test_step_identity_and_dependencies() -> None:
    """Vérifie P10-01 (contrat de l'étape) : identifiant `P10`, dépendances `P3`, `P6`, `P9`."""
    assert ThematicStep.id == "P10"
    assert ThematicStep.depends_on == ("P3", "P6", "P9")


def test_result_artifact_written_at_expected_path() -> None:
    """Vérifie P10-01 : le résultat est écrit sous `10_thematic/implicit.json`, référencé
    dans les artefacts renvoyés par l'étape."""
    ctx, ports, strong = _setup()
    strong.script([_proposal()])

    result = ThematicStep().run(ctx)

    expected_path = paths.step_file(SLUG, 1, "P10", "implicit.json")
    assert result.artifacts == [expected_path]
    assert ports.storage.exists(expected_path)
