"""Tests de `benchmarks.summaries.extractive` : découpage en phrases et base extractive
par TextRank simple, utilisée comme repère de couverture par le juge (QA-09)."""

from __future__ import annotations

from benchmarks.summaries.extractive import (
    DEFAULT_SENTENCE_COUNT,
    extractive_summary,
    split_sentences,
)


def test_split_sentences_splits_on_terminal_punctuation_followed_by_space() -> None:
    """Vérifie QA-09 : les phrases sont découpées après `.`, `!` ou `?` suivi d'un espace."""
    text = "Le chat dort. Le chien court! Pleut-il? Oui."
    assert split_sentences(text) == [
        "Le chat dort.",
        "Le chien court!",
        "Pleut-il?",
        "Oui.",
    ]


def test_split_sentences_splits_on_arabic_terminal_punctuation() -> None:
    """Vérifie QA-09 : le découpage reconnaît aussi les signes de ponctuation finale
    arabes (`؟`, `۔`), le corpus visant français, anglais et arabe."""
    text = "هل أنت بخير؟ أنا بخير۔"
    sentences = split_sentences(text)
    assert sentences == ["هل أنت بخير؟", "أنا بخير۔"]


def test_split_sentences_allows_terminal_punctuation_at_end_of_text() -> None:
    """Vérifie QA-09 : une phrase finale sans espace suivant la ponctuation est tout
    de même reconnue (fin de texte)."""
    assert split_sentences("Une seule phrase.") == ["Une seule phrase."]


def test_split_sentences_strips_whitespace_and_drops_empty_sentences() -> None:
    """Vérifie QA-09 : chaque phrase renvoyée est débarrassée des espaces de bord, et
    les phrases vides (ponctuation répétée, espaces multiples) sont exclues."""
    text = "Première phrase.   Deuxième phrase!  ...  "
    sentences = split_sentences(text)
    assert all(s == s.strip() and s for s in sentences)
    assert "Première phrase." in sentences
    assert "Deuxième phrase!" in sentences


def test_split_sentences_on_empty_text_returns_empty_list() -> None:
    """Vérifie QA-09 : un texte vide ne produit aucune phrase, sans erreur."""
    assert split_sentences("") == []


def test_default_sentence_count_constant() -> None:
    """Vérifie QA-09 : la taille par défaut de la base extractive est fixée à 3 phrases."""
    assert DEFAULT_SENTENCE_COUNT == 3


def test_extractive_summary_returns_everything_when_text_has_fewer_sentences_than_requested() -> (
    None
):
    """Vérifie QA-09 : un texte de longueur inférieure ou égale au nombre de phrases
    demandé est renvoyé en entier (toutes les phrases jointes par un espace), sans
    filtrage ni erreur — borne basse de la règle de sélection."""
    text = "Une phrase. Une autre phrase."
    assert extractive_summary(text, sentence_count=3) == "Une phrase. Une autre phrase."


def test_extractive_summary_returns_everything_when_sentence_count_equals_total() -> None:
    """Vérifie QA-09 : à la borne exacte (autant de phrases que demandé), le texte
    entier est renvoyé sans sélection TextRank."""
    text = "Un. Deux. Trois."
    assert extractive_summary(text, sentence_count=3) == "Un. Deux. Trois."


def test_extractive_summary_uses_default_sentence_count_of_three() -> None:
    """Vérifie QA-09 : sans argument, `sentence_count` vaut `DEFAULT_SENTENCE_COUNT` (3)."""
    text = " ".join(f"Phrase numéro {i} avec du contenu distinct." for i in range(10))
    default_result = extractive_summary(text)
    explicit_result = extractive_summary(text, sentence_count=DEFAULT_SENTENCE_COUNT)
    assert default_result == explicit_result


def test_extractive_summary_selects_requested_count_and_keeps_original_order() -> None:
    """Vérifie QA-09 : au-delà de la borne, le résumé extractif garde exactement
    `sentence_count` phrases parmi celles du texte d'origine, apparaissant dans le
    résumé dans le même ordre relatif que dans le texte d'origine (et non par score
    décroissant de TextRank)."""
    text = (
        "Le roi gouverne le royaume avec sagesse. "
        "Le chat dort paisiblement sur le tapis. "
        "Le royaume prospère sous le règne du roi sage. "
        "Le chien aboie dans la cour voisine. "
        "Le roi et le royaume traversent une crise economique grave."
    )
    all_sentences = split_sentences(text)
    sentence_count = 2
    summary = extractive_summary(text, sentence_count=sentence_count)

    chosen_indices = [i for i, sentence in enumerate(all_sentences) if sentence in summary]
    assert len(chosen_indices) == sentence_count
    assert chosen_indices == sorted(chosen_indices)
    assert [summary.index(all_sentences[i]) for i in chosen_indices] == sorted(
        summary.index(all_sentences[i]) for i in chosen_indices
    )


def test_extractive_summary_is_deterministic() -> None:
    """Vérifie QA-09 : pour un texte et un `sentence_count` donnés, le résultat est
    toujours identique (pas d'aléatoire dans la sélection TextRank)."""
    text = (
        "Premier fait important sur le sujet. "
        "Deuxième fait secondaire sans lien direct. "
        "Troisième fait qui rappelle le premier sujet. "
        "Quatrième fait totalement différent et isolé."
    )
    first = extractive_summary(text, sentence_count=2)
    second = extractive_summary(text, sentence_count=2)
    assert first == second
