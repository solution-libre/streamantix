"""Compare Word2Vec models using French word-pair datasets and game vocabulary."""

from __future__ import annotations

import argparse
import csv
import json
import math
import pathlib
import statistics
import time
from collections import defaultdict
from dataclasses import dataclass
from itertools import combinations

from scipy.stats import spearmanr

from game.engine import SemanticEngine
from game.word_utils import load_word_list

TIMING_PAIRS = (
    ("chat", "chien"),
    ("soleil", "lune"),
    ("voiture", "train"),
    ("maison", "jardin"),
    ("pain", "fromage"),
)


@dataclass(frozen=True)
class WordPair:
    """A translated word pair and its original human relatedness score."""

    first: str
    second: str
    score: float


def load_pairs(path: pathlib.Path) -> list[WordPair]:
    """Load single-word pairs from the translated Indra benchmark format."""
    pairs = []
    with path.open(encoding="utf-8", newline="") as stream:
        for row in csv.reader(stream, delimiter=";"):
            if not row or row[0].startswith("#"):
                continue
            if len(row) < 4:
                raise ValueError(f"Invalid dataset row in {path}: {row}")
            first, second = row[1].strip().lower(), row[2].strip().lower()
            if first.isalpha() and second.isalpha() and first != second:
                score = float(row[3])
                if not math.isfinite(score):
                    raise ValueError(f"Non-finite score in {path}: {row}")
                pairs.append(WordPair(first, second, score))
    if not pairs:
        raise ValueError(f"No valid single-word pairs in {path}")
    return pairs


def correlation(pairs: list[WordPair], predictions: list[float | None]) -> float | None:
    """Return Spearman correlation for available predictions, or None if undefined."""
    available = [
        (pair.score, predicted)
        for pair, predicted in zip(pairs, predictions, strict=True)
        if predicted is not None
    ]
    if len(available) < 2:
        return None
    expected, actual = zip(*available)
    if len(set(expected)) < 2 or len(set(actual)) < 2:
        return None
    return float(spearmanr(expected, actual).statistic)


def ordering_accuracy(
    pairs: list[WordPair], predictions: list[float | None]
) -> tuple[int, int]:
    """Count correct distinct-score comparisons among guesses sharing a target."""
    targets: dict[str, list[tuple[str, float, float]]] = defaultdict(list)
    for pair, prediction in zip(pairs, predictions, strict=True):
        if prediction is not None:
            targets[pair.first].append((pair.second, pair.score, prediction))
            targets[pair.second].append((pair.first, pair.score, prediction))
    correct = total = 0
    for guesses in targets.values():
        for first, second in combinations(guesses, 2):
            if first[0] == second[0] or first[1] == second[1]:
                continue
            total += 1
            if (first[1] - second[1]) * (first[2] - second[2]) > 0:
                correct += 1
    return correct, total


def evaluate_model(
    model_path: pathlib.Path,
    datasets: dict[str, list[WordPair]],
    word_lists: dict[str, list[str]],
) -> dict:
    """Load a model and collect its coverage, predictions and gameplay timing."""
    engine = SemanticEngine(model_path)
    start = time.perf_counter()
    engine.load()
    load_seconds = time.perf_counter() - start
    predictions = {
        name: [engine.similarity(pair.first, pair.second) for pair in pairs]
        for name, pairs in datasets.items()
    }
    coverage = {
        name: {
            "known": sum(engine.is_in_vocab(word) for word in words),
            "total": len(words),
        }
        for name, words in word_lists.items()
    }
    timings = []
    timed_pairs = []
    for first, second in TIMING_PAIRS:
        if engine.is_in_vocab(first) and engine.is_in_vocab(second):
            start = time.perf_counter()
            engine.score_guess(first, second)
            timings.append(time.perf_counter() - start)
            timed_pairs.append([first, second])
    return {
        "path": str(model_path),
        "file_bytes": model_path.stat().st_size,
        "load_seconds": load_seconds,
        "score_median_seconds": statistics.median(timings) if timings else None,
        "timed_pairs": timed_pairs,
        "coverage": coverage,
        "predictions": predictions,
    }


def compare(
    datasets: dict[str, list[WordPair]], results: list[dict]
) -> dict:
    """Compare quality using identical pairs for both models."""
    report: dict = {"models": [], "datasets": {}}
    for result in results:
        report["models"].append({k: v for k, v in result.items() if k != "predictions"})
    for name, pairs in datasets.items():
        common = [
            index
            for index in range(len(pairs))
            if all(result["predictions"][name][index] is not None for result in results)
        ]
        common_pairs = [pairs[index] for index in common]
        model_metrics = []
        for result in results:
            predictions = result["predictions"][name]
            common_predictions = [predictions[index] for index in common]
            correct, total = ordering_accuracy(common_pairs, common_predictions)
            model_metrics.append({
                "available_pairs": sum(value is not None for value in predictions),
                "spearman_common": correlation(common_pairs, common_predictions),
                "ordering_correct": correct,
                "ordering_total": total,
                "ordering_accuracy": correct / total if total else None,
            })
        report["datasets"][name] = {
            "eligible_pairs": len(pairs),
            "common_pairs": len(common),
            "models": model_metrics,
        }
    return report


def main() -> None:
    """Run the benchmark and print a JSON report."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", nargs=2, required=True, type=pathlib.Path)
    parser.add_argument("--ws353", required=True, type=pathlib.Path)
    parser.add_argument("--simlex", required=True, type=pathlib.Path)
    args = parser.parse_args()
    datasets = {"ws353": load_pairs(args.ws353), "simlex": load_pairs(args.simlex)}
    word_lists = {
        name: load_word_list(pathlib.Path("data") / f"interest_words_{name}.txt")
        for name in ("f", "m", "d")
    }
    results = [evaluate_model(path, datasets, word_lists) for path in args.models]
    print(json.dumps(compare(datasets, results), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
