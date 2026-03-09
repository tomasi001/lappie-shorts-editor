# Lappie Shorts Editor

Local-first pipeline that turns long-form DJI Osmo Action footage into polished vertical short-form videos with animated subtitles, creative effects, and sound design.

## What It Does

1. **Scans** source video files (HEVC 2688x1512 @ 24fps)
2. **Transcribes** with OpenAI Whisper (`base` model, word-level timestamps)
3. **Scores** speech segments for quality, hooks, energy, emotion
4. **Extracts** high-scoring clips (10-35 seconds)
5. **Polishes** each clip immediately with:
   - Vertical crop (1080x1920) with Ken Burns drift
   - Color grading (contrast + saturation boost)
   - Blurred intro/outro cards with fade transitions
   - Word-by-word animated subtitles (drift-free per-clip transcription)
   - Synthesized SFX (bass hit, whoosh, ding)
   - Audio loudnorm (EBU R128)
   - Progress bar
   - CTA text on outro

Polished clips appear in the output folder as they're finished -- no need to wait for the full run.

## Requirements

- **Python 3.9+** with venv
- **FFmpeg** (full build with libass for subtitle rendering)
- **Node.js 23+** with pnpm (for the web UI)
- **GPU**: Not required. Runs on CPU (tested on GTX 1650 4GB system)

### Python Dependencies

```bash
python -m venv venv
venv/Scripts/activate  # Windows
pip install openai-whisper torch numpy rich
```

> **Note**: Do NOT use `faster-whisper` / `ctranslate2` -- they segfault on some systems. Use `openai-whisper` only.

## Usage

### Streaming Pipeline (recommended)

Transcribes, extracts, and polishes clips end-to-end. Outputs appear as they're ready.

```bash
python scripts/stream_pipeline.py \
  --input-dir "F:/path/to/source/videos" \
  --raw-dir "./output/post-main" \
  --polished-dir "./output/polished-main" \
  --model base \
  --style pop \
  --ffmpeg D:/FFMPEG/bin/ffmpeg.exe \
  --ffprobe D:/FFMPEG/bin/ffprobe.exe
```

### Polish Only

If you already have extracted clips and just want to re-polish:

```bash
python scripts/polish_clips.py \
  --input-dir ./output/post-main \
  --output-dir ./output/polished-main \
  --style pop
```

#### Styles

| Style | Description |
|-------|-------------|
| `pop` | Yellow word highlight, scale pop animation (default) |
| `clean` | White text, fade segments, subtle |
| `bold` | Large centered text, high contrast |
| `minimal` | Small text, typewriter animation |

### Web UI

```bash
pnpm install
pnpm dev
```

Open `http://localhost:3000` to import videos, preview clips, and manage projects.

## Project Structure

```
scripts/
  stream_pipeline.py   -- End-to-end streaming pipeline
  polish_clips.py      -- Creative post-processor (filtergraph, subtitles, SFX)
  analyze_content.py   -- Batch analysis pipeline
  pipeline_v2.py       -- Rich CLI dashboard variant
  transcribe.py        -- Standalone transcription script
  extract_clips.py     -- Standalone clip extraction
  setup.sh             -- Environment setup

src/                   -- Next.js web UI
  app/                 -- App router pages + API routes
  components/          -- React components (editor, timeline, etc.)
  lib/                 -- Config, utilities
  stores/              -- Zustand state management

analysis/              -- Cached audio + transcripts (gitignored)
output/                -- All video output (gitignored)
```

## Key Design Decisions

- **Per-clip transcription**: Each short clip is independently re-transcribed with Whisper for subtitle timing. This eliminates cumulative timestamp drift that occurs when mapping from long source video transcripts.
- **Single FFmpeg pass**: The polish step uses a complex filtergraph to apply all effects (crop, grade, Ken Burns, subtitles, SFX, intro/outro) in one encode pass.
- **Streaming architecture**: Clips are extracted and polished one at a time as the pipeline discovers them. You can start posting while it's still running.
- **CPU-only**: Everything runs on CPU. No GPU required for transcription or encoding.
