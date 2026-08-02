"""Agentic recommendation workflow for VibeFinder 2.0."""

import logging
from collections import Counter
from dataclasses import asdict, dataclass, field, is_dataclass
from math import isfinite
from numbers import Real
from typing import Any, Dict, List, Sequence, Tuple

from src.recommender import recommend_songs


LOGGER = logging.getLogger(__name__)

REQUIRED_PROFILE_FIELDS = (
    "favorite_genre",
    "favorite_mood",
    "target_energy",
)
OPTIONAL_PROFILE_DEFAULTS = {
    "target_valence": 0.5,
    "target_danceability": 0.5,
    "target_acousticness": 0.5,
    "target_tempo": 100.0,
}
PROFILE_FIELDS = REQUIRED_PROFILE_FIELDS + tuple(OPTIONAL_PROFILE_DEFAULTS)
NUMERIC_RANGES = {
    "target_energy": (0.0, 1.0),
    "target_valence": (0.0, 1.0),
    "target_danceability": (0.0, 1.0),
    "target_acousticness": (0.0, 1.0),
    "target_tempo": (40.0, 220.0),
}
SONG_REQUIRED_FIELDS = {
    "id",
    "title",
    "artist",
    "genre",
    "mood",
    "energy",
    "tempo_bpm",
    "valence",
    "danceability",
    "acousticness",
}
ACCEPTABLE_CONFIDENCE = 0.72

ScoredSong = Tuple[Dict[str, Any], float, List[str]]


@dataclass
class ProfileValidation:
    """Normalized profile and validation findings."""

    normalized_profile: Dict[str, Any] = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)
    missing_required: List[str] = field(default_factory=list)
    missing_optional: List[str] = field(default_factory=list)
    completeness: float = 0.0

    @property
    def is_valid(self) -> bool:
        """Return whether the profile contains no malformed values."""
        return not self.errors


@dataclass
class ProfileAnalysis:
    """Catalog-aware assessment of a valid preference profile."""

    completeness: float
    issues: List[str] = field(default_factory=list)
    conflicting: bool = False
    supported_genre: bool = True
    supported_mood: bool = True


@dataclass
class WorkflowResult:
    """Structured final decision returned by the recommendation workflow."""

    status: str
    recommendations: List[Dict[str, Any]] = field(default_factory=list)
    confidence: float = 0.0
    message: str = ""
    clarification_questions: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    revision_performed: bool = False
    evaluation: Dict[str, Any] = field(default_factory=dict)
    decision_summary: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """Return a serialization-friendly representation of the result."""
        return asdict(self)


def _record(summary: List[str], level: int, message: str) -> None:
    """Log and retain one important workflow decision."""
    LOGGER.log(level, message)
    summary.append(message)


def _is_number(value: Any) -> bool:
    """Return whether a value is a finite real number, excluding booleans."""
    return isinstance(value, Real) and not isinstance(value, bool) and isfinite(value)


def validate_profile(profile: Any) -> ProfileValidation:
    """Validate and normalize a user profile without raising on bad input."""
    if not isinstance(profile, dict):
        return ProfileValidation(
            errors=["User preferences must be provided as a dictionary."]
        )

    validation = ProfileValidation()
    supplied_valid_fields = 0

    for field_name in ("favorite_genre", "favorite_mood"):
        if field_name not in profile or profile[field_name] is None:
            validation.missing_required.append(field_name)
        elif (
            not isinstance(profile[field_name], str) or not profile[field_name].strip()
        ):
            validation.errors.append(f"{field_name} must be a non-empty string.")
        else:
            validation.normalized_profile[field_name] = (
                profile[field_name].strip().lower()
            )
            supplied_valid_fields += 1

    for field_name, (minimum, maximum) in NUMERIC_RANGES.items():
        is_required = field_name in REQUIRED_PROFILE_FIELDS
        if field_name not in profile or profile[field_name] is None:
            if is_required:
                validation.missing_required.append(field_name)
            else:
                validation.missing_optional.append(field_name)
                validation.normalized_profile[field_name] = OPTIONAL_PROFILE_DEFAULTS[
                    field_name
                ]
            continue

        value = profile[field_name]
        if not _is_number(value):
            validation.errors.append(f"{field_name} must be a finite number.")
        elif not minimum <= float(value) <= maximum:
            validation.errors.append(
                f"{field_name} must be between {minimum:g} and {maximum:g}."
            )
        else:
            validation.normalized_profile[field_name] = float(value)
            supplied_valid_fields += 1

    validation.completeness = round(supplied_valid_fields / len(PROFILE_FIELDS), 4)
    return validation


def _clarification_questions(missing_fields: Sequence[str]) -> List[str]:
    """Create focused questions for missing required preferences."""
    prompts = {
        "favorite_genre": "What genre would you most like to hear?",
        "favorite_mood": "What mood should the recommendations have?",
        "target_energy": "What energy level do you want, from 0 to 1?",
    }
    return [prompts[field_name] for field_name in missing_fields]


def _normalize_song(song: Any) -> Tuple[Dict[str, Any], str]:
    """Return a safe song dictionary or an explanation of why it is invalid."""
    if is_dataclass(song) and not isinstance(song, type):
        song = asdict(song)
    if not isinstance(song, dict):
        return {}, "song entry is not a dictionary"

    missing = SONG_REQUIRED_FIELDS - set(song)
    if missing:
        return {}, f"song is missing fields: {', '.join(sorted(missing))}"

    normalized = dict(song)
    if isinstance(song["id"], bool) or not isinstance(song["id"], int):
        return {}, "song id must be an integer"

    for field_name in ("title", "artist", "genre", "mood"):
        if not isinstance(song[field_name], str) or not song[field_name].strip():
            return {}, f"song {field_name} must be a non-empty string"
        normalized[field_name] = song[field_name].strip()

    for field_name in ("energy", "valence", "danceability", "acousticness"):
        value = song[field_name]
        if not _is_number(value) or not 0.0 <= float(value) <= 1.0:
            return {}, f"song {field_name} must be between 0 and 1"
        normalized[field_name] = float(value)

    tempo = song["tempo_bpm"]
    if not _is_number(tempo) or float(tempo) <= 0:
        return {}, "song tempo_bpm must be a positive number"
    normalized["tempo_bpm"] = float(tempo)
    return normalized, ""


def validate_song_catalog(songs: Any) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Filter malformed and duplicate songs so scoring cannot crash."""
    if not isinstance(songs, (list, tuple)):
        return [], ["Song data must be provided as a list or tuple."]

    valid_songs: List[Dict[str, Any]] = []
    warnings: List[str] = []
    seen_ids = set()
    seen_tracks = set()

    for index, song in enumerate(songs):
        normalized, error = _normalize_song(song)
        if error:
            warnings.append(f"Skipped catalog row {index + 1}: {error}.")
            continue

        track_key = (
            normalized["title"].casefold(),
            normalized["artist"].casefold(),
        )
        if normalized["id"] in seen_ids or track_key in seen_tracks:
            warnings.append(
                f"Skipped duplicate song: {normalized['title']} by "
                f"{normalized['artist']}."
            )
            continue

        seen_ids.add(normalized["id"])
        seen_tracks.add(track_key)
        valid_songs.append(normalized)

    return valid_songs, warnings


def analyze_profile(
    profile: Dict[str, Any],
    songs: Sequence[Dict[str, Any]],
    completeness: float,
) -> ProfileAnalysis:
    """Identify unsupported or internally conflicting catalog preferences."""
    genres = {str(song["genre"]).strip().casefold() for song in songs}
    moods = {str(song["mood"]).strip().casefold() for song in songs}
    genre = str(profile["favorite_genre"]).casefold()
    mood = str(profile["favorite_mood"]).casefold()
    supported_genre = genre in genres
    supported_mood = mood in moods
    issues: List[str] = []

    if not supported_genre:
        issues.append(f"The catalog does not contain the requested genre '{genre}'.")
    if not supported_mood:
        issues.append(f"The catalog does not contain the requested mood '{mood}'.")

    exact_category_match = any(
        str(song["genre"]).strip().casefold() == genre
        and str(song["mood"]).strip().casefold() == mood
        for song in songs
    )
    conflicting = supported_genre and supported_mood and not exact_category_match
    if conflicting:
        issues.append(
            "The requested genre and mood are available separately but not "
            "together in this catalog."
        )

    return ProfileAnalysis(
        completeness=completeness,
        issues=issues,
        conflicting=conflicting,
        supported_genre=supported_genre,
        supported_mood=supported_mood,
    )


def generate_candidate_recommendations(
    profile: Dict[str, Any], songs: List[Dict[str, Any]]
) -> List[ScoredSong]:
    """Run the original weighted scorer for every safe, unique song."""
    return recommend_songs(profile, songs, k=len(songs))


def _dominant_ratio(recommendations: Sequence[ScoredSong], field_name: str) -> float:
    """Return the share occupied by the most common value for a field."""
    if not recommendations:
        return 0.0
    values = [str(item[0][field_name]).strip().casefold() for item in recommendations]
    return max(Counter(values).values()) / len(values)


def evaluate_recommendations(
    recommendations: Sequence[ScoredSong],
    profile: Dict[str, Any],
    analysis: ProfileAnalysis,
) -> Dict[str, Any]:
    """Measure match quality, separation, consistency, diversity, and confidence."""
    if not recommendations:
        return {
            "profile_completeness": analysis.completeness,
            "top_match_strength": 0.0,
            "score_separation": 0.0,
            "consistency": 0.0,
            "diversity": 0.0,
            "confidence": 0.0,
            "dominant_ratios": {},
            "repetitive_dimensions": [],
        }

    scores = [score for _, score, _ in recommendations]
    top_match_strength = sum(scores) / len(scores)
    if len(scores) == 1:
        score_separation = 1.0
    else:
        score_separation = min(1.0, max(0.0, (scores[0] - scores[-1]) / 0.35))

    genre = str(profile["favorite_genre"]).casefold()
    mood = str(profile["favorite_mood"]).casefold()
    category_alignment = []
    for song, _, _ in recommendations:
        genre_match = str(song["genre"]).strip().casefold() == genre
        mood_match = str(song["mood"]).strip().casefold() == mood
        category_alignment.append((int(genre_match) + int(mood_match)) / 2)
    consistency = sum(category_alignment) / len(category_alignment)

    dominant_ratios = {
        field_name: _dominant_ratio(recommendations, field_name)
        for field_name in ("genre", "mood", "artist")
    }
    unique_ratios = {
        field_name: len(
            {str(item[0][field_name]).strip().casefold() for item in recommendations}
        )
        / len(recommendations)
        for field_name in ("genre", "mood", "artist")
    }
    diversity = sum(unique_ratios.values()) / len(unique_ratios)
    repetitive_dimensions = [
        field_name
        for field_name, ratio in dominant_ratios.items()
        if len(recommendations) >= 3 and ratio > 0.5
    ]

    confidence = (
        0.25 * analysis.completeness
        + 0.35 * top_match_strength
        + 0.15 * score_separation
        + 0.15 * consistency
        + 0.10 * diversity
    )
    if analysis.conflicting:
        confidence -= 0.08
    if not analysis.supported_genre:
        confidence -= 0.08
    if not analysis.supported_mood:
        confidence -= 0.08
    confidence = min(1.0, max(0.0, confidence))

    return {
        "profile_completeness": round(analysis.completeness, 4),
        "top_match_strength": round(top_match_strength, 4),
        "score_separation": round(score_separation, 4),
        "consistency": round(consistency, 4),
        "diversity": round(diversity, 4),
        "confidence": round(confidence, 4),
        "dominant_ratios": {
            key: round(value, 4) for key, value in dominant_ratios.items()
        },
        "repetitive_dimensions": repetitive_dimensions,
    }


def apply_guardrails(
    recommendations: Sequence[ScoredSong], evaluation: Dict[str, Any]
) -> List[str]:
    """Return actionable output-quality guardrail warnings."""
    warnings: List[str] = []
    identities = [
        (item[0]["title"].casefold(), item[0]["artist"].casefold())
        for item in recommendations
    ]
    if len(identities) != len(set(identities)):
        warnings.append("Duplicate songs were detected in the recommendations.")

    repetitive = evaluation.get("repetitive_dimensions", [])
    if repetitive:
        warnings.append(
            "Recommendations are overly repetitive by " + ", ".join(repetitive) + "."
        )
    return warnings


def _diversified_rerank(candidates: Sequence[ScoredSong], k: int) -> List[ScoredSong]:
    """Greedily rerank once with stable penalties for repeated attributes."""
    if not candidates or k <= 0:
        return []

    selected = [candidates[0]]
    remaining = list(candidates[1:])
    penalties = {"genre": 0.18, "mood": 0.10, "artist": 0.15}

    while remaining and len(selected) < k:
        counts = {
            field_name: Counter(
                str(item[0][field_name]).strip().casefold() for item in selected
            )
            for field_name in penalties
        }

        def adjusted_score(item: ScoredSong) -> float:
            song, base_score, _ = item
            repetition_penalty = sum(
                penalty * counts[field_name][str(song[field_name]).strip().casefold()]
                for field_name, penalty in penalties.items()
            )
            return base_score - repetition_penalty

        best_index = max(
            range(len(remaining)),
            key=lambda index: (adjusted_score(remaining[index]), -index),
        )
        selected.append(remaining.pop(best_index))

    return selected


def _format_recommendations(
    recommendations: Sequence[ScoredSong],
) -> List[Dict[str, Any]]:
    """Format ranked songs with scores and human-readable explanations."""
    formatted = []
    for rank, (song, score, reasons) in enumerate(recommendations, start=1):
        formatted.append(
            {
                "rank": rank,
                "id": song["id"],
                "title": song["title"],
                "artist": song["artist"],
                "genre": song["genre"],
                "mood": song["mood"],
                "score": round(score, 4),
                "explanation": "; ".join(reasons),
                "reasons": list(reasons),
            }
        )
    return formatted


def run_recommendation_workflow(
    user_profile: Any, songs: Any, k: int = 5
) -> WorkflowResult:
    """Run validation, scoring, self-evaluation, guardrails, and decision logic."""
    summary: List[str] = []
    warnings: List[str] = []
    _record(summary, logging.INFO, "Started recommendation workflow.")

    if isinstance(k, bool) or not isinstance(k, int) or k <= 0:
        message = "k must be a positive integer."
        _record(summary, logging.ERROR, f"Input rejected: {message}")
        return WorkflowResult(
            status="invalid_input",
            message=message,
            warnings=[message],
            decision_summary=summary,
        )

    validation = validate_profile(user_profile)
    if not validation.is_valid:
        message = "Invalid preference profile: " + " ".join(validation.errors)
        _record(summary, logging.ERROR, message)
        return WorkflowResult(
            status="invalid_input",
            message=message,
            warnings=validation.errors,
            decision_summary=summary,
        )

    if validation.missing_required:
        questions = _clarification_questions(validation.missing_required)
        message = "More information is needed before recommendations can be scored."
        _record(
            summary,
            logging.WARNING,
            "Clarification requested for: "
            + ", ".join(validation.missing_required)
            + ".",
        )
        return WorkflowResult(
            status="clarification_needed",
            message=message,
            clarification_questions=questions,
            decision_summary=summary,
            evaluation={"profile_completeness": validation.completeness},
        )

    _record(summary, logging.INFO, "Preference profile validated.")
    if validation.missing_optional:
        defaults_warning = (
            "Used neutral defaults for missing optional preferences: "
            + ", ".join(validation.missing_optional)
            + "."
        )
        warnings.append(defaults_warning)
        _record(summary, logging.WARNING, defaults_warning)

    safe_songs, catalog_warnings = validate_song_catalog(songs)
    warnings.extend(catalog_warnings)
    for catalog_warning in catalog_warnings:
        _record(summary, logging.WARNING, catalog_warning)

    if not safe_songs:
        message = "No valid song data is available, so recommendations cannot be made."
        _record(summary, logging.ERROR, message)
        return WorkflowResult(
            status="no_data",
            message=message,
            warnings=warnings or [message],
            decision_summary=summary,
        )

    effective_k = min(k, len(safe_songs))
    if effective_k < k:
        warning = (
            f"Requested {k} recommendations, but only {effective_k} unique valid "
            "songs are available."
        )
        warnings.append(warning)
        _record(summary, logging.WARNING, warning)

    analysis = analyze_profile(
        validation.normalized_profile, safe_songs, validation.completeness
    )
    warnings.extend(analysis.issues)
    for issue in analysis.issues:
        _record(summary, logging.WARNING, f"Profile analysis: {issue}")
    _record(summary, logging.INFO, "Preference profile analysis completed.")

    all_candidates = generate_candidate_recommendations(
        validation.normalized_profile, safe_songs
    )
    recommendations = all_candidates[:effective_k]
    _record(
        summary,
        logging.INFO,
        f"Scored {len(all_candidates)} candidates and selected {effective_k}.",
    )

    initial_evaluation = evaluate_recommendations(
        recommendations, validation.normalized_profile, analysis
    )
    _record(
        summary,
        logging.INFO,
        f"Initial recommendation confidence: "
        f"{initial_evaluation['confidence']:.4f}.",
    )
    initial_guardrail_warnings = apply_guardrails(recommendations, initial_evaluation)

    revision_performed = False
    evaluation = initial_evaluation
    if initial_evaluation["repetitive_dimensions"]:
        _record(
            summary,
            logging.WARNING,
            "Diversity guardrail triggered; attempting one rerank.",
        )
        revised = _diversified_rerank(all_candidates, effective_k)
        revised_evaluation = evaluate_recommendations(
            revised, validation.normalized_profile, analysis
        )
        if revised_evaluation["diversity"] > initial_evaluation["diversity"]:
            recommendations = revised
            evaluation = revised_evaluation
            revision_performed = True
            warning = "Recommendations were reranked once to improve diversity."
            warnings.append(warning)
            _record(summary, logging.INFO, warning)
        else:
            warnings.extend(initial_guardrail_warnings)
            _record(
                summary,
                logging.WARNING,
                "The single rerank attempt could not improve diversity.",
            )
    else:
        warnings.extend(initial_guardrail_warnings)

    final_guardrail_warnings = apply_guardrails(recommendations, evaluation)
    for warning in final_guardrail_warnings:
        if warning not in warnings:
            warnings.append(warning)

    if revision_performed:
        evaluation = dict(evaluation)
        evaluation["initial_evaluation"] = initial_evaluation
        evaluation["revision_attempts"] = 1
    else:
        evaluation = dict(evaluation)
        evaluation["revision_attempts"] = (
            1 if initial_evaluation["repetitive_dimensions"] else 0
        )

    confidence = float(evaluation["confidence"])
    if confidence >= ACCEPTABLE_CONFIDENCE and not final_guardrail_warnings:
        status = "success"
        message = "Recommendations are ready."
    elif confidence < ACCEPTABLE_CONFIDENCE:
        status = "warning"
        message = (
            "Recommendations are available, but confidence is limited; "
            "review the warnings or add more precise preferences."
        )
        low_confidence_warning = (
            f"Recommendation confidence {confidence:.2f} is below the "
            f"{ACCEPTABLE_CONFIDENCE:.2f} acceptance threshold."
        )
        warnings.append(low_confidence_warning)
    else:
        status = "warning"
        message = (
            "Recommendations are available, but an output guardrail still "
            "requires attention; review the warnings."
        )

    _record(
        summary,
        logging.INFO if status == "success" else logging.WARNING,
        f"Workflow decision: {status} (confidence {confidence:.4f}).",
    )
    return WorkflowResult(
        status=status,
        recommendations=_format_recommendations(recommendations),
        confidence=confidence,
        message=message,
        warnings=warnings,
        revision_performed=revision_performed,
        evaluation=evaluation,
        decision_summary=summary,
    )
