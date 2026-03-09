#!/usr/bin/env python3
"""
Whisper transcription worker for Lappie Shorts Editor.

Usage: python transcribe.py <audio_path> <output_json_path> [--model medium] [--language en]

Outputs JSON with word-level timestamps compatible with TranscriptionSegment type.
Writes progress to stderr as JSON lines: {"progress": 0.5, "status": "transcribing"}
"""

import sys
import json
import argparse
import os
import tempfile
from pathlib import Path


def generate_segment_id():
    """Generate a short unique ID for segments."""
    import random
    import string
    return ''.join(random.choices(string.ascii_lowercase + string.digits, k=8))


def main():
    parser = argparse.ArgumentParser(description='Transcribe audio with faster-whisper')
    parser.add_argument('audio_path', help='Path to input audio file')
    parser.add_argument('output_path', help='Path to output JSON file')
    parser.add_argument('--model', default='medium', help='Whisper model size (default: medium)')
    parser.add_argument('--language', default='en', help='Language code (default: en)')
    args = parser.parse_args()

    audio_path = args.audio_path
    output_path = args.output_path
    model_size = args.model
    language = args.language

    if not os.path.exists(audio_path):
        print(json.dumps({"progress": 0, "status": "error", "error": "Audio file not found"}), file=sys.stderr)
        sys.exit(1)

    # Progress: loading model
    print(json.dumps({"progress": 0.05, "status": "loading_model"}), file=sys.stderr, flush=True)

    try:
        from faster_whisper import WhisperModel
    except ImportError:
        print(json.dumps({"progress": 0, "status": "error", "error": "faster-whisper not installed. Run: pip install faster-whisper"}), file=sys.stderr)
        sys.exit(1)

    # Load model
    model = WhisperModel(model_size, device="auto", compute_type="auto")

    print(json.dumps({"progress": 0.15, "status": "transcribing"}), file=sys.stderr, flush=True)

    # Transcribe with word timestamps
    segments_gen, info = model.transcribe(
        audio_path,
        language=language,
        word_timestamps=True,
        vad_filter=True,
    )

    segments = []
    total_duration = info.duration if info.duration else 1

    for segment in segments_gen:
        words = []
        if segment.words:
            for word in segment.words:
                words.append({
                    "word": word.word.strip(),
                    "start": round(word.start, 3),
                    "end": round(word.end, 3),
                    "confidence": round(word.probability, 3),
                })

        seg_data = {
            "id": generate_segment_id(),
            "start": round(segment.start, 3),
            "end": round(segment.end, 3),
            "text": segment.text.strip(),
            "words": words,
        }
        segments.append(seg_data)

        # Report progress
        progress = min(0.15 + (segment.end / total_duration) * 0.8, 0.95)
        print(json.dumps({"progress": round(progress, 2), "status": "transcribing"}), file=sys.stderr, flush=True)

    transcription = {
        "language": info.language,
        "segments": segments,
    }

    # Write atomically
    output_dir = os.path.dirname(output_path)
    os.makedirs(output_dir, exist_ok=True)

    tmp_path = output_path + '.tmp'
    with open(tmp_path, 'w', encoding='utf-8') as f:
        json.dump(transcription, f, indent=2, ensure_ascii=False)

    os.replace(tmp_path, output_path)

    print(json.dumps({"progress": 1.0, "status": "done"}), file=sys.stderr, flush=True)


if __name__ == '__main__':
    main()
