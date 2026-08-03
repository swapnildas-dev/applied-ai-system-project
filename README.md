# 🎵 VibeFinder 2.0

## Project Summary

VibeFinder 2.0 is an intelligent, content-based music recommendation assistant
for a catalog of 17 songs. It turns a user's desired genre, mood, and audio
features into ranked, explained recommendations. The original weighted scoring
logic is preserved, but it now runs inside a safe multi-step workflow that can
validate input, ask for missing information, assess its own results, improve a
repetitive list once, and warn when confidence is limited.

Phase 1 integrates two advanced AI-system features into the main application:

- **Agentic workflow:** separate validation, analysis, generation, evaluation,
  guardrail, revision, decision, and formatting steps.
- **Reliability and testing system:** deterministic behavior, confidence and
  decision states, practical failure handling, logging, and a comprehensive
  pytest suite.

---

## How The System Works

Each `Song` uses genre, mood, energy, valence, danceability, acousticness, and
`tempo_bpm`. The user profile stores target values for the same features:

```python
user_profile = {
    "favorite_genre": "lofi",
    "favorite_mood": "chill",
    "target_energy": 0.40,
    "target_valence": 0.60,
    "target_danceability": 0.60,
    "target_acousticness": 0.80,
    "target_tempo": 80,
}
```

This profile is fairly specific because it asks for one genre and one mood.
The numerical targets help separate songs within that style, but the profile
does not handle someone who likes several genres at once. A future version
could accept multiple genres, ranges, or unknown preferences.

### Algorithm Recipe

| Feature | Weight | Comparison |
| --- | ---: | --- |
| Genre | 30% | Exact match |
| Mood | 25% | Exact match |
| Energy | 12% | Closeness to the target |
| Valence | 10% | Closeness to the target |
| Danceability | 10% | Closeness to the target |
| Acousticness | 8% | Closeness to the target |
| Tempo | 5% | Closeness to the target BPM |

Genre has the highest weight because it is the broadest signal of style. Mood
is second because it captures the vibe the user asked for. The numerical
features fine-tune the result without taking over the whole score.

For energy, valence, danceability, and acousticness, I use:

```text
similarity = 1 - abs(user_target - song_value)
```

Tempo uses the same idea, but the difference is divided by the 92 BPM range in
the catalog:

```text
tempo_similarity = max(0, 1 - abs(target_tempo - song_tempo) / 92)
```

The final score is:

```text
score = 0.30 * genre_match
      + 0.25 * mood_match
      + 0.12 * energy_similarity
      + 0.10 * valence_similarity
      + 0.10 * danceability_similarity
      + 0.08 * acousticness_similarity
      + 0.05 * tempo_similarity
```

This rewards songs for being close to the user's targets, not for simply
having larger values. `score_song()` returns the score and a list of reasons.
`recommend_songs()` scores every song, sorts from highest to lowest, and returns
the top five. If two scores are equal, the song title breaks the tie.

### Agentic Workflow

```text
User Preferences
        ↓
Validation
        ↓
Profile Analysis
        ↓
Original Weighted Recommendation Engine
        ↓
Quality and Confidence Evaluation
        ↓
Guardrails
        ↓
Decision / At Most One Diversity Revision
        ↓
Structured Final Response
```

The workflow returns a `WorkflowResult` with a status, recommendations,
confidence, message, clarification questions, warnings, revision state,
evaluation metrics, and a decision summary. Its decisions are:

- `success`: return recommendations when confidence and output quality are
  acceptable.
- `warning`: return recommendations with low-confidence or guardrail warnings.
- `clarification_needed`: ask focused questions when a required preference is
  missing.
- `invalid_input` or `no_data`: safely stop for malformed input or an unusable
  catalog.

### Confidence and Self-Evaluation

Confidence is deterministic and bounded from 0 to 1. It combines profile
completeness (25%), average recommendation strength (35%), score separation
(15%), category consistency (15%), and genre/mood/artist diversity (10%). The
workflow also applies a small penalty when the requested genre and mood
conflict in this catalog or when either label is unsupported. A score of 0.72
or higher is acceptable when no final output guardrail remains active.

If more than half of a list repeats one genre, mood, or artist, the diversity
guardrail triggers one deterministic rerank. The revised list is used only when
its measured diversity improves. There is no open-ended agent loop.

### Guardrails

- Reject non-dictionary profiles, bad field types, non-finite numbers, values
  outside 0–1, tempos outside 40–220 BPM, and invalid `k` values.
- Ask for genre, mood, or energy when a required preference is missing; use
  documented neutral defaults for missing optional numerical preferences.
- Skip malformed catalog rows and remove duplicate IDs or title/artist pairs.
- Stop safely when no valid songs remain and clamp `k` to the available unique
  catalog size.
- Detect unsupported or conflicting profile signals, low confidence, and
  excessive genre, mood, or artist repetition.
- Explain every recommendation and log major steps, warnings, revisions, and
  final decisions with Python's `logging` module.

---

## System Architecture

The architecture for this project is captured in [diagrams/architecture.mmd](diagrams/architecture.mmd). It mirrors the current implementation in [src/workflow.py](src/workflow.py), [src/recommender.py](src/recommender.py), and [src/main.py](src/main.py): user preferences and the requested recommendation count enter the workflow, validation rejects malformed input, profile analysis checks completeness and catalog support, the weighted content-based recommender scores songs, evaluation computes confidence, guardrails catch duplicates or repetitive output, and a single revision pass can rerank once when diversity improves. The diagram also shows the human-in-the-loop clarification path and the separate pytest suite used as a reliability check.

```mermaid
flowchart TD
    subgraph UserInteraction["User Interaction"]
        U1["User preference input"]
        U2["Requested recommendation count k"]
        U3["User answers clarification"]
        U4["User reviews final result"]
    end

    subgraph CoreWorkflow["Core Recommendation Workflow"]
        V{"Input valid?"}
        A{"Clarification needed?"}
        P["Profile completeness and ambiguity analysis"]
        S["Weighted content-based scoring"]
        R["Candidate ranking"]
        F["Structured recommendation response"]
        E["Safe error response"]
    end

    subgraph EvaluationGuardrails["Evaluation and Guardrails"]
        EV["Recommendation evaluation"]
        C["Confidence calculation"]
        G{"Guardrails triggered?"}
        Q{"Confidence acceptable?"}
        RR["One-time revision / rerank"]
        W["Warning response"]
    end

    subgraph Oversight["Human and Testing Oversight"]
        H["Human clarification"]
        T["Pytest reliability suite"]
        L["Logging / observability"]
    end

    U1 --> V
    U2 --> V
    V -->|No| E
    V -->|Yes| A
    A -->|Yes| H
    H -->|Revised input| U3 --> V
    A -->|No| P
    P --> S
    S --> R
    R --> EV
    EV --> C
    C --> Q
    Q -->|No| W --> U4
    Q -->|Yes| G
    G -->|No| F --> U4
    G -->|Yes| RR
    RR -->|Re-evaluate once| EV
    RR -->|No further revision| F

    T -.-> V
    T -.-> EV
    T -.-> G
    L -.-> V
    L -.-> EV
    L -.-> G
    L -.-> F
```

## Getting Started

### Setup

From the repository root, create and activate a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

On Windows, activate it with `.venv\Scripts\activate` instead. Then install the
project requirements:

```bash
python -m pip install -r requirements.txt
```

Run the complete workflow demonstration:

```bash
python -m src.main
```

### Running Tests

Run the full reliability suite from the repository root:

```bash
python -m pytest -q
```

---

## Sample Recommendation Output

`python -m src.main` demonstrates three decision paths. The normal pop profile
returns a successful, high-confidence list led by the strongest original
weighted match:

```text
Profile: Normal High-Confidence Profile
Status: success
Confidence: 0.77
Message: Recommendations are ready.
Recommendations:
  1. Sunrise City by Neon Echo (score 0.9730)
```

The incomplete example returns `clarification_needed` and asks for a mood
without scoring songs. The lofi example activates the repetition guardrail,
performs exactly one diversity rerank, and reports the remaining warning.

---

## Experiments You Tried

I tested High-Energy Pop, Chill Lofi, Deep Rock, and one conflicting
High-Energy Classical profile. The first three had clear top matches. The edge
case was useful because the only classical song ranked third; its genre matched,
but its calm audio features were far from the high-energy targets.

For one controlled experiment, I lowered genre from 0.30 to 0.15 and raised
energy from 0.12 to 0.27. Energy-close songs moved up: Rooftop Lights passed Gym
Hero for High-Energy Pop, Spacewalk Thoughts passed Focus Flow for Chill Lofi,
and Electric Horizon passed Night Drive Loop for Deep Rock. Golden Strings also
dropped out of the edge-case top five. The results were different, but I did not
think they were clearly better because the requested genre mattered less. I
restored the original weights after the experiment.

---

## Limitations and Risks

- The catalog has only 17 songs, so the recommendations have limited variety.
- The system only understands the provided labels and audio measurements; it
  does not understand lyrics, language, instruments, or listening context.
- Exact genre and mood matches may oversimplify songs that fit several styles.
- Hand-selected weights reflect my assumptions and may not match every user's
  idea of similarity.
- Giving genre 30% of the score may hide good songs from related genres.
- The recommender does not learn from listening history, skips, ratings, or
  changing preferences.
- New users may not know their exact preferences, which creates a cold-start
  problem.
- Repeatedly favoring the same genres and moods could create a filter bubble and
  make less common music harder to discover.

---

## Reflection

I learned how song data and user preferences can be turned into scores and then
into a ranked list. I was surprised that a small weighted formula could still
produce recommendations that felt personal when several features lined up.

I used Codex heavily because I was short on time, but I still had to check the
work. I ran the program, read the recommendation reasons, reviewed the file
changes, confirmed the original weights were restored, and ran the tests. That
made it clear that AI can help me move faster, but I should not treat its output
as automatically correct. More detail is in the [Model Card](model_card.md).
