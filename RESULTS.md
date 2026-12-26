SIMULATED LEARNER

## Assumptions

- **75/25:** for each skill, one of the two drills works 75% of the time and the other works 25% of the time. The better drill is picked at random for each seed.
- **20% flip:** after the 30 practice sessions, each seed gets 6 unseen `lab_viva` sessions. In 20% of seeds the better drill flips for `lab_viva` (for every skill, the 75% drill becomes the 25% drill and vice versa). 39/200 seeds flipped in this run.
- **Run:** 200 seeds × 30 practice sessions + 6 `lab_viva` sessions; practice uses only `self_intro` and `seminar`, alternating tasks. Skills cycle `pace → fillers → pauses`; memory on/off is a random 50/50 choice for every session.
- **Real code:** every session calls `agent.diagnose` and `agent.verify_experience` against a temporary SQLite database. Memory off skips recall and picks a drill at random, while still recording outcomes and lessons, exactly as the app does.
- **Repeated-mistake rate:** among practice attempts where the previous attempt for the same skill failed, the share of next attempts that chose that same failed drill. Grouped by the current session's memory setting.

## Results: memory on vs memory off

| Metric | Memory on | Memory off |
| --- | --- | --- |
| 1. Repeated-mistake rate (after a same-skill failure) | 32.8% (363/1106) | 49.7% (546/1098) |
| 2. Success rate, sessions 1-10 | 58.8% (576/980) | 57.3% (584/1020) |
| 2. Success rate, sessions 11-20 | 68.1% (708/1039) | 49.8% (479/961) |
| 2. Success rate, sessions 21-30 | 70.1% (696/993) | 51.9% (523/1007) |
| 3. `lab_viva` success rate (unseen task) | 63.4% (387/610) | 49.0% (289/590) |
| 4. Retrieval relevance, top-1 on 10 labelled situations | 100.0% (10/10) | n/a (memory off skips recall) |
| 5a. Average recall time | 0.916 ms (3622 calls) | n/a (0 calls) |
| 5b. LLM calls per loop | 2.00 stage calls/loop (7244 / 3622 loops) | 2.00 stage calls/loop (7156 / 3578 loops) |
| 5c. Tokens and time from real LLM runs | none yet (0 real LLM calls; 7244 rule-fallback stage calls) | none yet (0 real LLM calls; 7156 rule-fallback stage calls) |

## Overhead notes

- Total loops: 7200. Each loop invokes two LLM stages through the real agent: `judge_clarity` in diagnose and `explain_outcome` in verify.
- Real LLM calls returning `source="llm"`: 0. Stage calls using rule-based fallback: 14400. No real Groq tokens or latency are reported because no real LLM runs occurred; tokens/time from real runs: none yet.
- Recall timing is measured with `time.perf_counter()` around the real `agent.recall_lessons` calls during memory-on sessions; memory-off sessions make no recall calls.

## Retrieval relevance labels

Each case stores two target-skill lessons plus a strong recent same-task lesson for another skill (mixed memory). Top-1 accuracy: 100.0% (10/10).

| # | Skill | Task | Expected top lesson | Top recalled | Correct | Label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | `pace` | `self_intro` | `pace_beat_marking (Beat-Marked Reading)` | `pace_beat_marking (Beat-Marked Reading)` | yes | Same task beats a stronger transferred lesson. |
| 2 | `pace` | `seminar` | `pace_chunk_stretch (Chunk and Stretch)` | `pace_chunk_stretch (Chunk and Stretch)` | yes | Same task; more evidence outweighs slightly fresher evidence. |
| 3 | `pace` | `lab_viva` | `pace_beat_marking (Beat-Marked Reading)` | `pace_beat_marking (Beat-Marked Reading)` | yes | Both are transfers; equal evidence, fresher lesson wins. |
| 4 | `fillers` | `seminar` | `fillers_pause_swap (Pause Instead of Filler)` | `fillers_pause_swap (Pause Instead of Filler)` | yes | Same task and equal evidence; fresher lesson wins. |
| 5 | `fillers` | `self_intro` | `fillers_clean_repeat (Clean Repeat)` | `fillers_clean_repeat (Clean Repeat)` | yes | Same task and recency; more wins is the right lesson. |
| 6 | `fillers` | `lab_viva` | `fillers_pause_swap (Pause Instead of Filler)` | `fillers_pause_swap (Pause Instead of Filler)` | yes | Both are transfers; much stronger evidence wins. |
| 7 | `pauses` | `lab_viva` | `pauses_breath_marks (Marked Breath Pauses)` | `pauses_breath_marks (Marked Breath Pauses)` | yes | Skill filter applies; fresher transferred pauses lesson wins. |
| 8 | `pauses` | `seminar` | `pauses_bridge_phrases (Bridge Phrase Transitions)` | `pauses_bridge_phrases (Bridge Phrase Transitions)` | yes | Same task beats a transferred lesson with more wins. |
| 9 | `pauses` | `self_intro` | `pauses_breath_marks (Marked Breath Pauses)` | `pauses_breath_marks (Marked Breath Pauses)` | yes | Same task and recency; more wins is the right lesson. |
| 10 | `fillers` | `seminar` | `fillers_pause_swap (Pause Instead of Filler)` | `fillers_pause_swap (Pause Instead of Filler)` | yes | Same task, evidence and recency; wins beat losses on the tie. |
