#!/usr/bin/env python3
"""
Lappie Shorts -- Clip Polisher

Takes raw clips from the streaming pipeline and turns them into polished,
story-ready vertical shorts with animated subtitles, intro/outro cards,
sound design, and color grading -- all in a single FFmpeg pass.

Usage:
    python polish_clips.py --input-dir ./output/ready-to-post --output-dir ./output/polished
    python polish_clips.py --input-dir ./output/ready-to-post --output-dir ./output/polished --clip 001
    python polish_clips.py --input-dir ./output/ready-to-post --output-dir ./output/polished --style minimal

Styles:
    pop     - Yellow word highlight, scale pop, lower third (default)
    clean   - White static text, bottom position, fade segments
    bold    - Large centered text, word highlight, high contrast grade
    minimal - Small text, bottom edge, typewriter animation
"""

import argparse
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

FFMPEG = r"D:\FFMPEG\bin\ffmpeg.exe"
FFPROBE = r"D:\FFMPEG\bin\ffprobe.exe"

# Source is 2688x1512 HEVC from DJI Osmo Action
SOURCE_W, SOURCE_H = 2688, 1512
OUTPUT_W, OUTPUT_H = 1080, 1920
OUTPUT_FPS = 30
ZOOM_FACTOR = 1.05  # slight zoom for intimacy

INTRO_DURATION = 2.0    # seconds
OUTRO_DURATION = 1.5    # seconds

CRF = 20
AUDIO_BITRATE = "128k"

# Transcript cache location (relative to project root)
PROJECT_ROOT = Path(__file__).resolve().parent.parent
TRANSCRIPT_DIR = PROJECT_ROOT / "analysis" / "transcripts"


# ---------------------------------------------------------------------------
# Style definitions
# ---------------------------------------------------------------------------

STYLES = {
    "pop": {
        "font": "Inter Bold",
        "fallback_font": "Arial Bold",
        "fontsize": 68,
        "primary_color": "&H00FFFFFF",       # white
        "outline_color": "&H00000000",       # black outline
        "highlight_color": "&H0000FFFF",     # yellow (BGR in ASS)
        "highlight_scale": 110,
        "outline": 4,
        "shadow": 2,
        "alignment": 2,                      # bottom center
        "margin_v": 180,                     # safe margin from bottom
        "animation": "scale_pop",
        "contrast": 1.05,
        "saturation": 1.1,
    },
    "clean": {
        "font": "Inter Bold",
        "fallback_font": "Arial Bold",
        "fontsize": 60,
        "primary_color": "&H00FFFFFF",
        "outline_color": "&H00000000",
        "highlight_color": "&H00FFFFFF",     # no highlight difference
        "highlight_scale": 100,
        "outline": 3,
        "shadow": 1,
        "alignment": 2,
        "margin_v": 140,
        "animation": "fade_segment",
        "contrast": 1.03,
        "saturation": 1.05,
    },
    "bold": {
        "font": "Inter Bold",
        "fallback_font": "Arial Bold",
        "fontsize": 80,
        "primary_color": "&H00FFFFFF",
        "outline_color": "&H00000000",
        "highlight_color": "&H0000FFFF",
        "highlight_scale": 120,
        "outline": 5,
        "shadow": 3,
        "alignment": 5,                     # center of screen
        "margin_v": 50,
        "animation": "scale_pop",
        "contrast": 1.10,
        "saturation": 1.15,
    },
    "minimal": {
        "font": "Inter",
        "fallback_font": "Arial",
        "fontsize": 48,
        "primary_color": "&H00CCCCCC",
        "outline_color": "&H00000000",
        "highlight_color": "&H00CCCCCC",
        "highlight_scale": 100,
        "outline": 2,
        "shadow": 0,
        "alignment": 2,
        "margin_v": 80,
        "animation": "typewriter",
        "contrast": 1.02,
        "saturation": 1.03,
    },
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def ffprobe_duration(filepath: str) -> float:
    """Get duration of a media file in seconds via ffprobe."""
    cmd = [
        FFPROBE, "-v", "quiet",
        "-print_format", "json",
        "-show_format",
        filepath,
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        info = json.loads(result.stdout)
        return float(info["format"]["duration"])
    except Exception:
        return 0.0


def ffprobe_video_size(filepath: str) -> Tuple[int, int]:
    """Get video width and height via ffprobe."""
    cmd = [
        FFPROBE, "-v", "quiet",
        "-print_format", "json",
        "-show_streams",
        "-select_streams", "v:0",
        filepath,
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        streams = json.loads(result.stdout)
        s = streams["streams"][0]
        return int(s["width"]), int(s["height"])
    except Exception:
        return SOURCE_W, SOURCE_H


def escape_ass_text(text: str) -> str:
    """Escape special characters for ASS subtitle format."""
    # ASS uses { } for override tags, so escape literal braces
    text = text.replace("\\", "\\\\")
    # Newlines
    text = text.replace("\n", "\\N")
    return text


def escape_ffmpeg_path(path: str) -> str:
    """Escape a Windows path for use inside FFmpeg filter strings.

    FFmpeg filter strings use : and \\ as special characters.
    On Windows we need to:
      - Replace backslashes with forward slashes
      - Escape colons (C:/ -> C\\:/)
    """
    p = path.replace("\\", "/")
    p = p.replace(":", "\\:")
    return p


def seconds_to_ass_time(seconds: float) -> str:
    """Convert seconds to ASS timestamp format: H:MM:SS.cc (centiseconds)."""
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = seconds % 60
    cs = int(round((s - int(s)) * 100))
    return f"{h}:{m:02d}:{int(s):02d}.{cs:02d}"


def load_transcript_for_clip(
    source_file: str,
    clip_start: float,
    clip_end: float,
    padding: float = 1.0,
) -> Optional[List[Dict[str, Any]]]:
    """Load cached transcript segments that overlap with the clip timerange.

    Returns a list of word dicts with timestamps adjusted to be clip-relative.
    The clip file has `padding` seconds of extra content before clip_start,
    so word timestamps are relative to the padded start (i.e., words at
    clip_start appear at time=padding in the clip file).
    """
    stem = Path(source_file).stem
    transcript_path = TRANSCRIPT_DIR / f"{stem}.json"

    if not transcript_path.exists():
        return None

    with open(transcript_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # The extracted clip file starts at padded_start = max(0, clip_start - padding)
    padded_start = max(0.0, clip_start - padding)

    words = []
    for seg in data.get("segments", []):
        for w in seg.get("words", []):
            w_start = w["start"]
            w_end = w["end"]
            # Check overlap with clip range (use padded range to catch edge words)
            if w_end > clip_start and w_start < clip_end:
                # Timestamps relative to the actual clip file start (padded_start)
                words.append({
                    "word": w["word"],
                    "start": max(0.0, w_start - padded_start),
                    "end": max(0.0, w_end - padded_start),
                    "confidence": w.get("confidence", 0.5),
                })

    return words if words else None


# Cache the whisper model at module level so we only load it once
_whisper_model = None
_whisper_model_size = None


def _get_whisper_model(model_size: str = "base"):
    """Load and cache whisper model (base for accuracy, loaded once)."""
    global _whisper_model, _whisper_model_size
    if _whisper_model is None or _whisper_model_size != model_size:
        import whisper
        print(f"    Loading whisper '{model_size}' model (one-time)...")
        _whisper_model = whisper.load_model(model_size)
        _whisper_model_size = model_size
    return _whisper_model


def retranscribe_clip(clip_path: str, model_size: str = "base") -> Optional[List[Dict[str, Any]]]:
    """Re-transcribe a short clip directly for drift-free word timestamps.

    By transcribing the short clip (10-35s) independently rather than relying
    on timestamps from a long source video, we eliminate cumulative drift that
    whisper accumulates over long audio files.

    Returns word-level timestamps relative to clip file start (0), or None on failure.
    Note: Uses openai-whisper (PyTorch), NOT faster-whisper (ctranslate2 segfaults).
    """
    try:
        import wave
        import numpy as np
    except ImportError:
        print("    [WARN] required packages not available, skipping subtitles")
        return None

    # First extract audio to WAV
    temp_wav = clip_path + ".tmp_audio.wav"
    try:
        result = subprocess.run(
            [FFMPEG, "-y", "-i", clip_path,
             "-vn", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1",
             temp_wav],
            capture_output=True, text=True, timeout=120,
        )
        if result.returncode != 0:
            print(f"    [WARN] Audio extraction failed")
            return None

        # Load WAV directly as numpy (bypass whisper's internal ffmpeg)
        with wave.open(temp_wav, 'rb') as wf:
            frames = wf.readframes(wf.getnframes())
            audio_np = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0

        model = _get_whisper_model(model_size)
        result = model.transcribe(audio_np, language="en", word_timestamps=True, verbose=False)

        words = []
        for seg in result.get("segments", []):
            for w in seg.get("words", []):
                words.append({
                    "word": w["word"].strip(),
                    "start": round(w["start"], 3),
                    "end": round(w["end"], 3),
                    "confidence": round(w.get("probability", 0.5), 3),
                })

        return words if words else None
    except Exception as e:
        print(f"    [WARN] Transcription failed: {e}")
        return None
    finally:
        if os.path.exists(temp_wav):
            os.remove(temp_wav)


# ---------------------------------------------------------------------------
# ASS subtitle generation
# ---------------------------------------------------------------------------

def generate_ass_subtitle(
    words: List[Dict[str, Any]],
    style_name: str,
    intro_offset: float,
    clip_duration: float,
) -> str:
    """Generate an ASS subtitle file content with animated word highlighting.

    All timestamps are offset by intro_offset to account for the intro card
    that gets prepended to the final video. Captions appear 0.15s BEFORE
    the audio for better perceived sync (industry best practice).
    """
    style = STYLES[style_name]
    animation_type = style["animation"]

    # Caption delay: small offset to fine-tune subtitle-to-speech sync.
    # Positive = subtitles appear slightly after whisper timestamp.
    CAPTION_DELAY = 0.10

    # Group words into display lines (roughly 5-7 words per line for readability)
    lines = _group_words_into_lines(words, max_words_per_line=6)

    # ASS header
    ass = f"""[Script Info]
Title: Lappie Shorts Subtitles
ScriptType: v4.00+
PlayResX: {OUTPUT_W}
PlayResY: {OUTPUT_H}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{style['font']},{style['fontsize']},{style['primary_color']},&H000000FF,{style['outline_color']},&H80000000,-1,0,0,0,100,100,0,0,1,{style['outline']},{style['shadow']},{style['alignment']},40,40,{style['margin_v']},1
Style: Fallback,{style['fallback_font']},{style['fontsize']},{style['primary_color']},&H000000FF,{style['outline_color']},&H80000000,-1,0,0,0,100,100,0,0,1,{style['outline']},{style['shadow']},{style['alignment']},40,40,{style['margin_v']},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    for line_words in lines:
        if not line_words:
            continue

        line_start = line_words[0]["start"] + intro_offset + CAPTION_DELAY
        line_end = line_words[-1]["end"] + intro_offset + CAPTION_DELAY

        # Don't show subtitles during intro or after outro starts
        if line_end <= intro_offset or line_start >= clip_duration + intro_offset:
            continue

        # Clamp: never start before intro ends
        line_start = max(intro_offset, line_start)

        start_ts = seconds_to_ass_time(line_start)
        end_ts = seconds_to_ass_time(line_end)

        if animation_type == "scale_pop":
            text = _build_scale_pop_line(line_words, style, intro_offset, CAPTION_DELAY)
        elif animation_type == "typewriter":
            text = _build_typewriter_line(line_words, style, intro_offset, CAPTION_DELAY)
        elif animation_type == "fade_segment":
            text = _build_fade_segment_line(line_words, style, intro_offset)
        else:
            text = _build_scale_pop_line(line_words, style, intro_offset, CAPTION_DELAY)

        ass += f"Dialogue: 0,{start_ts},{end_ts},Default,,0,0,0,,{text}\n"

    return ass


def _group_words_into_lines(
    words: List[Dict[str, Any]],
    max_words_per_line: int = 6,
) -> List[List[Dict[str, Any]]]:
    """Group words into subtitle lines, respecting timing gaps and word count."""
    if not words:
        return []

    lines = []
    current_line: List[Dict[str, Any]] = []

    for w in words:
        # Start new line if: too many words, or big gap from previous word
        if current_line:
            gap = w["start"] - current_line[-1]["end"]
            if len(current_line) >= max_words_per_line or gap > 0.8:
                lines.append(current_line)
                current_line = []

        current_line.append(w)

    if current_line:
        lines.append(current_line)

    return lines


def _build_scale_pop_line(
    line_words: List[Dict[str, Any]],
    style: Dict[str, Any],
    intro_offset: float,
    caption_delay: float = 0.30,
) -> str:
    """Build ASS text with per-word scale pop animation and color highlight."""
    highlight = style["highlight_color"]
    scale = style["highlight_scale"]
    parts = []

    for w in line_words:
        word_text = escape_ass_text(w["word"])
        # Timing relative to dialogue start (in milliseconds for \t tag)
        # We compute absolute times, then make them relative to the line start
        abs_start_ms = int((w["start"] + intro_offset + caption_delay) * 1000)
        abs_end_ms = int((w["end"] + intro_offset + caption_delay) * 1000)
        line_start_ms = int((line_words[0]["start"] + intro_offset + caption_delay) * 1000)

        rel_start = abs_start_ms - line_start_ms
        rel_end = abs_end_ms - line_start_ms

        # Before highlight: normal color; during word: yellow + scale; after: normal
        tag = (
            f"{{\\t({rel_start},{rel_start},\\c{highlight}\\fscx{scale}\\fscy{scale})"
            f"\\t({rel_end},{rel_end},\\c{style['primary_color']}\\fscx100\\fscy100)}}"
        )
        parts.append(f"{tag}{word_text}")

    return " ".join(parts)


def _build_typewriter_line(
    line_words: List[Dict[str, Any]],
    style: Dict[str, Any],
    intro_offset: float,
    caption_delay: float = 0.30,
) -> str:
    """Build ASS text with typewriter reveal effect (words appear one at a time)."""
    parts = []
    line_start_ms = int((line_words[0]["start"] + intro_offset + caption_delay) * 1000)

    for w in line_words:
        word_text = escape_ass_text(w["word"])
        abs_start_ms = int((w["start"] + intro_offset + caption_delay) * 1000)
        rel_start = abs_start_ms - line_start_ms

        # Word is invisible (alpha FF) until its time, then fades in quickly
        tag = (
            f"{{\\alpha&HFF&\\t({rel_start},{rel_start + 50},\\alpha&H00&)}}"
        )
        parts.append(f"{tag}{word_text}")

    return " ".join(parts)


def _build_fade_segment_line(
    line_words: List[Dict[str, Any]],
    style: Dict[str, Any],
    intro_offset: float,
) -> str:
    """Build ASS text with a simple fade-in for the whole segment."""
    text = " ".join(escape_ass_text(w["word"]) for w in line_words)
    # Fade in over 150ms, fade out over 150ms
    return f"{{\\fad(150,150)}}{text}"


# ---------------------------------------------------------------------------
# FFmpeg filtergraph builder
# ---------------------------------------------------------------------------

def build_filtergraph(
    source_w: int,
    source_h: int,
    clip_duration: float,
    ass_path: str,
    style_name: str,
    cta_text: str = "Follow for more",
) -> str:
    """Build FFmpeg complex filtergraph for polished vertical shorts.

    Optimized for speed on CPU (no zoompan, no reverse).

    Inputs:
      [0:v] = source clip video
      [0:a] = source clip audio
      [1:a] = transition whoosh
      [2:a] = intro bass hit
      [3:a] = outro notification ding

    Flow:
      1. Crop 9:16 + scale 103% + color grade + Ken Burns drift crop -> [main_v]
      2. First frame -> blur + darken -> intro card (no text) -> [intro_v]
      3. First frame -> blur + darken -> CTA text -> [outro_v]
      4. Concat + fade transitions -> [cat_v]
      5. Progress bar + subtitles -> [final_v]
      6. Audio: faded clip + SFX mix -> [final_a]
    """
    style = STYLES[style_name]

    # --- Crop to 9:16 from center ---
    crop_w = int(source_h * 9 / 16)
    crop_h = source_h
    crop_x = f"(iw-{crop_w})/2"

    ass_escaped = escape_ffmpeg_path(ass_path)
    cta_safe = cta_text.replace("'", "\u2019").replace(":", " -")

    font = style["fallback_font"]
    contrast = style["contrast"]
    saturation = style["saturation"]

    # Ken Burns: scale to 103%, then drift-crop to exact output size
    kb_w = int(OUTPUT_W * 1.03)
    kb_h = int(OUTPUT_H * 1.03)
    drift_px = kb_w - OUTPUT_W  # ~32px total drift

    intro_frames = int(INTRO_DURATION * OUTPUT_FPS)
    outro_frames = int(OUTRO_DURATION * OUTPUT_FPS)
    total_dur = INTRO_DURATION + clip_duration + OUTRO_DURATION

    filters = []

    # === VIDEO ===

    # Decode once, crop to 9:16, scale to output size, then split for reuse
    filters.append(
        f"[0:v]fps={OUTPUT_FPS},"
        f"crop={crop_w}:{crop_h}:{crop_x}:0,"
        f"scale={OUTPUT_W}:{OUTPUT_H}:flags=lanczos,"
        f"eq=contrast={contrast}:saturation={saturation}"
        f"[decoded]"
    )

    # Split decoded stream: one for main content, one for intro/outro card
    filters.append(f"[decoded]split=2[for_main][for_card]")

    # Main content: Ken Burns drift + zoom punch on hook (first 0.5s)
    # Zoom punch: 1.08x in first 0.1s, ease back to 1.0x by 0.5s
    # Combined with Ken Burns drift via crop expressions
    # zoom(t) = 1 + 0.08*max(0, 1 - t/0.5) for first 0.5s, then 1.0
    # Ken Burns x-drift over full duration
    # Net scale for crop: scale up by 3% for KB, zoom punch adds up to 8% more
    hook_zoom_w = int(OUTPUT_W * 1.08)
    hook_zoom_h = int(OUTPUT_H * 1.08)
    filters.append(
        f"[for_main]scale={hook_zoom_w}:{hook_zoom_h}:flags=fast_bilinear,"
        f"crop={OUTPUT_W}:{OUTPUT_H}"
        f":x='(iw-{OUTPUT_W})/2+{drift_px}*t/{clip_duration:.2f}'"
        f":y='(ih-{OUTPUT_H})/2',"
        f"fade=t=in:st=0:d=0.3,"
        f"fade=t=out:st={max(0, clip_duration - 0.3):.2f}:d=0.3"
        f"[main_v]"
    )

    # Card: take first frame, loop for intro+outro, blur+darken, then split
    card_total_frames = intro_frames + outro_frames
    filters.append(
        f"[for_card]trim=start_frame=0:end_frame=1,"
        f"loop=loop={card_total_frames}:size=1:start=0,"
        f"setpts=PTS-STARTPTS,fps={OUTPUT_FPS},"
        f"boxblur=luma_radius=20:luma_power=2,"
        f"eq=brightness=-0.25:contrast=0.85"
        f"[card_all]"
    )
    filters.append(f"[card_all]split=2[card_intro][card_outro]")

    # Intro: first N frames of card, fade from black
    filters.append(
        f"[card_intro]trim=start_frame=0:end_frame={intro_frames},"
        f"setpts=PTS-STARTPTS,"
        f"fade=t=in:st=0:d=0.5,"
        f"fade=t=out:st={INTRO_DURATION - 0.3:.2f}:d=0.3"
        f"[intro_v]"
    )

    # Outro: remaining frames of card + CTA text
    filters.append(
        f"[card_outro]trim=start_frame={intro_frames}:end_frame={card_total_frames},"
        f"setpts=PTS-STARTPTS,"
        f"drawtext=text='{cta_safe}'"
        f":fontfile='':fontcolor=white:fontsize=44:font='{font}'"
        f":x=(w-text_w)/2:y=(h-text_h)/2"
        f":borderw=2:bordercolor=black:alpha='min(1\\,t/0.3)',"
        f"fade=t=in:st=0:d=0.3,"
        f"fade=t=out:st={OUTRO_DURATION - 0.4:.2f}:d=0.4"
        f"[outro_v]"
    )

    # Concat all three
    filters.append(
        f"[intro_v][main_v][outro_v]concat=n=3:v=1:a=0[cat_v]"
    )

    # Progress bar: thin accent bar at bottom, fills left-to-right
    bar_color = "0x00ccff@0.85"
    filters.append(
        f"[cat_v]drawbox="
        f"x=0:y=ih-4"
        f":w='iw*(t/{total_dur:.2f})'"
        f":h=4:color={bar_color}:t=fill"
        f"[bar_v]"
    )

    # Burn ASS subtitles
    filters.append(
        f"[bar_v]ass='{ass_escaped}'[final_v]"
    )

    # === AUDIO ===

    # Normalize loudness (EBU R128) then fade
    audio_fade_out = max(0, clip_duration - 0.5)
    filters.append(
        f"[0:a]loudnorm=I=-16:TP=-1.5:LRA=11,"
        f"afade=t=in:st=0:d=0.3,"
        f"afade=t=out:st={audio_fade_out:.2f}:d=0.5"
        f"[main_a]"
    )
    filters.append(f"aevalsrc=0:d={INTRO_DURATION}:s=44100:c=stereo[intro_s]")
    filters.append(f"aevalsrc=0:d={OUTRO_DURATION}:s=44100:c=stereo[outro_s]")
    filters.append(f"[intro_s][main_a][outro_s]concat=n=3:v=0:a=1[cat_a]")

    # SFX: whoosh at intro->content boundary
    whoosh_ms = int((INTRO_DURATION - 0.15) * 1000)
    filters.append(f"[1:a]adelay={whoosh_ms}|{whoosh_ms},volume=0.3[wh]")
    filters.append(f"[wh]apad=whole_dur={total_dur:.2f}[whp]")

    # SFX: bass hit early in intro
    filters.append(f"[2:a]adelay=300|300,volume=0.4[bs]")
    filters.append(f"[bs]apad=whole_dur={total_dur:.2f}[bsp]")

    # SFX: ding at outro start
    ding_ms = int((INTRO_DURATION + clip_duration + 0.2) * 1000)
    filters.append(f"[3:a]adelay={ding_ms}|{ding_ms},volume=0.25[dg]")
    filters.append(f"[dg]apad=whole_dur={total_dur:.2f}[dgp]")

    # Mix all audio
    filters.append(
        f"[cat_a][whp][bsp][dgp]amix=inputs=4:duration=first:dropout_transition=0[final_a]"
    )

    return ";\n".join(filters)


# ---------------------------------------------------------------------------
# Main polishing pipeline
# ---------------------------------------------------------------------------

def get_meaningful_name(clip: Dict[str, Any], clip_index: int) -> str:
    """Generate a meaningful output filename from clip metadata."""
    tags = clip.get("tags", [])
    score = int(clip.get("quality_score", 0) * 100)
    duration = int(clip.get("duration", 0))

    # Build a short tag string
    tag_str = "_".join(tags[:2]) if tags else "clip"
    # Clean tag string for filesystem
    tag_str = re.sub(r'[^a-zA-Z0-9_-]', '', tag_str)

    return f"short_{clip_index:03d}_q{score}_{tag_str}_{duration}s.mp4"


def polish_clip(
    clip: Dict[str, Any],
    clip_index: int,
    input_dir: str,
    output_dir: str,
    style_name: str,
    temp_dir: str,
) -> Optional[Dict[str, Any]]:
    """Polish a single clip. Returns metadata dict on success, None on failure."""
    extracted_file = clip.get("extracted_file", "")
    if not extracted_file:
        print(f"  [SKIP] No extracted_file for clip {clip_index}")
        return None

    clip_path = os.path.join(input_dir, extracted_file)
    if not os.path.exists(clip_path):
        print(f"  [SKIP] File not found: {clip_path}")
        return None

    output_name = get_meaningful_name(clip, clip_index)
    output_path = os.path.join(output_dir, output_name)

    print(f"  [{clip_index:03d}] Processing: {extracted_file}")

    # Get clip info
    clip_duration = ffprobe_duration(clip_path)
    if clip_duration <= 0:
        print(f"    [WARN] Could not determine duration, skipping")
        return None

    if clip_duration < 1.0:
        print(f"    [WARN] Clip too short ({clip_duration:.1f}s), skipping")
        return None

    source_w, source_h = ffprobe_video_size(clip_path)
    print(f"    Source: {source_w}x{source_h}, {clip_duration:.1f}s")

    # --- Get word-level transcript ---
    # ALWAYS re-transcribe the short clip directly for drift-free timestamps.
    # Whisper timestamps from a 15+ minute source video accumulate drift;
    # transcribing just the 10-35s clip gives precise, zero-drift timings.
    print(f"    Transcribing clip for precise subtitle timing...")
    words = retranscribe_clip(clip_path, model_size="base")
    if words:
        print(f"    Transcribed {len(words)} words (drift-free)")
    else:
        # Fallback: use mapped timestamps from full-video transcript
        print(f"    Direct transcription failed, falling back to cached transcript")
        source_file = clip.get("source_file", "")
        clip_start = clip.get("start", 0.0)
        clip_end = clip.get("end", clip_start + clip_duration)
        words = load_transcript_for_clip(source_file, clip_start, clip_end)
        if words:
            print(f"    Loaded {len(words)} words from cached transcript (may have drift)")
        else:
            print(f"    No transcript available, proceeding without subtitles")
            words = []

    # --- Generate ASS subtitle file ---
    ass_path = os.path.join(temp_dir, f"clip_{clip_index:03d}.ass")
    ass_content = generate_ass_subtitle(
        words=words,
        style_name=style_name,
        intro_offset=INTRO_DURATION,
        clip_duration=clip_duration,
    )
    with open(ass_path, "w", encoding="utf-8") as f:
        f.write(ass_content)

    # --- Build filtergraph ---
    filtergraph = build_filtergraph(
        source_w=source_w,
        source_h=source_h,
        clip_duration=clip_duration,
        ass_path=ass_path,
        style_name=style_name,
    )

    # Write filtergraph to temp file (avoids command-line length limits on Windows)
    fg_path = os.path.join(temp_dir, f"clip_{clip_index:03d}_fg.txt")
    with open(fg_path, "w", encoding="utf-8") as f:
        f.write(filtergraph)

    # --- Sound effect generation via lavfi ---
    # Input 1: Transition whoosh -- richer layered sweep (400Hz + 800Hz)
    # Two sine waves mixed for a fuller whoosh sound
    whoosh_input = (
        "sine=frequency=400:duration=0.3[w1];"
        "sine=frequency=800:duration=0.3[w2];"
        "[w1][w2]amix=inputs=2:duration=first,"
        "afade=t=in:st=0:d=0.05,"
        "afade=t=out:st=0.1:d=0.2,"
        "aformat=channel_layouts=stereo"
    )

    # Input 2: Intro bass hit -- low 80Hz sine with fast envelope
    bass_input = (
        "sine=frequency=80:duration=0.15,"
        "afade=t=in:st=0:d=0.01,"
        "afade=t=out:st=0.02:d=0.13,"
        "volume=2.0,"
        "aformat=channel_layouts=stereo"
    )

    # Input 3: Outro notification ding -- 1200Hz with exponential decay
    ding_input = (
        "sine=frequency=1200:duration=0.2,"
        "afade=t=out:st=0.02:d=0.18,"
        "volume=1.5,"
        "aformat=channel_layouts=stereo"
    )

    # --- Build FFmpeg command ---
    cmd = [
        FFMPEG, "-y",
        # Input 0: the clip
        "-i", clip_path,
        # Input 1: layered transition whoosh
        "-f", "lavfi", "-i", whoosh_input,
        # Input 2: intro bass hit
        "-f", "lavfi", "-i", bass_input,
        # Input 3: outro notification ding
        "-f", "lavfi", "-i", ding_input,
        # Complex filtergraph from file
        "-filter_complex_script", fg_path,
        # Map outputs
        "-map", "[final_v]",
        "-map", "[final_a]",
        # Video encoding: H.264, CPU, CRF 20
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", str(CRF),
        "-pix_fmt", "yuv420p",
        # Audio encoding
        "-c:a", "aac",
        "-b:a", AUDIO_BITRATE,
        "-ar", "44100",
        # Output
        "-movflags", "+faststart",
        "-shortest",
        output_path,
    ]

    print(f"    Encoding polished clip...")
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=600,  # 10 min max per clip
        )
        if result.returncode != 0:
            print(f"    [ERROR] FFmpeg failed (exit {result.returncode})")
            # Print last few lines of stderr for debugging
            stderr_lines = result.stderr.strip().split("\n")
            for line in stderr_lines[-10:]:
                print(f"      {line}")
            return None
    except subprocess.TimeoutExpired:
        print(f"    [ERROR] FFmpeg timed out after 600s")
        return None
    except Exception as e:
        print(f"    [ERROR] {e}")
        return None

    # Verify output exists and has reasonable size
    if not os.path.exists(output_path):
        print(f"    [ERROR] Output file was not created")
        return None

    output_size = os.path.getsize(output_path)
    if output_size < 10000:  # less than 10KB is suspicious
        print(f"    [WARN] Output file suspiciously small ({output_size} bytes)")

    output_duration = ffprobe_duration(output_path)
    print(f"    -> {output_name} ({output_duration:.1f}s, {output_size / 1024 / 1024:.1f}MB)")

    return {
        **clip,
        "polished_file": output_name,
        "polished_path": os.path.abspath(output_path),
        "polished_duration": round(output_duration, 2),
        "polished_size_bytes": output_size,
        "style": style_name,
    }


def main():
    global FFMPEG, FFPROBE, TRANSCRIPT_DIR

    parser = argparse.ArgumentParser(
        description="Polish raw clips into story-ready vertical shorts"
    )
    parser.add_argument(
        "--input-dir",
        required=True,
        help="Directory containing raw clips and manifest.json",
    )
    parser.add_argument(
        "--output-dir",
        required=True,
        help="Output directory for polished clips",
    )
    parser.add_argument(
        "--clip",
        default=None,
        help="Process only a single clip by index prefix (e.g., '001')",
    )
    parser.add_argument(
        "--style",
        default="pop",
        choices=list(STYLES.keys()),
        help="Subtitle/grade style (default: pop)",
    )
    parser.add_argument(
        "--ffmpeg",
        default=None,
        help=f"Path to ffmpeg binary (default: {FFMPEG})",
    )
    parser.add_argument(
        "--transcript-dir",
        default=None,
        help="Override transcript cache directory",
    )
    args = parser.parse_args()

    if args.ffmpeg:
        FFMPEG = args.ffmpeg
    # Derive ffprobe from ffmpeg path
    ffmpeg_dir = os.path.dirname(FFMPEG)
    FFPROBE = os.path.join(ffmpeg_dir, "ffprobe.exe") if ffmpeg_dir else "ffprobe"

    if args.transcript_dir:
        TRANSCRIPT_DIR = Path(args.transcript_dir)

    input_dir = args.input_dir
    output_dir = args.output_dir

    # --- Load manifest ---
    manifest_path = os.path.join(input_dir, "manifest.json")
    if not os.path.exists(manifest_path):
        print(f"Error: manifest.json not found in {input_dir}")
        sys.exit(1)

    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest_data = json.load(f)

    clips = manifest_data.get("clips", [])
    if not clips:
        print("No clips found in manifest.json")
        sys.exit(1)

    # Filter to single clip if requested
    if args.clip:
        prefix = args.clip
        clips = [
            c for c in clips
            if c.get("extracted_file", "").startswith(prefix)
        ]
        if not clips:
            print(f"No clip found matching prefix '{prefix}'")
            sys.exit(1)

    print(f"Polishing {len(clips)} clip(s) with style '{args.style}'")
    print(f"  Input:  {os.path.abspath(input_dir)}")
    print(f"  Output: {os.path.abspath(output_dir)}")
    print()

    os.makedirs(output_dir, exist_ok=True)

    # Create temp directory for intermediate files (ASS subs, filtergraph scripts)
    temp_dir = os.path.join(output_dir, ".polish_temp")
    os.makedirs(temp_dir, exist_ok=True)

    polished = []
    failed = 0

    for i, clip in enumerate(clips, 1):
        result = polish_clip(
            clip=clip,
            clip_index=i,
            input_dir=input_dir,
            output_dir=output_dir,
            style_name=args.style,
            temp_dir=temp_dir,
        )
        if result:
            polished.append(result)
        else:
            failed += 1
        print()

    # --- Write polished manifest ---
    polished_manifest = {
        "total_clips": len(polished),
        "style": args.style,
        "clips": polished,
    }

    polished_manifest_path = os.path.join(output_dir, "polished_manifest.json")
    with open(polished_manifest_path, "w", encoding="utf-8") as f:
        json.dump(polished_manifest, f, indent=2)

    # --- Summary ---
    print("=" * 60)
    print(f"Polishing complete!")
    print(f"  Polished: {len(polished)} clip(s)")
    if failed:
        print(f"  Failed:   {failed} clip(s)")

    if polished:
        total_dur = sum(c.get("polished_duration", 0) for c in polished)
        total_size = sum(c.get("polished_size_bytes", 0) for c in polished)
        print(f"  Total duration: {total_dur:.0f}s ({total_dur / 60:.1f} min)")
        print(f"  Total size:     {total_size / 1024 / 1024:.1f} MB")

    print(f"  Manifest: {polished_manifest_path}")
    print()

    # Clean up temp dir (optional -- keep for debugging)
    # import shutil; shutil.rmtree(temp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
