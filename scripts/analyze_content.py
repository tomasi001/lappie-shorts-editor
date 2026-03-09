#!/usr/bin/env python3
"""
Lappie Shorts — Intelligent Content Analyzer

Processes long-form video files to identify high-interest segments:
1. Extracts audio from each video
2. Transcribes with word-level timestamps via faster-whisper
3. Identifies coherent speech sections (filters silence/dead air)
4. Scores segments by discussion quality, emotion, and laughter
5. Outputs a curated list of high-interest clips

Usage:
    python analyze_content.py --input-dir "G:/DCIM/DJI_001" --output-dir "D:/Projects/lappie-shorts-editor/analysis"
    python analyze_content.py --input-file "G:/DCIM/DJI_001/DJI_20260309114003_0001_D.MP4" --output-dir "./analysis"
"""

import argparse
import json
import os
import sys
import re
import subprocess
import tempfile
import time
from pathlib import Path
from dataclasses import dataclass, asdict
from typing import List, Optional, Tuple

# ─── Configuration ───────────────────────────────────────────────────────────

_WHISPER_MODEL = "medium"  # "large-v3" for quality, "medium" for speed
_QUALITY_THRESHOLD = 0.4  # 0-1 threshold for quality discussion
LANGUAGE = "en"
MIN_SPEECH_DURATION = 3.0       # Minimum seconds of speech to consider a segment
MIN_SILENCE_GAP = 2.0           # Seconds of silence to split segments
MIN_CLIP_DURATION = 15.0        # Minimum clip duration in seconds
MAX_CLIP_DURATION = 35.0        # Maximum clip duration — ideal for shorts/reels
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
FILLER_WORDS = [
    "um", "uh", "like", "you know", "i mean", "so", "yeah",
    "basically", "actually", "literally", "right",
]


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
    speech_density: float       # Ratio of speech time to total time
    avg_confidence: float       # Average transcription confidence
    word_rate: float            # Words per second (engagement proxy)
    laughter_score: float       # 0-1 laughter presence
    emotion_score: float        # 0-1 emotional intensity
    filler_ratio: float         # Ratio of filler words (lower = better)
    quality_score: float        # Overall composite score 0-1
    segment_count: int
    tags: List[str]             # Detected qualities


# ─── FFmpeg helpers ──────────────────────────────────────────────────────────

def get_video_duration(video_path: str, ffprobe_path: str = "ffprobe") -> float:
    """Get video duration in seconds via ffprobe."""
    try:
        result = subprocess.run(
            [ffprobe_path, "-v", "quiet", "-print_format", "json",
             "-show_format", video_path],
            capture_output=True, text=True, timeout=30
        )
        data = json.loads(result.stdout)
        return float(data["format"]["duration"])
    except Exception as e:
        print(f"  Warning: Could not get duration for {video_path}: {e}")
        return 0.0


def extract_audio(video_path: str, audio_path: str, ffmpeg_path: str = "ffmpeg") -> bool:
    """Extract audio as 16kHz mono WAV for Whisper."""
    try:
        result = subprocess.run(
            [ffmpeg_path, "-y", "-i", video_path,
             "-vn", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1",
             audio_path],
            capture_output=True, text=True, timeout=600
        )
        return result.returncode == 0
    except Exception as e:
        print(f"  Error extracting audio: {e}")
        return False


# ─── Transcription ───────────────────────────────────────────────────────────

def transcribe_audio(audio_path: str, model_size: str = None,
                     language: str = LANGUAGE) -> Tuple[List[Segment], dict]:
    if model_size is None:
        model_size = _WHISPER_MODEL
    """Transcribe audio with OpenAI whisper, returns segments and info."""
    import whisper

    print(f"  Loading Whisper model ({model_size})...")
    model = whisper.load_model(model_size)

    print(f"  Transcribing (this may take a while on CPU)...")

    # Load audio directly as numpy array to avoid whisper's internal ffmpeg call
    import numpy as np
    import wave
    with wave.open(audio_path, 'rb') as wf:
        frames = wf.readframes(wf.getnframes())
        audio_np = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0

    result = model.transcribe(
        audio_np,
        language=language,
        word_timestamps=True,
        verbose=False,
    )

    segments = []
    seg_count = 0
    for seg in result["segments"]:
        words = []
        if "words" in seg:
            for w in seg["words"]:
                words.append(Word(
                    word=w["word"].strip(),
                    start=round(w["start"], 3),
                    end=round(w["end"], 3),
                    confidence=round(w.get("probability", 0.5), 3),
                ))

        segments.append(Segment(
            id=f"seg_{seg_count:04d}",
            start=round(seg["start"], 3),
            end=round(seg["end"], 3),
            text=seg["text"].strip(),
            words=words,
        ))
        seg_count += 1

        # Progress indicator
        if seg_count % 50 == 0:
            print(f"    ...{seg_count} segments transcribed ({seg['end']:.0f}s)")

    detected_lang = result.get("language", language)
    audio_duration = seg["end"] if segments else 0

    print(f"  Transcription complete: {seg_count} segments, "
          f"language={detected_lang}, duration={audio_duration:.0f}s")

    return segments, {"language": detected_lang, "duration": audio_duration}


# ─── Segment Analysis ────────────────────────────────────────────────────────

def group_segments_into_clips(segments: List[Segment]) -> List[List[Segment]]:
    """Group consecutive segments into clips, splitting on silence gaps."""
    if not segments:
        return []

    clips = []
    current_clip = [segments[0]]

    for i in range(1, len(segments)):
        gap = segments[i].start - segments[i - 1].end

        # Split if large silence gap or clip getting too long
        clip_duration = segments[i].end - current_clip[0].start
        if gap > MIN_SILENCE_GAP or clip_duration > MAX_CLIP_DURATION:
            if current_clip:
                clips.append(current_clip)
            current_clip = [segments[i]]
        else:
            current_clip.append(segments[i])

    if current_clip:
        clips.append(current_clip)

    return clips


def detect_laughter(text: str) -> float:
    """Score text for laughter indicators (0-1)."""
    text_lower = text.lower()
    count = 0
    for keyword in LAUGHTER_KEYWORDS:
        count += text_lower.count(keyword)
    # Normalize: 3+ matches = score of 1.0
    return min(count / 3.0, 1.0)


def detect_emotion(text: str) -> float:
    """Score text for emotional intensity indicators (0-1)."""
    text_lower = text.lower()
    count = 0
    for keyword in EMOTION_KEYWORDS:
        count += text_lower.count(keyword)
    # Also check for exclamation marks and all-caps words
    count += text.count("!")
    caps_words = len([w for w in text.split() if w.isupper() and len(w) > 2])
    count += caps_words
    # Normalize
    return min(count / 5.0, 1.0)


def calculate_filler_ratio(words: List[Word]) -> float:
    """Calculate ratio of filler words to total words."""
    if not words:
        return 0.0
    total = len(words)
    filler_count = sum(
        1 for w in words
        if w.word.lower().strip(".,!?") in FILLER_WORDS
    )
    return filler_count / total


def score_clip(clip_segments: List[Segment], source_file: str) -> Optional[ScoredClip]:
    """Score a group of segments as a potential clip."""
    if not clip_segments:
        return None

    start = clip_segments[0].start
    end = clip_segments[-1].end
    duration = end - start

    if duration < MIN_SPEECH_DURATION:
        return None

    # Collect all text and words
    full_text = " ".join(seg.text for seg in clip_segments)
    all_words = []
    for seg in clip_segments:
        all_words.extend(seg.words)

    if not all_words:
        return None

    # Calculate metrics
    speech_time = sum(seg.end - seg.start for seg in clip_segments)
    speech_density = speech_time / duration if duration > 0 else 0

    avg_confidence = (
        sum(w.confidence for w in all_words) / len(all_words)
        if all_words else 0
    )

    word_rate = len(all_words) / duration if duration > 0 else 0

    laughter = detect_laughter(full_text)
    emotion = detect_emotion(full_text)
    filler = calculate_filler_ratio(all_words)

    # Tags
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
        tags.append("dense-speech")
    if avg_confidence > 0.85:
        tags.append("clear-audio")

    # Composite quality score (weighted)
    quality = (
        0.20 * speech_density +          # More speech = better
        0.15 * avg_confidence +           # Clear audio = better
        0.15 * min(word_rate / 3.0, 1) +  # Engaged speaking pace
        0.20 * laughter +                 # Laughter is gold
        0.15 * emotion +                  # Emotional moments
        0.15 * (1 - filler)              # Less filler = better
    )

    return ScoredClip(
        source_file=source_file,
        start=round(start, 2),
        end=round(end, 2),
        duration=round(duration, 2),
        text=full_text[:500],  # Truncate for preview
        speech_density=round(speech_density, 3),
        avg_confidence=round(avg_confidence, 3),
        word_rate=round(word_rate, 2),
        laughter_score=round(laughter, 3),
        emotion_score=round(emotion, 3),
        filler_ratio=round(filler, 3),
        quality_score=round(quality, 3),
        segment_count=len(clip_segments),
        tags=tags,
    )


# ─── Main Pipeline ───────────────────────────────────────────────────────────

def process_video(video_path: str, output_dir: str, ffmpeg_path: str = "ffmpeg",
                  ffprobe_path: str = "ffprobe") -> List[ScoredClip]:
    """Full pipeline for a single video file."""
    filename = os.path.basename(video_path)
    print(f"\n{'='*60}")
    print(f"Processing: {filename}")
    print(f"{'='*60}")

    # Get duration
    duration = get_video_duration(video_path, ffprobe_path)
    print(f"  Duration: {duration:.0f}s ({duration/60:.1f} min)")

    # Extract audio
    audio_dir = os.path.join(output_dir, "audio")
    os.makedirs(audio_dir, exist_ok=True)
    audio_path = os.path.join(audio_dir, f"{Path(filename).stem}.wav")

    if os.path.exists(audio_path):
        print(f"  Audio already extracted, reusing: {audio_path}")
    else:
        print(f"  Extracting audio...")
        t0 = time.time()
        if not extract_audio(video_path, audio_path, ffmpeg_path):
            print(f"  FAILED to extract audio from {filename}")
            return []
        print(f"  Audio extracted in {time.time()-t0:.1f}s")

    # Transcribe
    transcript_dir = os.path.join(output_dir, "transcripts")
    os.makedirs(transcript_dir, exist_ok=True)
    transcript_path = os.path.join(transcript_dir, f"{Path(filename).stem}.json")

    if os.path.exists(transcript_path):
        print(f"  Transcript already exists, reusing: {transcript_path}")
        with open(transcript_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        segments = [
            Segment(
                id=s["id"], start=s["start"], end=s["end"], text=s["text"],
                words=[Word(**w) for w in s["words"]]
            )
            for s in data["segments"]
        ]
    else:
        t0 = time.time()
        segments, info = transcribe_audio(audio_path, model_size=_WHISPER_MODEL)
        elapsed = time.time() - t0
        print(f"  Transcription took {elapsed:.1f}s")

        # Save transcript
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
        print(f"  Transcript saved: {transcript_path}")

    # Group into potential clips
    clip_groups = group_segments_into_clips(segments)
    print(f"  Found {len(clip_groups)} speech groups")

    # Score each clip
    scored_clips = []
    for group in clip_groups:
        clip = score_clip(group, filename)
        if clip and clip.duration >= MIN_CLIP_DURATION:
            scored_clips.append(clip)

    # Filter by quality threshold
    quality_clips = [c for c in scored_clips if c.quality_score >= _QUALITY_THRESHOLD]

    print(f"  Scored clips: {len(scored_clips)} total, {len(quality_clips)} above quality threshold")

    return quality_clips


def main():
    global _WHISPER_MODEL, _QUALITY_THRESHOLD

    parser = argparse.ArgumentParser(description="Lappie Shorts — Content Analyzer")
    parser.add_argument("--input-dir", help="Directory containing video files")
    parser.add_argument("--input-file", help="Single video file to process")
    parser.add_argument("--output-dir", required=True, help="Output directory for analysis")
    parser.add_argument("--ffmpeg", default="ffmpeg", help="Path to ffmpeg binary")
    parser.add_argument("--ffprobe", default="ffprobe", help="Path to ffprobe binary")
    parser.add_argument("--model", default=_WHISPER_MODEL, help="Whisper model size")
    parser.add_argument("--quality-threshold", type=float, default=_QUALITY_THRESHOLD)
    parser.add_argument("--skip-files", nargs="*", default=[], help="Files to skip")
    args = parser.parse_args()

    _WHISPER_MODEL = args.model
    _QUALITY_THRESHOLD = args.quality_threshold

    os.makedirs(args.output_dir, exist_ok=True)

    # Collect video files
    video_files = []
    if args.input_file:
        video_files.append(args.input_file)
    elif args.input_dir:
        for f in sorted(os.listdir(args.input_dir)):
            if f.upper().endswith(('.MP4', '.MOV', '.MKV', '.AVI')):
                if f.upper().endswith('.LRF'):
                    continue
                if f in args.skip_files:
                    continue
                video_files.append(os.path.join(args.input_dir, f))
    else:
        print("Error: Provide either --input-dir or --input-file")
        sys.exit(1)

    print(f"Found {len(video_files)} video files to process")
    for vf in video_files:
        print(f"  - {os.path.basename(vf)} ({os.path.getsize(vf) / 1e9:.1f} GB)")

    # Process each video
    all_clips: List[ScoredClip] = []
    for video_path in video_files:
        clips = process_video(
            video_path, args.output_dir,
            ffmpeg_path=args.ffmpeg,
            ffprobe_path=args.ffprobe,
        )
        all_clips.extend(clips)

    # Sort by quality score (best first)
    all_clips.sort(key=lambda c: c.quality_score, reverse=True)

    # Save results
    results_path = os.path.join(args.output_dir, "high_interest_clips.json")
    results_data = {
        "total_clips": len(all_clips),
        "quality_threshold": _QUALITY_THRESHOLD,
        "clips": [asdict(c) for c in all_clips],
    }
    with open(results_path, "w", encoding="utf-8") as f:
        json.dump(results_data, f, indent=2, ensure_ascii=False)

    # Also save a human-readable summary
    summary_path = os.path.join(args.output_dir, "clip_summary.txt")
    with open(summary_path, "w", encoding="utf-8") as f:
        f.write("LAPPIE SHORTS — HIGH INTEREST CLIPS\n")
        f.write(f"{'='*60}\n\n")
        f.write(f"Total clips found: {len(all_clips)}\n")
        f.write(f"Quality threshold: {_QUALITY_THRESHOLD}\n\n")

        total_duration = sum(c.duration for c in all_clips)
        f.write(f"Total highlight duration: {total_duration:.0f}s ({total_duration/60:.1f} min)\n\n")

        for i, clip in enumerate(all_clips, 1):
            mins_start = int(clip.start // 60)
            secs_start = clip.start % 60
            mins_end = int(clip.end // 60)
            secs_end = clip.end % 60

            f.write(f"─── Clip {i:03d} ── Score: {clip.quality_score:.2f} ──────────\n")
            f.write(f"  Source: {clip.source_file}\n")
            f.write(f"  Time:   {mins_start}:{secs_start:05.2f} → {mins_end}:{secs_end:05.2f} ({clip.duration:.1f}s)\n")
            f.write(f"  Tags:   {', '.join(clip.tags) if clip.tags else 'none'}\n")
            f.write(f"  Speech: {clip.speech_density:.0%} | Confidence: {clip.avg_confidence:.0%} | Words/s: {clip.word_rate:.1f}\n")
            f.write(f"  Laughter: {clip.laughter_score:.2f} | Emotion: {clip.emotion_score:.2f} | Filler: {clip.filler_ratio:.0%}\n")
            f.write(f"  Preview: {clip.text[:200]}...\n\n")

    print(f"\n{'='*60}")
    print(f"RESULTS")
    print(f"{'='*60}")
    print(f"Total high-interest clips: {len(all_clips)}")
    print(f"Total highlight duration:  {total_duration:.0f}s ({total_duration/60:.1f} min)")
    print(f"\nTop 10 clips:")
    for i, clip in enumerate(all_clips[:10], 1):
        tags = ", ".join(clip.tags) if clip.tags else ""
        print(f"  {i}. [{clip.quality_score:.2f}] {clip.source_file} "
              f"{clip.start:.0f}s-{clip.end:.0f}s ({clip.duration:.0f}s) {tags}")
        print(f"     \"{clip.text[:100]}...\"")

    print(f"\nFull results: {results_path}")
    print(f"Summary:      {summary_path}")


if __name__ == "__main__":
    main()
