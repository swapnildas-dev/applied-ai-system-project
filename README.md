# VibeFinder 2.0

## Overview

VibeFinder 2.0 is a deterministic, content-based music recommendation assistant for a small educational catalog. It accepts a music preference profile, validates and analyzes that profile, ranks songs with a weighted scoring method, evaluates result quality, calculates confidence, applies guardrails, may ask for clarification, and may perform one controlled revision before returning structured recommendations with explanations. It is designed for learning, experimentation, and portfolio demonstration rather than as a production recommendation platform.

## Original Project

This project extends the earlier Music Recommender Simulation. The original version used a small song catalog, accepted genre, mood, and numeric music-feature preferences, calculated weighted content-based scores, ranked songs, and returned top recommendations with reasons. VibeFinder 2.0 builds on that foundation by adding workflow orchestration, validation, confidence scoring, guardrails, one-time revision behavior, logging, and a reliability-focused test suite.

## Why This Project Matters

The project shows how a simple recommender can become more useful when it can recognize when it should stop, ask for more information, or warn the user about weak results. That makes the system more transparent and more reliable than a bare ranking script, especially for a student project where reproducibility and explainability matter.

## Features

- Accepts a structured user profile with genre, mood, and target audio features
- Validates malformed or out-of-range input before scoring
- Analyzes profile completeness and catalog support
- Preserves the original weighted content-based scorer
- Evaluates result quality and computes a deterministic confidence score
- Applies guardrails for duplicates, repetition, and low-confidence output
- Supports one controlled revision pass to improve diversity
- Returns structured recommendations with explanations and warnings

## How the System Works

The workflow is intentionally simple and transparent:

1. User preferences and a requested recommendation count enter the workflow.
2. Input validation checks whether the profile is well formed.
3. Profile analysis checks completeness, catalog support, and conflicting signals.
4. The weighted content-based recommender scores all candidate songs.
5. The workflow evaluates recommendation quality and confidence.
6. Guardrails detect weak or repetitive output.
7. If needed, the workflow performs one deterministic rerank to improve diversity.
8. The final result is returned as a structured response with explanations and warnings.

The real data flow is documented in [diagrams/architecture.mmd](diagrams/architecture.mmd). The main decision branches are:

- Invalid input returns a safe error response.
- Missing or ambiguous input leads to clarification questions.
- Low-confidence or repetitive output returns warnings and may trigger one revision.
- Successful results return ranked recommendations with explanations.

### Confidence Score

The confidence score is a repeatable quality check, not a probability that the
user will like the songs. It stays between 0 and 1 and combines five parts:

- 25% profile completeness
- 35% average score of the returned songs
- 15% separation between the highest and lowest returned scores
- 15% consistency with the requested genre and mood
- 10% diversity across genre, mood, and artist

The workflow subtracts 0.08 for conflicting genre and mood preferences, an
unsupported genre, or an unsupported mood. A result needs at least 0.72
confidence and no remaining guardrail warnings to receive `success` status.
Lower confidence does not block all recommendations, but it changes the status
to `warning` and tells the user to review the result.

### Logging and Error Handling

The workflow records major decisions through Python's `logging` module and in
the returned `decision_summary`. Invalid profiles and invalid `k` values return
`invalid_input` instead of raising an unhandled error. Missing required fields
produce clarification questions. Bad catalog rows and duplicate songs are
skipped with warnings, requests larger than the catalog are clamped, and an
empty valid catalog returns `no_data`.

## System Architecture

The architecture is a small workflow pipeline rather than a production AI service. User preferences and the requested count move through validation, profile analysis, scoring, evaluation, guardrails, and final decision logic. A human-in-the-loop path appears when a profile is incomplete and the user must answer clarification questions. A separate pytest path validates workflow behavior without running during each normal request. Logging records major workflow decisions for observability.

```mermaid
flowchart TD
    U1["User preferences"] --> V{"Input valid?"}
    U2["Requested k"] --> V
    V -->|No| E["Safe error response"]
    V -->|Yes| A{"Clarification needed?"}
    A -->|Yes| H["Human clarification"] --> U3["Revised input"] --> V
    A -->|No| P["Profile analysis"] --> S["Weighted scoring"] --> R["Candidate ranking"] --> EV["Initial evaluation and confidence"]
    EV --> G{"Repetition guardrail triggered?"}
    G -->|Yes| RR["One-time diversity rerank"] --> REV["Re-evaluation"] --> FG["Final guardrail check"]
    G -->|No| FG
    FG --> Q{"Confidence >= 0.72 and no warnings?"}
    Q -->|No| W["Warning response"]
    Q -->|Yes| F["Success response"]
    T["Pytest reliability suite"] -.-> V
    T -.-> EV
    T -.-> G
    L["Logging"] -.-> V
    L -.-> EV
    L -.-> F
```

## Setup and Installation

From the repository root, create and activate a virtual environment and install the project requirements:

```bash
git clone <repository-url>
cd ai110-applied-ai-system-project
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

On Windows, the activation command is:

```bash
.venv\Scripts\activate
```

## Running the Application

Run the built-in demonstration workflow:

```bash
python -m src.main
```

This command loads the catalog, runs three representative profiles, and shows the different workflow outcomes: a successful high-confidence result, a clarification request for incomplete input, and a warning path with one diversity-based revision.

## Running Tests

Run the full reliability suite:

```bash
python -m pytest -q
```

## Sample Interactions

### 1. Complete profile returns a successful recommendation set

Input profile:

```python
{
    "favorite_genre": "pop",
    "favorite_mood": "happy",
    "target_energy": 0.88,
    "target_valence": 0.85,
    "target_danceability": 0.86,
    "target_acousticness": 0.10,
    "target_tempo": 128,
}
```

Requested k: 5

Observed result:

```text
Status: success
Confidence: 0.77
Message: Recommendations are ready.
Top recommendation: Sunrise City by Neon Echo
```

### 2. Incomplete input triggers clarification

Input profile:

```python
{
    "favorite_genre": "ambient",
    "target_energy": 0.30,
}
```

Requested k: 5

Observed result:

```text
Status: clarification_needed
Confidence: 0.00
Clarification questions:
- What mood should the recommendations have?
```

### 3. A repetitive profile triggers one diversity revision

Input profile:

```python
{
    "favorite_genre": "lofi",
    "favorite_mood": "chill",
    "target_energy": 0.40,
    "target_valence": 0.60,
    "target_danceability": 0.60,
    "target_acousticness": 0.80,
    "target_tempo": 80,
}
```

Requested k: 5

Observed result:

```text
Status: warning
Confidence: 0.80
Warnings:
- Recommendations were reranked once to improve diversity.
- Recommendations are overly repetitive by mood.
Revision performed: True
```

## Design Decisions and Trade-Offs

The design favors clarity and reproducibility over flexibility. I kept the original weighted content-based scorer so the system remains understandable and deterministic. Instead of relying on an external LLM or API, the workflow uses explicit validation, scoring, and guardrails that can be tested directly. The recommendation logic is separated from the orchestration logic so the workflow can be reasoned about more easily.

The trade-offs are deliberate. Deterministic behavior improves testability but limits adaptability. Exact genre and mood matching are simple but rigid. The small catalog makes the results reproducible and easy to inspect, but it also reduces variety. Hand-tuned thresholds are straightforward, yet they are not learned from user feedback. The one-time revision pass is intentionally bounded so the system does not enter an open-ended loop.

## Testing Summary

The current test suite exercises the core workflow and recommender paths. It
checks valid profiles, malformed input, incomplete profiles, clarification
behavior, numeric validation, invalid `k` values, empty catalogs, duplicate
prevention, ranking order, confidence bounds, warning behavior, diversity
guardrails, one-time revision, deterministic output, logging, and preservation
of the original scoring logic. I verified the project by running:

```bash
python -m pytest -q
```

The current run completed with 27 passing tests. The main reliability additions
are safe input validation, neutral defaults for optional fields, catalog
cleanup, confidence scoring, warnings, duplicate removal, bounded reranking,
and decision logging. The tests confirm the expected branches, but they do not
prove that real listeners would agree with the recommendations or confidence
score.

## Human Evaluation

I also checked realistic cases by running the workflow directly. These are
manual quality checks, so they support the automated tests rather than replace
them.

| Test input | Evaluation criteria | Result | Brief explanation |
| --- | --- | --- | --- |
| Complete pop/happy profile, `k=5` | Return five explained recommendations with acceptable confidence | Pass | Status was `success`, confidence was 0.7711, and Sunrise City ranked first. |
| Incomplete ambient profile with no mood | Ask for the missing required preference before scoring | Pass | Status was `clarification_needed`, confidence was 0, and the workflow asked for mood. |
| Conflicting classical/intense high-energy profile | Identify the unsupported combination and lower confidence | Pass | Status was `warning`, confidence was 0.6119, and the result explained that genre and mood exist separately but not together. |
| Invalid profile with `target_energy=1.5` | Reject the out-of-range value without crashing | Pass | Status was `invalid_input`, no songs were returned, and the energy range error was shown. |
| Catalog containing a duplicate Sunrise City | Remove the duplicate and warn the user | Pass | One copy was skipped, two unique songs were returned, and the duplicate warning was preserved. |
| Complete profile requesting `k=100` | Clamp the request to the available unique catalog | Pass | The workflow returned 17 songs and warned that only 17 were available. |

## Responsible AI and Limitations

This project is an educational recommender system, not a production music service. The catalog is small and synthetic, the system has no real-time music API, no listening-history data, and no collaborative filtering. It does not learn from user feedback, it uses hand-tuned thresholds, and it only understands the labels and numeric features provided in the catalog. For that reason, the recommendations should be treated as transparent and explainable examples rather than as trustworthy predictions about real user taste.

## Reflection

This project taught me that building an AI system is about more than producing an output. It also requires validation, confidence, guardrails, and clear logic for when the system should ask for help or stop. I learned that a useful system is often the one that knows when not to act too confidently.

The final version is stronger than the original recommender because it is easier to inspect, easier to test, and more honest about uncertainty. That made the workflow more useful as a learning example and a better fit for a portfolio project.

## Project Structure

- [src/recommender.py](src/recommender.py): weighted scoring logic and song loading
- [src/workflow.py](src/workflow.py): validation, analysis, evaluation, guardrails, and workflow decisions
- [src/main.py](src/main.py): runnable demonstration of the workflow
- [tests/](tests/): reliability tests for the recommender and workflow
- [data/](data/): the song catalog used by the system
- [diagrams/architecture.mmd](diagrams/architecture.mmd): Mermaid architecture diagram
- [model_card.md](model_card.md): project context and limitations
- [ai_interactions.md](ai_interactions.md): notes on AI-assisted work
