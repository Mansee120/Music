# Music Streamer

Scenario-aware multimodal music generation for video - a working reference
implementation of the framework surveyed in *"Scenario-Aware Multimodal Music
Generation for Video: A Survey of Temporal Event Alignment, Iterative
Refinement, and Resource-Aware Deployment"* (Patil, 2026). The survey sources
are kept in `docs/`.

Given a video and a natural-language scenario ("epic fantasy soundtrack that
builds during action"), Music Streamer produces a soundtrack whose mood, tempo
and intensity follow the unfolding scenes, then evaluates and repairs its own
output in a bounded feedback loop.

## Links

- Repository: https://github.com/Mansee120/Music
- Survey paper: [`docs/survey_paper.pdf`](docs/survey_paper.pdf) (also served at
  `http://127.0.0.1:8000/docs/survey_paper.pdf` while the web app runs)
- Report template and references: `docs/main.tex`, `docs/References.bib`

## Pipeline

```
 video --> adaptive sparse sampling --> VLM captions --> event timeline
                                                           |
 scenario text ------------------------> scenario-aware fusion
                                                           |
                                             structured music plan (JSON,
                                             mood/tempo/intensity grammar,
                                             schema-validated)
                                                           |
                                    music generator -------+
                                    (MusicGen or           |
                                     procedural) --> composite evaluator
                                                     (CLAP or proxy metrics)
                                                           |
                                         feedback-guided refinement loop
                                         (bounded, diversity-guarded)
                                                           |
                                             assembled soundtrack (WAV,
                                             optionally muxed to MP4)
```

Each stage maps directly onto the survey:

| Survey concept | Code |
|---|---|
| Sparse / content-driven temporal sampling | `music_streamer/video.py` |
| VLM scene understanding (BLIP-2 / LLaVA) | `music_streamer/perception.py` |
| Event timeline `E = {(t_i, e_i)}` | `music_streamer/timeline.py` |
| Scenario-aware fusion `M = f_fuse(S, E)` | `music_streamer/fusion.py` |
| Temporal semantic alignment + validated plan JSON | `music_streamer/planner.py` |
| Musical continuity across segments | motif groups in `planner.py` / `synth.py` |
| Text-to-music / video-conditioned generation | `music_streamer/generator.py`, `music_streamer/synth.py` |
| CLAP semantic score and composite fitness `S_total` | `music_streamer/evaluator.py` |
| Bounded repair loop with a diversity guard | `music_streamer/refinement.py` |
| Ablation baselines from the comparison table | `music_streamer/baselines.py` |
| Hybrid local/cloud deployment, resource awareness | CPU-only local pipeline; optional neural backends |

## Project layout

```
music-streamer/
  main.py                 CLI entry point
  config.yaml             runtime configuration
  requirements.txt
  pyproject.toml          packaging (pip install -e .)
  Dockerfile              container image for the web app
  LICENSE                 MIT
  music_streamer/         Python package (the pipeline)
  web/                    web backend and frontend
    app.py                stdlib HTTP server, routes
    runner.py             pipeline execution helpers
    jobs.py               async run/batch registries
    database.py           SQLite persistence
    settings.py           shared paths and constants
    static/               HTML, CSS and JavaScript UI
  scripts/                helper scripts (demo clip generator)
  tests/                  unit and end-to-end tests
  docs/                   survey paper, report template, references, logo
  outputs/                generated artifacts (created at runtime)
  data/                   SQLite database (created at runtime)
```

## Setup

Requires Python 3.10+ and runs on CPU only - no GPU needed.

1. Clone the repository and enter the project:

   ```
   git clone https://github.com/Mansee120/Music.git
   cd Music
   ```

2. (Recommended) create and activate a virtual environment:

   ```
   python -m venv .venv
   .venv\Scripts\activate        # Windows
   source .venv/bin/activate     # Linux / macOS
   ```

3. Install the dependencies (NumPy, OpenCV, SciPy, Matplotlib, PyYAML):

   ```
   pip install -r requirements.txt
   ```

4. Run the demo:

   ```
   python main.py --demo
   ```

The demo synthesizes a 24-second four-scene clip (peaceful, action, suspense,
celebration) and runs the full pipeline on it. Use your own video with:

```
python main.py --video path/to/clip.mp4 --scenario "melancholic piano score for a rainy evening"
```

Useful flags: `--out DIR`, `--sample-interval 2.0`, `--refinements 3`,
`--backend procedural|musicgen|auto`, `--captioner heuristic|blip|auto`,
`--seed 7`, `--sr 22050`.

## Web application

A browser UI is included - no extra dependencies, just the Python standard
library:

```
python web/app.py            # then open http://127.0.0.1:8000
```

or with Docker:

```
docker build -t music-streamer .
docker run -p 8000:8000 music-streamer
```

Features:

- **Run a soundtrack** - upload a video or use the demo clip, choose a preset
  or write a scenario, tune settings, and watch live stage progress while the
  run executes in the background.
- **Results view** - score cards, the clip next to the generated audio with a
  waveform view, the fitness/plan figure, a colour-coded plan timeline and
  table, a piano-roll preview of the planned notes, the event timeline with
  karaoke-style highlighting during playback, and the refinement history
  with corrective tags.
- **Drag-to-edit timeline** - drag a segment boundary on the timeline and the
  plan JSON updates; regenerate to hear the result.
- **Variation grid** - render several seeded variants of a plan (with small
  intensity/tempo perturbations), score each one, play them, and load the
  best variant's plan back into the editor.
- **Mood library** - every mood in the planner's vocabulary as a playable
  preview tile with tempo, intensity and instrument metadata.
- **Album covers** - an auto-generated cover image per run derived from the
  global mood's harmonic palette.
- **Stem export** - pad, bass, melody and drums exported as separate WAVs in
  one ZIP (the synthesizer renders each layer independently).
- **Run history and dashboard** - every run is persisted in SQLite with
  aggregate statistics, a score-trend chart, full-text search, sorting
  (newest/best/worst), favorites, and side-by-side comparison of two runs.
- **Editable plan (human-in-the-loop)** - tweak moods, tempo, intensity or
  boundaries in the plan JSON and regenerate; the edit is schema-validated.
- **Re-synthesize with a new seed** - one click re-renders the same plan with
  a fresh seed and stores it as a new run.
- **Click-to-seek** - click any segment in the timeline or plan table to jump
  the audio player to that moment.
- **Persisted defaults** - save your preferred seed, refinements, sample
  interval and backend; the Studio form loads them automatically.
- **Batch processing** - queue several scenarios on one clip and follow
  their progress.
- **Listening test (A/B)** - compare two stored runs and vote per criterion;
  results are persisted in the database.
- **Assistant chatbot** - a built-in multilingual assistant answers questions
  about the project in English, Marathi or Hindi (auto-detected), with a chat
  panel in the UI and `python main.py --ask "..."` on the command line.
- **Exports** - WAV, plan JSON, MIDI (the plan rendered as a Standard MIDI
  File), SRT captions, CSV of all runs, and a generated PDF report per run;
  shareable run links (`/?run=<id>`).

### Backend API

| Endpoint | Method | Purpose |
|---|---|---|
| `/api/health` | GET | Service status and version |
| `/api/stats` | GET | Aggregate dashboard statistics |
| `/api/run` | POST | Start a run (async; returns a job id) |
| `/api/jobs/<id>` | GET | Live stage progress and result of a run |
| `/api/runs` | GET | List stored runs (`?q=` search, `?sort=newest\|oldest\|best\|worst`) |
| `/api/runs/<id>` | GET | Full stored run: plan, timeline, scores, refinements, media |
| `/api/runs/<id>/favorite` | POST | Star / unstar a run |
| `/api/runs/<id>/captions.srt` | GET | SRT subtitles of the event timeline |
| `/api/runs/<id>/soundtrack.mid` | GET | MIDI export of the plan |
| `/api/runs/<id>/stems.zip` | GET | Pad / bass / melody / drums stems as WAVs |
| `/api/runs/<id>/cover.png` | GET | Auto-generated album cover |
| `/api/runs/<id>/report.pdf` | GET | Generated PDF report of the run |
| `/api/runs/export.csv` | GET | CSV table of all runs |
| `/api/runs/<id>` | DELETE | Remove a run from the database |
| `/api/regenerate` | POST | Re-synthesize an edited plan (optional `seed`) |
| `/api/variations` | POST | Seeded plan variants with scores |
| `/api/moods` | GET | Mood vocabulary with metadata |
| `/api/moods/<mood>.wav` | GET | Four-second mood preview |
| `/api/settings` | GET/POST | Load / save persisted defaults |
| `/api/compare` | POST | Ablation comparison for a run |
| `/api/batch` | POST | Queue several scenarios on one video |
| `/api/batch/<id>` | GET | Batch progress |
| `/api/ab` | POST | Store an A/B listening test |
| `/api/ab/summary` | GET | A/B win/tie/loss summary |
| `/api/chat` | POST | Assistant chatbot (`{"message": "..."}`; replies in English, Marathi or Hindi) |
| `/media/<job>/<file>` | GET | Generated artifacts (video, WAV, PNG, JSON, PDF) |
| `/docs/<file>` | GET | Survey paper, report template and references |

The SQLite schema has six tables - `runs`, `artifacts`, `refinements`,
`ab_tests`, `favorites` and `settings` - with foreign-key cascades
(`web/database.py`).

## Design notes

- **Resource-aware by default.** The whole pipeline runs on CPU in about a
  second for a 30-second clip. Heavy neural backends are optional upgrades,
  never requirements.
- **Graceful degradation.** If `transformers` is absent, captioning falls
  back to a statistics-based scene describer, semantic scoring to a
  descriptor proxy, and music generation to the built-in synthesizer. Each
  stage keeps the same interface, so nothing else changes.
- **Inspectable temporal control.** The plan is plain JSON with a fixed
  grammar of moods, tempo bounds and intensity bounds; invalid plans are
  rejected before any audio is synthesized.
- **Closed-loop repair.** The evaluator's weakest component drives targeted
  plan repairs (instrumentation, tempo/energy, boundary snapping and
  contrast); a diversity guard rotates the repair target when one metric
  keeps being chosen, and the best candidate seen is kept.

## Optional neural upgrade

```
pip install torch transformers
```

When installed, Music Streamer automatically uses MusicGen-style generation
for audio, BLIP captioning for frames (pass `--captioner blip`), and CLAP for
the semantic term. Model weights download on first use; everything falls back
to the lightweight path otherwise.

## Tests

```
python -m unittest discover -s tests -v
```

75 tests cover timeline merging, plan construction and schema validation,
synthesis determinism, stems and bounds, evaluator metrics, the refinement
loop, adaptive sampling, baselines, MIDI export, the multilingual assistant,
the async job and batch registries, exports, the database layer (including
A/B tests, favorites, search and statistics), and an end-to-end smoke test
on a generated clip. CI runs the suite on Python 3.10 and 3.11
(`.github/workflows/ci.yml`).

## Limitations

The proxy evaluator is a transparent stand-in for CLAP, not a replacement:
it estimates valence/arousal from tempo, brightness, chroma and onset
statistics, so absolute scores should be read as relative indicators. The
procedural synthesizer is a lightweight renderer, not a state-of-the-art
music model; install the optional backends for richer audio. Long-form
generation, musical continuity and subjective evaluation remain open
challenges, exactly as the survey notes.
