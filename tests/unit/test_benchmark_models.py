"""Tests for the word embedding comparison benchmark."""

import numpy as np
import pytest
from gensim.models import KeyedVectors

from benchmark_models import WordPair, compare, evaluate_model, load_pairs


def test_load_pairs_filters_phrases_and_rejects_bad_scores(tmp_path):
    dataset = tmp_path / "pairs.csv"
    dataset.write_text(
        "#id;word1;word2;score;\n"
        "1;Chat;chien;8.5;\n"
        "2;maison de fous;asile;9;\n"
        "3;chat;chat;10;\n",
        encoding="utf-8",
    )
    assert load_pairs(dataset) == [WordPair("chat", "chien", 8.5)]
    dataset.write_text("1;chat;chien;nan;\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Non-finite"):
        load_pairs(dataset)


def test_compare_uses_only_common_pairs_and_reports_missing_words():
    pairs = [
        WordPair("chat", "chien", 8),
        WordPair("chat", "maison", 2),
        WordPair("chat", "arbre", 1),
    ]
    results = [
        {"path": "a", "predictions": {"test": [0.8, 0.1, None]}},
        {"path": "b", "predictions": {"test": [0.1, 0.8, 0.2]}},
    ]
    report = compare({"test": pairs}, results)["datasets"]["test"]
    assert report["common_pairs"] == 2
    assert report["models"][0]["available_pairs"] == 2
    assert report["models"][1]["available_pairs"] == 3
    assert report["models"][0]["spearman_common"] == pytest.approx(1.0)
    assert report["models"][1]["spearman_common"] == pytest.approx(-1.0)
    assert report["models"][0]["ordering_accuracy"] == 1
    assert report["models"][1]["ordering_accuracy"] == 0


def test_compare_reports_undefined_metrics_without_common_pairs():
    pairs = [WordPair("chat", "chien", 8)]
    results = [
        {"path": "a", "predictions": {"test": [None]}},
        {"path": "b", "predictions": {"test": [0.8]}},
    ]
    report = compare({"test": pairs}, results)["datasets"]["test"]
    assert report["common_pairs"] == 0
    assert report["models"][0]["spearman_common"] is None
    assert report["models"][1]["ordering_accuracy"] is None


def test_evaluate_model_loads_real_word2vec_and_checks_game_vocabulary(tmp_path):
    model = KeyedVectors(vector_size=2)
    model.add_vectors(
        ["chat", "chien", "maison"],
        np.array([[1, 0], [0.8, 0.2], [0, 1]], dtype=np.float32),
    )
    path = tmp_path / "model.bin"
    model.save_word2vec_format(str(path), binary=True)
    pairs = [WordPair("chat", "chien", 8), WordPair("chat", "absent", 1)]
    result = evaluate_model(path, {"test": pairs}, {"easy": ["chat", "absent"]})
    assert result["coverage"]["easy"] == {"known": 1, "total": 2}
    assert result["predictions"]["test"][0] is not None
    assert result["predictions"]["test"][1] is None
    assert result["timed_pairs"] == [["chat", "chien"]]
    assert result["score_median_seconds"] is not None
