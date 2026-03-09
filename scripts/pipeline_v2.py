#!/usr/bin/env python3
"""
Lappie Shorts -- Streaming Content Pipeline v2

Rich terminal UI upgrade of stream_pipeline.py. Same analysis/scoring/extraction
logic, but with a professional live dashboard: progress bars, ETA, running clip
table, and color-coded stage indicators.

Output folder: output/ready-to-post/
  Each clip: 001_q72_laughter_emotional_DJI_1234_3m22s.mp4

Usage:
    python pipeline_v2.py \
        --input-dir "F:/Work/Lappie AI/DJI OSMO/2026/March/09.03.2026" \
        --output-dir "./output/ready-to-post" \
        --model tiny

    # Peek at a running (or finished) pipeline:
    python pipeline_v2.py --status --output-dir "./output/ready-to-post"
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import wave
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

# ---------------------------------------------------------------------------
# Rich imports -- all rendering goes through these so nothing else prints
# directly. We configure Rich to use ASCII-only box drawing to stay safe on
# Windows cp1252 terminals.
# ---------------------------------------------------------------------------
from rich.console import Console
from rich.live import Live
from rich.panel import Panel
from rich.progress import (
    BarColumn,
    MofNCompleteColumn,
    Progress,
    SpinnerColumn,
    TaskID,
    TextColumn,
    TimeElapsedColumn,
    TimeRemainingColumn,
)
from rich.table import Table
from rich.text import Text
from rich import box

# Force ASCII-safe box style everywhere
ASCII_BOX = box.ASCII

console = Console(highlight=False)

# --- Configuration -----------------------------------------------------------

MIN_SILENCE_GAP = 2.0
MIN_CLIP_DURATION = 10.0
MAX_CLIP_DURATION = 35.0
QUALITY_THRESHOLD = 0.35
PADDING_SECONDS = 1.0

LAUGHTER_KEYWORDS = [
    "[laughter]", "[laughing]", "(laughter)", "(laughing)",
    "haha", "hahaha", "ha ha", "lol",
]
EMOTION_KEYWORDS = [
    "wow", "amazing", "incredible", "awesome", "insane", "crazy",
    "oh my god", "no way", "that's wild", "holy", "damn",
    "love", "beautiful", "perfect", "brilliant",
    "exactly", "absolutely", "definitely",
]
FILLER_WORDS = {
    "um", "uh", "like", "you know", "i mean", "so", "yeah",
    "basically", "actually", "literally", "right",
}

VIDEO_EXTENSIONS = (".mp4", ".mov", ".mkv", ".avi")


# --- Data classes ------------------------------------------------------------

@dataclass
class Word:
    word: str
    start: float
    end: float
    confidence: float


@dataclass
class Segment:
    id: str
    start: float
    end: float
    text: str
    words: List[Word]


@dataclass
class ScoredClip:
    source_file: str
    start: float
    end: float
    duration: float
    text: str
    quality_score: float
    laughter_score: float
    emotion_score: float
    speech_density: float
    tags: List[str]


@dataclass
class PipelineState:
    """Mutable state shared with the dashboard renderer."""
    total_videos: int = 0
    videos_done: int = 0
    current_video: str = ""
    current_stage: str = "IDLE"
    clips_found: int = 0
    clips_table: List[Dict] = field(default_factory=list)
    start_time: float = 0.0
    audio_seconds_processed: float = 0.0
    audio_seconds_total_estimate: float = 0.0
    processing_speed: float = 0.0  # audio seconds per wall second


# --- Scoring -----------------------------------------------------------------

def detect_laughter(text: str) -> float:
    text_lower = text.lower()
    count = sum(text_lower.count(kw) for kw in LAUGHTER_KEYWORDS)
    return min(count / 3.0, 1.0)


def detect_emotion(text: str) -> float:
    text_lower = text.lower()
    count = sum(text_lower.count(kw) for kw in EMOTION_KEYWORDS)
    count += text.count("!")
    count += len([w for w in text.split() if w.isupper() and len(w) > 2])
    return min(count / 5.0, 1.0)


def filler_ratio(words: List[Word]) -> float:
    if not words:
        return 0.0
    total = len(words)
    fillers = sum(1 for w in words if w.word.lower().strip(".,!?") in FILLER_WORDS)
    return fillers / total


def score_clip_group(segments: List[Segment], source_file: str) -> Optional[ScoredClip]:
    if not segments:
        return None

    start = segments[0].start
    end = segments[-1].end
    duration = end - start

    if duration < MIN_CLIP_DURATION:
        return None

    full_text = " ".join(seg.text for seg in segments)
    all_words = [w for seg in segments for w in seg.words]

    if not all_words:
        return None

    speech_time = sum(seg.end - seg.start for seg in segments)
    speech_density = speech_time / duration if duration > 0 else 0
    avg_conf = sum(w.confidence for w in all_words) / len(all_words)
    word_rate = len(all_words) / duration if duration > 0 else 0
    laughter = detect_laughter(full_text)
    emotion = detect_emotion(full_text)
    filler = filler_ratio(all_words)

    tags: List[str] = []
    if laughter > 0.3:
        tags.append("laughter")
    if emotion > 0.3:
        tags.append("emotional")
    if word_rate > 2.5:
        tags.append("high-energy")
    if filler < 0.05:
        tags.append("articulate")
    if speech_density > 0.7:
        tags.append("dense")

    quality = (
        0.20 * speech_density
        + 0.15 * avg_conf
        + 0.15 * min(word_rate / 3.0, 1)
        + 0.20 * laughter
        + 0.15 * emotion
        + 0.15 * (1 - filler)
    )

    return ScoredClip(
        source_file=source_file,
        start=round(start, 2),
        end=round(end, 2),
        duration=round(duration, 2),
        text=full_text[:500],
        quality_score=round(quality, 3),
        laughter_score=round(laughter, 3),
        emotion_score=round(emotion, 3),
        speech_density=round(speech_density, 3),
        tags=tags,
    )


def group_into_clips(segments: List[Segment]) -> List[List[Segment]]:
    if not segments:
        return []

    clips: List[List[Segment]] = []
    current = [segments[0]]

    for i in range(1, len(segments)):
        gap = segments[i].start - segments[i - 1].end
        clip_dur = segments[i].end - current[0].start

        if gap > MIN_SILENCE_GAP or clip_dur > MAX_CLIP_DURATION:
            clips.append(current)
            current = [segments[i]]
        else:
            current.append(segments[i])

    if current:
        clips.append(current)

    return clips


# --- Pipeline steps ----------------------------------------------------------

def get_video_duration(video_path: str, ffprobe: str) -> float:
    """Return duration in seconds via ffprobe, or 0 on failure."""
    try:
        result = subprocess.run(
            [ffprobe, "-v", "quiet", "-print_format", "json",
             "-show_format", video_path],
            capture_output=True, text=True, timeout=30,
        )
        if result.returncode == 0:
            info = json.loads(result.stdout)
            return float(info.get("format", {}).get("duration", 0))
    except Exception:
        pass
    return 0.0


def extract_audio(video_path: str, audio_path: str, ffmpeg: str) -> bool:
    try:
        result = subprocess.run(
            [ffmpeg, "-y", "-i", video_path,
             "-vn", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1",
             audio_path],
            capture_output=True, text=True, timeout=1200,
        )
        return result.returncode == 0
    except Exception:
        return False


def transcribe(audio_path: str, model_size: str) -> List[Segment]:
    import whisper

    model = whisper.load_model(model_size)

    # Load WAV directly to avoid whisper's internal ffmpeg dependency
    with wave.open(audio_path, "rb") as wf:
        frames = wf.readframes(wf.getnframes())
        audio_np = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0

    result = model.transcribe(audio_np, language="en", word_timestamps=True, verbose=False)

    segments: List[Segment] = []
    for i, seg in enumerate(result["segments"]):
        words: List[Word] = []
        for w in seg.get("words", []):
            words.append(Word(
                word=w["word"].strip(),
                start=round(w["start"], 3),
                end=round(w["end"], 3),
                confidence=round(w.get("probability", 0.5), 3),
            ))
        segments.append(Segment(
            id=f"seg_{i:04d}",
            start=round(seg["start"], 3),
            end=round(seg["end"], 3),
            text=seg["text"].strip(),
            words=words,
        ))
    return segments


def extract_clip_video(
    source_path: str,
    start: float,
    end: float,
    output_path: str,
    ffmpeg: str,
) -> bool:
    """Extract a clip from source video."""
    padded_start = max(0, start - PADDING_SECONDS)
    duration = (end - start) + (2 * PADDING_SECONDS)

    try:
        result = subprocess.run(
            [ffmpeg, "-y",
             "-ss", str(padded_start),
             "-i", source_path,
             "-t", str(duration),
             "-c:v", "libx264", "-preset", "fast", "-crf", "22",
             "-c:a", "aac", "-b:a", "128k",
             "-movflags", "+faststart",
             output_path],
            capture_output=True, text=True, timeout=600,
        )
        return result.returncode == 0
    except Exception:
        return False


# --- Dashboard rendering -----------------------------------------------------

def _fmt_duration(seconds: float) -> str:
    """Format seconds as HH:MM:SS or MM:SS."""
    if seconds < 0:
        return "--:--"
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    if h > 0:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"


def _score_color(score: float) -> str:
    if score >= 0.6:
        return "bold green"
    if score >= 0.45:
        return "yellow"
    return "white"


def build_dashboard(state: PipelineState) -> Table:
    """Build the full dashboard as a Rich Table (renders as ASCII)."""
    elapsed = time.time() - state.start_time if state.start_time else 0

    # --- ETA calculation ---
    eta_str = "--:--"
    if state.processing_speed > 0 and state.audio_seconds_total_estimate > 0:
        remaining_audio = max(0, state.audio_seconds_total_estimate - state.audio_seconds_processed)
        remaining_wall = remaining_audio / state.processing_speed
        eta_str = _fmt_duration(remaining_wall)

    # Header info panel
    header = Table(box=ASCII_BOX, show_header=False, expand=True, padding=(0, 1))
    header.add_column("key", style="bold cyan", width=18)
    header.add_column("value")
    header.add_row("Overall Progress", f"{state.videos_done}/{state.total_videos} videos")
    header.add_row("Current Video", state.current_video or "--")
    header.add_row("Current Stage", f"[bold magenta]{state.current_stage}[/]")
    header.add_row("Elapsed", _fmt_duration(elapsed))
    header.add_row("ETA (remaining)", eta_str)
    header.add_row("Clips Found", f"[bold green]{state.clips_found}[/]")
    if state.processing_speed > 0:
        header.add_row("Speed", f"{state.processing_speed:.1f}x realtime")

    # Clips table
    clips_tbl = Table(
        title="Extracted Clips",
        box=ASCII_BOX,
        expand=True,
        padding=(0, 1),
        title_style="bold",
    )
    clips_tbl.add_column("#", width=4, justify="right")
    clips_tbl.add_column("Score", width=6, justify="right")
    clips_tbl.add_column("Dur", width=6, justify="right")
    clips_tbl.add_column("Tags", width=28)
    clips_tbl.add_column("File", ratio=1)
    clips_tbl.add_column("Preview", ratio=2)

    for row in state.clips_table:
        score_val = row.get("quality_score", 0)
        clips_tbl.add_row(
            str(row.get("num", "")),
            Text(f"{score_val:.2f}", style=_score_color(score_val)),
            f'{row.get("duration", 0):.0f}s',
            ", ".join(row.get("tags", [])),
            row.get("filename", ""),
            (row.get("text", "")[:60] + "...") if len(row.get("text", "")) > 60 else row.get("text", ""),
        )

    # Compose everything into one outer table (vertical stack)
    outer = Table(box=None, show_header=False, expand=True, padding=0)
    outer.add_column(ratio=1)
    outer.add_row(
        Panel(
            header,
            title="LAPPIE SHORTS -- PIPELINE v2",
            border_style="cyan",
            box=ASCII_BOX,
        )
    )
    outer.add_row("")
    outer.add_row(clips_tbl)

    return outer


# --- Status command ----------------------------------------------------------

def show_status(output_dir: str) -> None:
    """Read manifest.json and display current pipeline state."""
    manifest_path = os.path.join(output_dir, "manifest.json")
    if not os.path.exists(manifest_path):
        console.print(f"[red]No manifest.json found in {output_dir}[/]")
        console.print("Has the pipeline been started with --output-dir pointing here?")
        sys.exit(1)

    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    status = manifest.get("pipeline_status", "unknown")
    updated = manifest.get("last_updated", "?")
    clips = manifest.get("clips", [])
    started = manifest.get("start_time", "")
    ended = manifest.get("end_time", "")

    status_color = "green" if status == "complete" else "yellow"

    console.print()
    console.print(Panel(
        f"[bold]Status:[/] [{status_color}]{status.upper()}[/]\n"
        f"[bold]Last updated:[/] {updated}\n"
        f"[bold]Total clips:[/] {len(clips)}"
        + (f"\n[bold]Started:[/] {started}" if started else "")
        + (f"\n[bold]Ended:[/] {ended}" if ended else ""),
        title="LAPPIE SHORTS -- PIPELINE STATUS",
        box=ASCII_BOX,
        border_style="cyan",
    ))
    console.print()

    if not clips:
        console.print("  No clips extracted yet.")
        return

    tbl = Table(box=ASCII_BOX, expand=True, padding=(0, 1))
    tbl.add_column("#", width=4, justify="right")
    tbl.add_column("Score", width=6, justify="right")
    tbl.add_column("Dur", width=6, justify="right")
    tbl.add_column("Tags", width=28)
    tbl.add_column("Source", width=24)
    tbl.add_column("File", ratio=1)
    tbl.add_column("Preview", ratio=2)

    for i, clip in enumerate(clips, 1):
        score_val = clip.get("quality_score", 0)
        text = clip.get("text", "")
        preview = (text[:60] + "...") if len(text) > 60 else text
        tbl.add_row(
            str(i),
            Text(f"{score_val:.2f}", style=_score_color(score_val)),
            f'{clip.get("duration", 0):.0f}s',
            ", ".join(clip.get("tags", [])),
            clip.get("source_file", ""),
            clip.get("extracted_file", ""),
            preview,
        )

    console.print(tbl)

    total_dur = sum(c.get("duration", 0) for c in clips)
    console.print(f"\n  Total clip duration: {_fmt_duration(total_dur)}")
    avg_score = sum(c.get("quality_score", 0) for c in clips) / len(clips) if clips else 0
    console.print(f"  Average quality:     {avg_score:.3f}")
    console.print()


# --- Main pipeline -----------------------------------------------------------

def run_pipeline(args: argparse.Namespace) -> None:
    pipeline_start = time.time()

    os.makedirs(args.output_dir, exist_ok=True)
    os.makedirs(os.path.join(args.cache_dir, "audio"), exist_ok=True)
    os.makedirs(os.path.join(args.cache_dir, "transcripts"), exist_ok=True)

    # Collect video files (skip .LRF)
    video_files: List[str] = []
    for f in sorted(os.listdir(args.input_dir)):
        if f.upper().endswith(tuple(e.upper() for e in VIDEO_EXTENSIONS)):
            if not f.upper().endswith(".LRF"):
                video_files.append(os.path.join(args.input_dir, f))

    if not video_files:
        console.print("[red]No video files found in input directory.[/]")
        sys.exit(1)

    # Estimate total audio duration via ffprobe
    console.print("[cyan]Scanning video durations...[/]")
    video_durations: Dict[str, float] = {}
    for vf in video_files:
        dur = get_video_duration(vf, args.ffprobe)
        video_durations[vf] = dur

    total_audio_estimate = sum(video_durations.values())

    # Pipeline state
    state = PipelineState(
        total_videos=len(video_files),
        start_time=pipeline_start,
        audio_seconds_total_estimate=total_audio_estimate,
    )

    all_clips: List[Dict] = []
    clip_counter = 0
    audio_wall_time_total = 0.0  # total wall time spent on audio-processing stages

    # Write initial manifest
    manifest = {
        "total_clips": 0,
        "clips": [],
        "pipeline_status": "running",
        "start_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "last_updated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    with open(os.path.join(args.output_dir, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=2)

    # Print header
    console.print()
    console.print(Panel(
        f"[bold]Videos:[/]    {len(video_files)}\n"
        f"[bold]Est. audio:[/] {_fmt_duration(total_audio_estimate)}\n"
        f"[bold]Output:[/]    {os.path.abspath(args.output_dir)}\n"
        f"[bold]Model:[/]     {args.model}\n"
        f"[bold]Threshold:[/] {args.quality_threshold}",
        title="LAPPIE SHORTS -- PIPELINE v2",
        box=ASCII_BOX,
        border_style="cyan",
    ))
    console.print()
    console.print("[dim]Clips appear in the output folder as they are found.[/]")
    console.print("[dim]Grab them while the pipeline runs -- no need to wait![/]")
    console.print()

    # Use Live display for the dashboard
    with Live(build_dashboard(state), console=console, refresh_per_second=2, transient=False) as live:

        for vi, video_path in enumerate(video_files):
            filename = os.path.basename(video_path)
            stem = Path(filename).stem
            file_size_mb = os.path.getsize(video_path) / 1e6
            est_dur = video_durations.get(video_path, 0)

            state.current_video = f"{filename} ({file_size_mb:.0f} MB, ~{_fmt_duration(est_dur)})"

            # ---- STAGE: AUDIO EXTRACTION ----
            state.current_stage = "AUDIO EXTRACTION"
            live.update(build_dashboard(state))

            audio_path = os.path.join(args.cache_dir, "audio", f"{stem}.wav")
            if os.path.exists(audio_path) and os.path.getsize(audio_path) > 0:
                console.print(f"  [dim][{vi+1}/{len(video_files)}] Audio cached: {stem}.wav[/]")
            else:
                console.print(f"  [{vi+1}/{len(video_files)}] Extracting audio: [bold]{filename}[/]")
                t0 = time.time()
                ok = extract_audio(video_path, audio_path, args.ffmpeg)
                elapsed_step = time.time() - t0
                if not ok:
                    console.print(f"  [red]FAILED audio extraction -- skipping {filename}[/]")
                    state.videos_done += 1
                    state.audio_seconds_processed += est_dur
                    live.update(build_dashboard(state))
                    continue
                console.print(f"  [green]Audio extracted[/] ({elapsed_step:.0f}s)")

            # ---- STAGE: TRANSCRIPTION ----
            state.current_stage = "TRANSCRIPTION"
            live.update(build_dashboard(state))

            transcript_path = os.path.join(args.cache_dir, "transcripts", f"{stem}.json")
            segments: List[Segment]

            if os.path.exists(transcript_path):
                console.print(f"  [dim][{vi+1}/{len(video_files)}] Transcript cached: {stem}.json[/]")
                with open(transcript_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                segments = [
                    Segment(
                        id=s["id"], start=s["start"], end=s["end"], text=s["text"],
                        words=[Word(**w) for w in s["words"]],
                    )
                    for s in data["segments"]
                ]
                actual_audio_dur = segments[-1].end if segments else est_dur
            else:
                console.print(
                    f"  [{vi+1}/{len(video_files)}] Transcribing [bold]{filename}[/] "
                    f"with [cyan]{args.model}[/] model..."
                )
                t0 = time.time()
                segments = transcribe(audio_path, args.model)
                elapsed_step = time.time() - t0
                audio_wall_time_total += elapsed_step

                actual_audio_dur = segments[-1].end if segments else est_dur

                # Cache transcript
                transcript_data = {
                    "source_file": filename,
                    "segments": [
                        {
                            "id": s.id, "start": s.start, "end": s.end,
                            "text": s.text,
                            "words": [asdict(w) for w in s.words],
                        }
                        for s in segments
                    ],
                }
                with open(transcript_path, "w", encoding="utf-8") as f:
                    json.dump(transcript_data, f, indent=2, ensure_ascii=False)

                console.print(
                    f"  [green]Transcribed[/]: {len(segments)} segments in {elapsed_step:.0f}s "
                    f"({actual_audio_dur:.0f}s audio)"
                )

            # Update speed estimate
            state.audio_seconds_processed += actual_audio_dur
            if audio_wall_time_total > 0:
                state.processing_speed = state.audio_seconds_processed / audio_wall_time_total

            # ---- STAGE: ANALYSIS ----
            state.current_stage = "ANALYSIS"
            live.update(build_dashboard(state))

            clip_groups = group_into_clips(segments)
            scored_clips: List[ScoredClip] = []
            for group in clip_groups:
                scored = score_clip_group(group, filename)
                if scored and scored.quality_score >= args.quality_threshold:
                    scored_clips.append(scored)

            console.print(
                f"  [bold]{len(clip_groups)}[/] speech groups -> "
                f"[bold green]{len(scored_clips)}[/] clips above threshold"
            )

            # ---- STAGE: CLIP EXTRACTION ----
            state.current_stage = "CLIP EXTRACTION"
            live.update(build_dashboard(state))

            for scored in scored_clips:
                clip_counter += 1
                state.clips_found = clip_counter

                start_m = int(scored.start // 60)
                start_s = int(scored.start % 60)
                tag_str = "_".join(scored.tags[:2]) if scored.tags else "clip"
                q_pct = int(scored.quality_score * 100)
                clip_name = f"{clip_counter:03d}_q{q_pct}_{tag_str}_{stem}_{start_m}m{start_s:02d}s.mp4"
                clip_path = os.path.join(args.output_dir, clip_name)

                console.print(
                    f"  >>> Extracting clip {clip_counter}: "
                    f"score=[bold]{scored.quality_score:.2f}[/], "
                    f"{scored.duration:.0f}s, "
                    f"tags=[[cyan]{', '.join(scored.tags)}[/]]"
                )

                t0 = time.time()
                success = extract_clip_video(
                    video_path, scored.start, scored.end,
                    clip_path, args.ffmpeg,
                )

                if success:
                    clip_size_mb = os.path.getsize(clip_path) / 1e6
                    console.print(
                        f"      [green]READY[/]: {clip_name} "
                        f"({clip_size_mb:.1f} MB, {time.time()-t0:.0f}s)"
                    )

                    clip_dict = asdict(scored)
                    clip_dict["extracted_file"] = clip_name
                    all_clips.append(clip_dict)

                    # Add to dashboard table
                    state.clips_table.append({
                        "num": clip_counter,
                        "quality_score": scored.quality_score,
                        "duration": scored.duration,
                        "tags": scored.tags,
                        "filename": clip_name,
                        "text": scored.text,
                    })

                    # Update manifest after every clip
                    manifest = {
                        "total_clips": len(all_clips),
                        "clips": all_clips,
                        "pipeline_status": "running",
                        "start_time": datetime.fromtimestamp(pipeline_start).strftime("%Y-%m-%d %H:%M:%S"),
                        "last_updated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    }
                    with open(os.path.join(args.output_dir, "manifest.json"), "w") as mf:
                        json.dump(manifest, mf, indent=2)

                    live.update(build_dashboard(state))
                else:
                    console.print(f"      [red]FAILED[/] to extract clip")

            state.videos_done = vi + 1
            state.current_stage = "IDLE"
            live.update(build_dashboard(state))
            console.print(
                f"  [bold]Video done[/]: {len(scored_clips)} clips extracted\n"
            )

    # ---- Final summary ----
    pipeline_end = time.time()
    total_elapsed = pipeline_end - pipeline_start

    # Write final manifest
    manifest = {
        "total_clips": len(all_clips),
        "clips": all_clips,
        "pipeline_status": "complete",
        "start_time": datetime.fromtimestamp(pipeline_start).strftime("%Y-%m-%d %H:%M:%S"),
        "end_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "elapsed_seconds": round(total_elapsed, 1),
        "last_updated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    with open(os.path.join(args.output_dir, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=2)

    total_clip_duration = sum(c["duration"] for c in all_clips)
    avg_score = sum(c["quality_score"] for c in all_clips) / len(all_clips) if all_clips else 0

    console.print()
    console.print("=" * 64)
    console.print("[bold green]PIPELINE COMPLETE[/]")
    console.print("=" * 64)
    console.print(f"  Videos processed: {len(video_files)}")
    console.print(f"  Total clips:      {len(all_clips)}")
    console.print(f"  Clip duration:    {_fmt_duration(total_clip_duration)} ({total_clip_duration:.0f}s)")
    console.print(f"  Average quality:  {avg_score:.3f}")
    console.print(f"  Start time:       {datetime.fromtimestamp(pipeline_start).strftime('%Y-%m-%d %H:%M:%S')}")
    console.print(f"  End time:         {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    console.print(f"  Total elapsed:    {_fmt_duration(total_elapsed)}")
    console.print(f"  Output folder:    {os.path.abspath(args.output_dir)}")
    console.print("=" * 64)
    console.print()
    console.print(f"[bold]All {len(all_clips)} clips are ready in:[/] {os.path.abspath(args.output_dir)}")
    console.print()


# --- Entry point -------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Lappie Shorts -- Streaming Pipeline v2 (Rich UI)",
    )
    parser.add_argument("--input-dir", default=None,
                        help="Directory containing source videos")
    parser.add_argument("--output-dir", default="./output/ready-to-post",
                        help="Output directory for extracted clips")
    parser.add_argument("--ffmpeg", default="D:/FFMPEG/bin/ffmpeg.exe",
                        help="Path to ffmpeg binary")
    parser.add_argument("--ffprobe", default="D:/FFMPEG/bin/ffprobe.exe",
                        help="Path to ffprobe binary")
    parser.add_argument("--model", default="tiny",
                        help="Whisper model size (tiny, base, small, medium, large)")
    parser.add_argument("--quality-threshold", type=float, default=QUALITY_THRESHOLD,
                        help=f"Minimum quality score to extract (default: {QUALITY_THRESHOLD})")
    parser.add_argument("--cache-dir", default="./analysis",
                        help="Cache directory for audio and transcripts")
    parser.add_argument("--status", action="store_true",
                        help="Show status of an existing run (reads manifest.json)")

    args = parser.parse_args()

    if args.status:
        show_status(args.output_dir)
        return

    if not args.input_dir:
        console.print("[red]--input-dir is required (unless using --status)[/]")
        parser.print_help()
        sys.exit(1)

    if not os.path.isdir(args.input_dir):
        console.print(f"[red]Input directory not found: {args.input_dir}[/]")
        sys.exit(1)

    run_pipeline(args)


if __name__ == "__main__":
    main()
