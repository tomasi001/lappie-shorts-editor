#!/usr/bin/env python3
"""
Lappie Shorts — Clip Extractor

Takes the high_interest_clips.json output from analyze_content.py
and extracts each clip as a separate video file using FFmpeg.

Usage:
    python extract_clips.py --analysis ./analysis --source-dir "F:/Work/..." --output-dir ./clips
    python extract_clips.py --analysis ./analysis --source-dir "F:/Work/..." --output-dir ./clips --top 20
"""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path


def extract_clip(
    source_path: str,
    start: float,
    end: float,
    output_path: str,
    ffmpeg_path: str = "ffmpeg",
    padding: float = 0.5,
) -> bool:
    """Extract a clip from source video with optional padding."""
    # Add small padding before and after
    padded_start = max(0, start - padding)
    duration = (end - start) + (2 * padding)

    cmd = [
        ffmpeg_path, "-y",
        "-ss", str(padded_start),
        "-i", source_path,
        "-t", str(duration),
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "20",
        "-c:a", "aac",
        "-b:a", "128k",
        "-movflags", "+faststart",
        output_path,
    ]

    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=300
        )
        return result.returncode == 0
    except Exception as e:
        print(f"  Error: {e}")
        return False


def main():
    parser = argparse.ArgumentParser(description="Extract high-interest clips")
    parser.add_argument("--analysis", required=True, help="Path to analysis output dir")
    parser.add_argument("--source-dir", required=True, help="Directory containing source videos")
    parser.add_argument("--output-dir", required=True, help="Output directory for extracted clips")
    parser.add_argument("--ffmpeg", default="ffmpeg", help="Path to ffmpeg binary")
    parser.add_argument("--top", type=int, default=0, help="Only extract top N clips (0=all)")
    parser.add_argument("--min-score", type=float, default=0.0, help="Minimum quality score")
    parser.add_argument("--padding", type=float, default=0.5, help="Seconds of padding around clips")
    args = parser.parse_args()

    # Load analysis results
    clips_path = os.path.join(args.analysis, "high_interest_clips.json")
    if not os.path.exists(clips_path):
        print(f"Error: {clips_path} not found. Run analyze_content.py first.")
        sys.exit(1)

    with open(clips_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    clips = data["clips"]
    if args.min_score > 0:
        clips = [c for c in clips if c["quality_score"] >= args.min_score]
    if args.top > 0:
        clips = clips[:args.top]

    print(f"Extracting {len(clips)} clips...")
    os.makedirs(args.output_dir, exist_ok=True)

    # Create a manifest for the extracted clips
    manifest = []

    for i, clip in enumerate(clips, 1):
        source_file = clip["source_file"]
        source_path = os.path.join(args.source_dir, source_file)

        if not os.path.exists(source_path):
            print(f"  [{i}/{len(clips)}] SKIP: Source not found: {source_file}")
            continue

        # Create descriptive filename
        score = clip["quality_score"]
        tags = "_".join(clip.get("tags", [])[:3]) or "clip"
        start_min = int(clip["start"] // 60)
        start_sec = int(clip["start"] % 60)
        stem = Path(source_file).stem
        output_name = f"{i:03d}_{stem}_{start_min}m{start_sec:02d}s_q{score:.0%}_{tags}.mp4"
        output_path = os.path.join(args.output_dir, output_name)

        print(f"  [{i}/{len(clips)}] {source_file} "
              f"{clip['start']:.0f}s-{clip['end']:.0f}s "
              f"(score: {score:.2f}, {clip['duration']:.0f}s)")

        success = extract_clip(
            source_path, clip["start"], clip["end"],
            output_path, args.ffmpeg, args.padding,
        )

        if success:
            print(f"    -> {output_name}")
            manifest.append({
                **clip,
                "extracted_file": output_name,
                "extracted_path": output_path,
            })
        else:
            print(f"    -> FAILED")

    # Save manifest
    manifest_path = os.path.join(args.output_dir, "clip_manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump({"clips": manifest}, f, indent=2)

    print(f"\nDone! Extracted {len(manifest)}/{len(clips)} clips to {args.output_dir}")
    print(f"Manifest: {manifest_path}")

    total_duration = sum(c["duration"] for c in manifest)
    print(f"Total duration: {total_duration:.0f}s ({total_duration/60:.1f} min)")


if __name__ == "__main__":
    main()
