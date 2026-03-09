#!/usr/bin/env python3
"""
Lappie Shorts — End-to-End Streaming Pipeline

Processes videos one at a time. For each video:
  1. Extract audio (cached)
  2. Transcribe with whisper base model (cached)
  3. Score & find clip boundaries
  4. For each clip: extract raw → polish immediately → READY TO POST

Polished clips appear in the output folder as they're finished.
No need to wait for the full run — grab and post as they appear.

Usage:
    python stream_pipeline.py \
        --input-dir "F:/Work/Lappie AI/DJI OSMO/2026/March/09.03.2026" \
        --raw-dir "./output/post-main" \
        --polished-dir "./output/polished-main" \
        --model base
"""

import argparse
import io
import json
import os
import sys
import subprocess
import time

# Force UTF-8 stdout on Windows to handle non-ASCII transcript text
if sys.stdout.encoding != "utf-8":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

import wave
import numpy as np
from pathlib import Path
from dataclasses import dataclass, asdict
from typing import List, Optional

# Add scripts dir to path so we can import polish_clips
SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import polish_clips

# --- Configuration -----------------------------------------------------------

MIN_SILENCE_GAP = 2.0           # Seconds of silence to split segments
MIN_CLIP_DURATION = 10.0        # Minimum clip duration (seconds)
MAX_CLIP_DURATION = 35.0        # Maximum clip duration (seconds) — ideal for shorts/reels
QUALITY_THRESHOLD = 0.35        # Minimum quality score to extract
PADDING_SECONDS = 1.0           # Extra seconds before/after each clip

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


HOOK_KEYWORDS = [
    "did you know", "here's the thing", "what if", "imagine",
    "listen", "watch this", "check this out", "so basically",
    "the problem is", "let me show you", "this is how",
    "you won't believe", "stop", "wait", "look",
]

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
    hook_score: float
    tags: List[str]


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


def score_hook(segments: List[Segment]) -> float:
    """Score the first 3 seconds of a clip for hook strength."""
    if not segments:
        return 0.0

    clip_start = segments[0].start
    hook_end = clip_start + 3.0

    hook_words = []
    hook_text = ""
    for seg in segments:
        if seg.start >= hook_end:
            break
        for w in seg.words:
            if w.start < hook_end:
                hook_words.append(w)
        if seg.start < hook_end:
            hook_text += " " + seg.text

    hook_text = hook_text.strip().lower()

    if not hook_text:
        return 0.0

    score = 0.0

    if "?" in hook_text:
        score += 0.3

    if "!" in hook_text:
        score += 0.15

    hook_kw_count = sum(1 for kw in HOOK_KEYWORDS if kw in hook_text)
    score += min(hook_kw_count * 0.2, 0.4)

    if hook_words:
        hook_duration = min(3.0, hook_words[-1].end - hook_words[0].start)
        if hook_duration > 0:
            hook_word_rate = len(hook_words) / hook_duration
            if hook_word_rate > 2.5:
                score += 0.15

    if hook_words and hook_words[0].start - clip_start < 0.5:
        score += 0.1

    return min(round(score, 3), 1.0)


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
    hook = score_hook(segments)

    tags = []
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
    if hook > 0.4:
        tags.append("strong-hook")

    quality = (
        0.15 * speech_density +
        0.10 * avg_conf +
        0.10 * min(word_rate / 3.0, 1) +
        0.15 * laughter +
        0.15 * emotion +
        0.10 * (1 - filler) +
        0.25 * hook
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
        hook_score=round(hook, 3),
        tags=tags,
    )


def group_into_clips(segments: List[Segment]) -> List[List[Segment]]:
    if not segments:
        return []

    clips = []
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


# --- Pipeline Steps ----------------------------------------------------------

def extract_audio(video_path: str, audio_path: str, ffmpeg: str) -> bool:
    try:
        result = subprocess.run(
            [ffmpeg, "-y", "-i", video_path,
             "-vn", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1",
             audio_path],
            capture_output=True, text=True, timeout=1200,
        )
        return result.returncode == 0
    except Exception as e:
        print(f"    Audio extraction error: {e}")
        return False


def transcribe(audio_path: str, model_size: str) -> List[Segment]:
    import whisper

    model = whisper.load_model(model_size)

    # Load WAV directly to avoid whisper's internal ffmpeg dependency
    with wave.open(audio_path, 'rb') as wf:
        frames = wf.readframes(wf.getnframes())
        audio_np = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0

    result = model.transcribe(audio_np, language="en", word_timestamps=True, verbose=False)

    segments = []
    for i, seg in enumerate(result["segments"]):
        words = []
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
    source_path: str, start: float, end: float,
    output_path: str, ffmpeg: str,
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
    except Exception as e:
        print(f"    Clip extraction error: {e}")
        return False


# --- Main Streaming Pipeline -------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Lappie Shorts — End-to-End Streaming Pipeline"
    )
    parser.add_argument("--input-dir", required=True,
                        help="Directory containing source video files")
    parser.add_argument("--raw-dir", default="./output/post-main",
                        help="Output directory for raw extracted clips")
    parser.add_argument("--polished-dir", default="./output/polished-main",
                        help="Output directory for polished clips (ready to post)")
    parser.add_argument("--ffmpeg", default="D:/FFMPEG/bin/ffmpeg.exe")
    parser.add_argument("--ffprobe", default="D:/FFMPEG/bin/ffprobe.exe")
    parser.add_argument("--model", default="base",
                        help="Whisper model size (base recommended for accuracy)")
    parser.add_argument("--style", default="pop",
                        help="Polish style: pop, clean, bold, minimal")
    parser.add_argument("--quality-threshold", type=float, default=QUALITY_THRESHOLD)
    parser.add_argument("--cache-dir", default="./analysis")
    # Allow resuming from where we left off
    parser.add_argument("--skip-existing", action="store_true", default=True,
                        help="Skip clips that already exist in polished-dir")
    args = parser.parse_args()

    os.makedirs(args.raw_dir, exist_ok=True)
    os.makedirs(args.polished_dir, exist_ok=True)
    os.makedirs(os.path.join(args.cache_dir, "audio"), exist_ok=True)
    os.makedirs(os.path.join(args.cache_dir, "transcripts"), exist_ok=True)

    # Temp dir for ASS subtitles and filtergraph files
    temp_dir = os.path.join(args.polished_dir, ".polish_temp")
    os.makedirs(temp_dir, exist_ok=True)

    # Configure polish_clips module
    polish_clips.FFMPEG = args.ffmpeg
    polish_clips.FFPROBE = args.ffprobe
    polish_clips.TRANSCRIPT_DIR = Path(args.cache_dir) / "transcripts"

    # Collect video files (skip LRF)
    video_files = []
    for f in sorted(os.listdir(args.input_dir)):
        if f.upper().endswith(('.MP4', '.MOV', '.MKV', '.AVI')) and not f.upper().endswith('.LRF'):
            video_files.append(os.path.join(args.input_dir, f))

    print(f"{'='*60}")
    print(f"LAPPIE SHORTS — STREAMING PIPELINE")
    print(f"{'='*60}")
    print(f"Videos:    {len(video_files)}")
    print(f"Raw:       {os.path.abspath(args.raw_dir)}")
    print(f"Polished:  {os.path.abspath(args.polished_dir)}")
    print(f"Model:     {args.model}")
    print(f"Style:     {args.style}")
    print(f"Threshold: {args.quality_threshold}")
    print(f"{'='*60}")
    print()
    print(f"Polished clips appear in: {os.path.abspath(args.polished_dir)}")
    print(f"Grab them as they appear — no need to wait for the full run!")
    print()

    clip_counter = 0
    polished_counter = 0
    all_clips = []
    all_polished = []
    pipeline_start = time.time()

    for vi, video_path in enumerate(video_files, 1):
        filename = os.path.basename(video_path)
        file_size_gb = os.path.getsize(video_path) / 1e9
        stem = Path(filename).stem

        print(f"\n{'='*60}")
        print(f"[{vi}/{len(video_files)}] {filename} ({file_size_gb:.1f} GB)")
        print(f"{'='*60}")

        # -- Step 1: Extract audio (cached) --
        audio_path = os.path.join(args.cache_dir, "audio", f"{stem}.wav")
        if os.path.exists(audio_path) and os.path.getsize(audio_path) > 0:
            print(f"  Audio: cached")
        else:
            print(f"  Extracting audio...")
            t0 = time.time()
            if not extract_audio(video_path, audio_path, args.ffmpeg):
                print(f"  FAILED — skipping this video")
                continue
            print(f"  Audio extracted ({time.time()-t0:.0f}s)")

        # -- Step 2: Transcribe (cached) --
        transcript_path = os.path.join(args.cache_dir, "transcripts", f"{stem}.json")
        if os.path.exists(transcript_path):
            print(f"  Transcript: cached ({args.model})")
            with open(transcript_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            segments = [
                Segment(id=s["id"], start=s["start"], end=s["end"], text=s["text"],
                         words=[Word(**w) for w in s["words"]])
                for s in data["segments"]
            ]
        else:
            print(f"  Transcribing with '{args.model}' model...")
            t0 = time.time()
            segments = transcribe(audio_path, args.model)
            elapsed = time.time() - t0

            # Cache transcript with model info
            transcript_data = {
                "source_file": filename,
                "model": args.model,
                "segments": [
                    {"id": s.id, "start": s.start, "end": s.end, "text": s.text,
                     "words": [asdict(w) for w in s.words]}
                    for s in segments
                ],
            }
            with open(transcript_path, "w", encoding="utf-8") as f:
                json.dump(transcript_data, f, indent=2, ensure_ascii=False)

            audio_duration = segments[-1].end if segments else 0
            print(f"  Transcribed: {len(segments)} segments in {elapsed:.0f}s "
                  f"({audio_duration:.0f}s audio)")

        # -- Step 3: Score & find clips --
        clip_groups = group_into_clips(segments)
        qualifying = []
        for group in clip_groups:
            scored = score_clip_group(group, filename)
            if scored and scored.quality_score >= args.quality_threshold:
                qualifying.append(scored)

        print(f"  Found {len(clip_groups)} speech groups, {len(qualifying)} qualify")

        # -- Step 4: Extract + Polish each clip immediately --
        clips_from_this_video = 0
        for scored in qualifying:
            clip_counter += 1
            clips_from_this_video += 1

            # Build raw clip filename
            start_m = int(scored.start // 60)
            start_s = int(scored.start % 60)
            tag_str = "_".join(scored.tags[:2]) if scored.tags else "clip"
            q_pct = int(scored.quality_score * 100)
            raw_name = f"{clip_counter:03d}_q{q_pct}_{tag_str}_{stem}_{start_m}m{start_s:02d}s.mp4"
            raw_path = os.path.join(args.raw_dir, raw_name)

            print(f"\n  --- Clip {clip_counter} "
                  f"[q={scored.quality_score:.2f}, {scored.duration:.0f}s, "
                  f"{', '.join(scored.tags)}] ---")
            print(f"      \"{scored.text[:80]}...\"")

            # 4a: Extract raw clip
            t0 = time.time()
            success = extract_clip_video(
                video_path, scored.start, scored.end,
                raw_path, args.ffmpeg,
            )

            if not success:
                print(f"      FAILED to extract raw clip")
                continue

            raw_size = os.path.getsize(raw_path) / 1e6
            print(f"      Raw: {raw_name} ({raw_size:.1f}MB, {time.time()-t0:.0f}s)")

            scored_dict = asdict(scored)
            scored_dict["extracted_file"] = raw_name
            all_clips.append(scored_dict)

            # 4b: Polish immediately
            polished_counter += 1

            # Check if polished version already exists (for resume support)
            polished_name = polish_clips.get_meaningful_name(scored_dict, polished_counter)
            polished_path = os.path.join(args.polished_dir, polished_name)
            if args.skip_existing and os.path.exists(polished_path):
                print(f"      Polished: already exists, skipping")
                all_polished.append({
                    **scored_dict,
                    "polished_file": polished_name,
                })
                continue

            t0 = time.time()
            result = polish_clips.polish_clip(
                clip=scored_dict,
                clip_index=polished_counter,
                input_dir=args.raw_dir,
                output_dir=args.polished_dir,
                style_name=args.style,
                temp_dir=temp_dir,
            )

            if result:
                polish_time = time.time() - t0
                polished_size = result.get("polished_size_bytes", 0) / 1e6
                polished_dur = result.get("polished_duration", 0)
                all_polished.append(result)

                elapsed_total = time.time() - pipeline_start
                print(f"      *** READY TO POST: {result['polished_file']} "
                      f"({polished_dur:.0f}s, {polished_size:.1f}MB, "
                      f"polished in {polish_time:.0f}s) ***")
                print(f"      [{polished_counter} polished | "
                      f"{len(video_files) - vi} videos remaining | "
                      f"{elapsed_total/60:.0f}min elapsed]")
            else:
                print(f"      Polish FAILED — raw clip still available")

            # Update manifests after every clip
            _write_manifest(args.raw_dir, all_clips, "running")
            _write_polished_manifest(args.polished_dir, all_polished, "running")

        print(f"\n  Video {vi} done: {clips_from_this_video} clips")

    # Final summary
    _write_manifest(args.raw_dir, all_clips, "complete")
    _write_polished_manifest(args.polished_dir, all_polished, "complete")

    total_duration = sum(c["duration"] for c in all_clips)
    elapsed_total = time.time() - pipeline_start

    print(f"\n{'='*60}")
    print(f"PIPELINE COMPLETE")
    print(f"{'='*60}")
    print(f"Videos processed: {len(video_files)}")
    print(f"Raw clips:        {len(all_clips)} in {os.path.abspath(args.raw_dir)}")
    print(f"Polished clips:   {len(all_polished)} in {os.path.abspath(args.polished_dir)}")
    print(f"Total content:    {total_duration:.0f}s ({total_duration/60:.1f} min)")
    print(f"Total time:       {elapsed_total/60:.1f} min")
    print(f"{'='*60}")


def _write_manifest(output_dir, clips, status):
    manifest = {
        "total_clips": len(clips),
        "clips": clips,
        "pipeline_status": status,
        "last_updated": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    with open(os.path.join(output_dir, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=2)


def _write_polished_manifest(output_dir, polished, status):
    manifest = {
        "total_polished": len(polished),
        "polished": polished,
        "pipeline_status": status,
        "last_updated": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    with open(os.path.join(output_dir, "polished_manifest.json"), "w") as f:
        json.dump(manifest, f, indent=2)


if __name__ == "__main__":
    main()
