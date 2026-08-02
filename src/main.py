"""Command-line demonstration of the complete VibeFinder 2.0 workflow."""

import logging
from pathlib import Path

from src.recommender import load_songs
from src.workflow import WorkflowResult, run_recommendation_workflow


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def display_result(profile_name: str, result: WorkflowResult) -> None:
    """Print one workflow result in a compact, readable format."""
    print(f"\n{'=' * 72}")
    print(f"Profile: {profile_name}")
    print(f"Status: {result.status}")
    print(f"Confidence: {result.confidence:.2f}")
    print(f"Message: {result.message}")

    if result.clarification_questions:
        print("Clarification questions:")
        for question in result.clarification_questions:
            print(f"  - {question}")

    if result.warnings:
        print("Warnings:")
        for warning in result.warnings:
            print(f"  - {warning}")

    if result.recommendations:
        print("Recommendations:")
        for recommendation in result.recommendations:
            print(
                f"  {recommendation['rank']}. {recommendation['title']} by "
                f"{recommendation['artist']} (score {recommendation['score']:.4f})"
            )
            print(f"     Why: {recommendation['explanation']}")

    print(f"Revision performed: {result.revision_performed}")


def main() -> None:
    """Run high-confidence, incomplete, and guardrail example profiles."""
    logging.basicConfig(
        level=logging.WARNING,
        format="WORKFLOW %(levelname)s: %(message)s",
    )
    songs = load_songs(str(PROJECT_ROOT / "data" / "songs.csv"))
    print(f"VibeFinder 2.0 loaded {len(songs)} songs.")

    profiles = {
        "Normal High-Confidence Profile": {
            "favorite_genre": "pop",
            "favorite_mood": "happy",
            "target_energy": 0.88,
            "target_valence": 0.85,
            "target_danceability": 0.86,
            "target_acousticness": 0.10,
            "target_tempo": 128,
        },
        "Incomplete Profile": {
            "favorite_genre": "ambient",
            "target_energy": 0.30,
        },
        "Diversity Guardrail Profile": {
            "favorite_genre": "lofi",
            "favorite_mood": "chill",
            "target_energy": 0.40,
            "target_valence": 0.60,
            "target_danceability": 0.60,
            "target_acousticness": 0.80,
            "target_tempo": 80,
        },
    }

    for profile_name, user_prefs in profiles.items():
        result = run_recommendation_workflow(user_prefs, songs, k=5)
        display_result(profile_name, result)


if __name__ == "__main__":
    main()
