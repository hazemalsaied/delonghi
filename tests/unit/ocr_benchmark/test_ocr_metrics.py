"""Tests de `benchmarks.ocr.metrics` : CER et WER sur des exemples connus (QA-08)."""

from __future__ import annotations

from benchmarks.ocr.metrics import cer, wer


def test_cer_and_wer_are_zero_for_identical_text() -> None:
    """Vérifie QA-08 : un texte identique à la référence donne CER et WER nuls."""
    assert cer("hello world", "hello world") == 0.0
    assert wer("hello world", "hello world") == 0.0


def test_cer_counts_a_single_character_substitution() -> None:
    """Vérifie QA-08 : une seule substitution de caractère donne CER = 1 / len(référence)."""
    assert cer("hello world", "hallo world") == 1 / len("hello world")


def test_wer_counts_a_single_word_substitution() -> None:
    """Vérifie QA-08 : une seule substitution de mot donne WER = 1 / nombre de mots."""
    assert wer("hello world foo", "hello mundo foo") == 1 / 3


def test_metrics_are_tolerant_to_case_after_normalization() -> None:
    """Vérifie QA-08 : la casse ne compte pas, la comparaison se fait après
    normalisation (NFR-ML-02)."""
    assert cer("Hello World", "hello world") == 0.0
    assert wer("Hello World", "hello world") == 0.0


def test_metrics_are_tolerant_to_arabic_diacritics_and_letter_variants() -> None:
    """Vérifie QA-08 : les diacritiques arabes et les variantes de alif/ya ne comptent
    pas, la comparaison se fait après normalisation (unification أ/إ/آ/ٱ → ا, NFR-ML-02)."""
    assert cer("السلام عليكم", "السّلام عليكم") == 0.0  # diacritic on the hypothesis
    assert cer("أحمد", "احمد") == 0.0  # alif variant


def test_empty_reference_with_a_non_empty_hypothesis_is_a_full_error() -> None:
    """Vérifie QA-08 : une référence vide avec une hypothèse non vide donne un taux
    d'erreur de 1 (tout est en trop), pas une division par zéro."""
    assert cer("", "abc") == 1.0
    assert wer("", "abc") == 1.0


def test_two_empty_strings_have_no_error() -> None:
    """Vérifie QA-08 : deux chaînes vides n'ont aucune erreur."""
    assert cer("", "") == 0.0
    assert wer("", "") == 0.0
