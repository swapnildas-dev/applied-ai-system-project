"""Reliability tests for the VibeFinder 2.0 workflow."""

import logging
from pathlib import Path

import pytest

from src.recommender import Song, load_songs, recommend_songs
from src.workflow import ACCEPTABLE_CONFIDENCE, run_recommendation_workflow


DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "songs.csv"


@pytest.fixture
def catalog():
    """Load the deterministic project catalog."""
    return load_songs(str(DATA_PATH))


@pytest.fixture
def complete_profile():
    """Return a fully specified profile with a strong catalog match."""
    return {
        "favorite_genre": "pop",
        "favorite_mood": "happy",
        "target_energy": 0.88,
        "target_valence": 0.85,
        "target_danceability": 0.86,
        "target_acousticness": 0.10,
        "target_tempo": 128,
    }


def test_valid_complete_profile_returns_explained_recommendations(
    catalog, complete_profile
):
    result = run_recommendation_workflow(complete_profile, catalog, k=5)

    assert result.status == "success"
    assert result.confidence >= ACCEPTABLE_CONFIDENCE
    assert len(result.recommendations) == 5
    assert result.recommendations[0]["title"] == "Sunrise City"
    assert all(item["explanation"] for item in result.recommendations)
    assert result.evaluation["profile_completeness"] == 1.0


def test_partially_missing_profile_requests_clarification(catalog):
    profile = {"favorite_genre": "pop", "target_energy": 0.8}

    result = run_recommendation_workflow(profile, catalog)

    assert result.status == "clarification_needed"
    assert result.recommendations == []
    assert result.clarification_questions == [
        "What mood should the recommendations have?"
    ]


@pytest.mark.parametrize("bad_energy", [-0.1, 1.1, "high", True, float("inf")])
def test_invalid_numeric_values_are_rejected(catalog, complete_profile, bad_energy):
    profile = dict(complete_profile, target_energy=bad_energy)

    result = run_recommendation_workflow(profile, catalog)

    assert result.status == "invalid_input"
    assert result.recommendations == []
    assert "target_energy" in result.message


def test_malformed_profile_is_safely_rejected(catalog):
    result = run_recommendation_workflow(["pop", "happy"], catalog)

    assert result.status == "invalid_input"
    assert result.confidence == 0.0
    assert "dictionary" in result.message


def test_empty_song_data_stops_safely(complete_profile):
    result = run_recommendation_workflow(complete_profile, [])

    assert result.status == "no_data"
    assert result.recommendations == []
    assert "No valid song data" in result.message


def test_song_dataclasses_remain_compatible(complete_profile):
    song = Song(**load_songs(str(DATA_PATH))[0])

    result = run_recommendation_workflow(complete_profile, [song], k=1)

    assert result.recommendations[0]["title"] == "Sunrise City"


def test_malformed_catalog_rows_are_skipped(catalog, complete_profile):
    malformed = dict(catalog[0])
    malformed.pop("title")

    result = run_recommendation_workflow(
        complete_profile, [malformed, catalog[1]], k=2
    )

    assert len(result.recommendations) == 1
    assert result.recommendations[0]["title"] == "Midnight Coding"
    assert any("missing fields: title" in warning for warning in result.warnings)


def test_missing_optional_preferences_use_defaults_with_lower_confidence(catalog):
    profile = {
        "favorite_genre": "pop",
        "favorite_mood": "happy",
        "target_energy": 0.8,
    }

    result = run_recommendation_workflow(profile, catalog)

    assert result.status == "warning"
    assert result.recommendations
    assert result.evaluation["profile_completeness"] == pytest.approx(3 / 7, 0.001)
    assert any("neutral defaults" in warning for warning in result.warnings)


@pytest.mark.parametrize("bad_k", [0, -1, 1.5, True])
def test_invalid_k_values_are_rejected(catalog, complete_profile, bad_k):
    result = run_recommendation_workflow(complete_profile, catalog, k=bad_k)

    assert result.status == "invalid_input"
    assert result.recommendations == []
    assert result.confidence == 0.0
    assert result.message == "k must be a positive integer."


def test_k_larger_than_catalog_is_clamped(catalog, complete_profile):
    result = run_recommendation_workflow(complete_profile, catalog, k=100)

    assert len(result.recommendations) == len(catalog)
    assert any("Requested 100" in warning for warning in result.warnings)


def test_duplicate_songs_are_removed(catalog, complete_profile):
    duplicate = dict(catalog[0], id=999)

    result = run_recommendation_workflow(
        complete_profile, [catalog[0], duplicate, catalog[1]], k=5
    )
    identities = [(item["title"], item["artist"]) for item in result.recommendations]

    assert len(identities) == 2
    assert len(identities) == len(set(identities))
    assert any("duplicate song" in warning.lower() for warning in result.warnings)


def test_confidence_uses_multiple_quality_factors(catalog, complete_profile):
    strong = run_recommendation_workflow(complete_profile, catalog)
    unsupported_profile = dict(
        complete_profile, favorite_genre="metal", favorite_mood="angry"
    )
    weak = run_recommendation_workflow(unsupported_profile, catalog)

    expected_factors = {
        "profile_completeness",
        "top_match_strength",
        "score_separation",
        "consistency",
        "diversity",
        "confidence",
    }
    assert expected_factors <= strong.evaluation.keys()
    assert strong.confidence == strong.evaluation["confidence"]
    assert 0.0 <= weak.confidence < strong.confidence <= 1.0


def test_low_confidence_results_return_a_warning(catalog, complete_profile):
    profile = dict(complete_profile, favorite_genre="metal", favorite_mood="angry")

    result = run_recommendation_workflow(profile, catalog)

    assert result.status == "warning"
    assert result.recommendations
    assert result.confidence < ACCEPTABLE_CONFIDENCE
    assert any("below" in warning for warning in result.warnings)


def test_diversity_guardrail_detects_repetition_and_improves_it(catalog):
    profile = {
        "favorite_genre": "lofi",
        "favorite_mood": "chill",
        "target_energy": 0.40,
        "target_valence": 0.60,
        "target_danceability": 0.60,
        "target_acousticness": 0.80,
        "target_tempo": 80,
    }

    result = run_recommendation_workflow(profile, catalog, k=5)
    initial = result.evaluation["initial_evaluation"]

    assert "genre" in initial["repetitive_dimensions"]
    assert result.evaluation["diversity"] > initial["diversity"]


def test_revision_is_limited_to_one_deterministic_attempt(catalog):
    profile = {
        "favorite_genre": "lofi",
        "favorite_mood": "chill",
        "target_energy": 0.40,
        "target_valence": 0.60,
        "target_danceability": 0.60,
        "target_acousticness": 0.80,
        "target_tempo": 80,
    }
    original_titles = [
        song["title"] for song, _, _ in recommend_songs(profile, catalog, k=5)
    ]

    result = run_recommendation_workflow(profile, catalog, k=5)
    revised_titles = [item["title"] for item in result.recommendations]

    assert result.revision_performed is True
    assert result.evaluation["revision_attempts"] == 1
    assert revised_titles != original_titles


def test_workflow_output_is_reproducible(catalog, complete_profile):
    first = run_recommendation_workflow(complete_profile, catalog, k=5)
    second = run_recommendation_workflow(complete_profile, catalog, k=5)

    assert first.to_dict() == second.to_dict()


def test_original_weighted_ranking_is_preserved_when_no_revision_is_needed(
    catalog, complete_profile
):
    original = recommend_songs(complete_profile, catalog, k=5)
    result = run_recommendation_workflow(complete_profile, catalog, k=5)

    assert result.revision_performed is False
    assert [item["id"] for item in result.recommendations] == [
        song["id"] for song, _, _ in original
    ]
    assert [item["score"] for item in result.recommendations] == [
        round(score, 4) for _, score, _ in original
    ]


def test_major_workflow_decisions_are_logged(catalog, complete_profile, caplog):
    with caplog.at_level(logging.INFO, logger="src.workflow"):
        run_recommendation_workflow(complete_profile, catalog, k=5)

    messages = [record.getMessage() for record in caplog.records]
    assert any("Preference profile validated" in message for message in messages)
    assert any("Workflow decision" in message for message in messages)
