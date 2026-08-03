# 🎧 Model Card: VibeFinder 2.0

## 1. Model Name

**VibeFinder 2.0**

---

## 2. Intended Use

VibeFinder recommends songs from a small catalog by comparing song features
with a user preference profile. It is meant for learning how an applied AI
workflow can validate input, explain a recommendation, estimate confidence,
apply guardrails, and ask a person for missing information.

This is a classroom and portfolio project. It is not a commercial music
service, and it should not be used to judge someone's personality or make
medical, financial, legal, hiring, or safety decisions. The output only
describes matches inside this 17-song catalog.

---

## 3. How the System Works

The workflow first checks the profile and requested recommendation count. Genre,
mood, and target energy are required. If a required field is missing, the
system asks a clarification question instead of guessing. Missing optional
numeric preferences use neutral defaults and produce a warning. Invalid values
return a safe `invalid_input` result.

The catalog is checked before scoring. Malformed rows and duplicate tracks are
skipped with warnings. The original content-based scorer then compares genre,
mood, energy, valence, danceability, acousticness, and tempo. Genre receives
30% of the score, mood 25%, energy 12%, valence 10%, danceability 10%,
acousticness 8%, and tempo 5%.

After ranking, the workflow calculates confidence from profile completeness,
average recommendation score, score separation, category consistency, and
diversity. It subtracts penalties for unsupported or conflicting preferences.
Confidence is clamped between 0 and 1, and 0.72 is the acceptance threshold.
This number is an internal quality check, not a probability that the user will
like the songs.

If the first list repeats one genre, mood, or artist too often, the workflow can
perform one deterministic diversity rerank. It does not keep revising in a
loop. The final response contains a status, confidence, recommendations,
explanations, warnings, evaluation details, and a decision summary.

---

## 4. Data

The catalog contains 17 songs: 10 starter songs and 7 generated sample songs.
Each row includes an ID, title, artist, genre, mood, energy, tempo, valence,
danceability, and acousticness.

The data is small and partly synthetic. It does not include real listening
history, skips, likes, ratings, lyrics, language, or Spotify data. Some genres
and moods only appear once, so the catalog cannot represent the range of real
music or real listeners.

---

## 5. Reliability and Evaluation

The automated suite has 27 passing tests. It covers normal recommendations,
malformed profiles, out-of-range values, invalid `k` values, missing required
fields, clarification questions, optional defaults, empty catalogs, malformed
or duplicate songs, oversized requests, confidence bounds, low-confidence
warnings, diversity guardrails, one-time revision, deterministic output,
logging, ranking order, explanations, and preservation of the original scorer.

I also ran six manual cases. A complete pop/happy profile returned five songs
with `success` status and 0.7711 confidence. An incomplete profile asked for
mood. Conflicting classical/intense preferences returned a 0.6119 warning. An
energy value of 1.5 was rejected. A duplicate song was removed with a warning,
and a request for 100 songs was clamped to the 17 available songs. The detailed
table is in the README.

The CLI also demonstrates three different paths: a normal success, a
clarification request, and a diversity warning with one rerank. Major workflow
decisions are logged and also stored in `decision_summary`.

---

## 6. Limitations and Biases

The biggest limitation is the 17-song catalog. A single song can represent an
entire genre or mood, which limits variety and can make exact category matching
feel too rigid. The recommendations are rule-based, and I chose the weights,
thresholds, defaults, and rerank penalties by hand. Those choices reflect my
assumptions about similarity rather than learned user preferences.

The system has a cold-start problem because a new user may not know how to fill
in every preference. It has no collaborative filtering and does not learn from
listening history or feedback. Music taste is subjective, so a high score or
confidence value does not mean a person will actually enjoy the result. The
confidence formula is deterministic but not calibrated against real users.

The diversity rerank has its own trade-off. It can reduce repetition, but it may
move a lower-scoring song above a closer content match. Generated sample data
may also miss cultures, genres, moods, and listening habits that exist in real
music collections.

---

## 7. Potential Misuse

Someone could treat the confidence score as proof that the recommendations are
correct, use the profile to make claims about a person's identity, or present
the project as a production-ready music service. The small synthetic catalog
does not support any of those claims. Preference data could also become a
privacy concern if a future version collected real listening history without a
clear reason or user consent.

The safest approach is to label confidence as an internal quality score, keep
the educational-use warning, avoid collecting sensitive data, and let a person
review warnings and clarification questions. A real deployment would need a
larger representative dataset, privacy controls, user feedback, monitoring,
and evaluation with actual listeners before making stronger claims.

---

## 8. Future Work

- Test with a much larger real-world music catalog.
- Add listening history, likes, skips, ratings, and direct user feedback.
- Add collaborative filtering while keeping recommendation explanations.
- Support multiple favorite genres and moods instead of exact single labels.
- Calibrate confidence and thresholds with real evaluation data.
- Measure relevance and diversity with more than handcrafted checks.
- Add tests for corrupted CSV files and more malformed catalog combinations.

---

## 9. Reliability Reflection

The confidence result surprised me during testing. The complete pop profile had
a top song score of 0.9730, but the final confidence was only 0.7711 because
confidence also considers the other returned songs, profile completeness,
score separation, category consistency, and diversity. That helped me see why
one strong recommendation should not make the whole result look perfect.

The lofi case was also useful. The one-time rerank improved diversity, but the
final list still repeated the requested mood enough to keep a warning. I think
that is more honest than hiding the issue. Testing invalid input, duplicates,
and oversized requests also showed me that reliability is mostly about what
happens around the scoring function, not just whether the top song looks right.

---

## 10. AI Collaboration

Codex genuinely helped me turn the Phase 4 checklist into concrete checks. It
helped identify the missing invalid-`k` test, organize the human-evaluation
table, and compare the architecture diagram with the actual workflow. I still
ran every case and checked the output before documenting it.

One AI-assisted draft was not accurate enough for this version of the project.
It carried over the old recommender's weight experiment and said only two tests
passed, even though VibeFinder 2.0 had a workflow suite with 22 passing tests
before this reliability update. I caught that by reading the current code and
running pytest. I corrected the model card instead of treating the earlier AI
output as a fact. That is a good example of why I need to review diffs, limit
what an agent can change, and keep a human in the loop.
