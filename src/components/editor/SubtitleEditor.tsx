'use client';

import { useSubtitleStore } from '@/stores/subtitleStore';
import { useEditorStore } from '@/stores/editorStore';
import { formatTime } from '@/lib/timeline';

export function SubtitleEditor() {
  const { transcription, updateSegmentText, splitSegment, mergeSegments } = useSubtitleStore();
  const { setCurrentTime } = useEditorStore();
  const { currentTime } = useEditorStore();

  if (!transcription) {
    return (
      <div className="flex items-center justify-center h-full text-text-muted text-sm">
        No transcription yet. Click "Transcribe" to generate subtitles.
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-1 overflow-y-auto h-full p-2">
      {transcription.segments.map((segment, idx) => {
        const isActive = currentTime >= segment.start && currentTime <= segment.end;

        return (
          <div
            key={segment.id}
            className={`flex items-start gap-2 p-2 rounded-lg cursor-pointer transition-colors ${
              isActive ? 'bg-accent-timeline/10 border border-accent-timeline/30' : 'hover:bg-bg-hover'
            }`}
            onClick={() => {
              const controls = (window as any).__videoControls;
              controls?.seekTo(segment.start);
            }}
          >
            <span className="text-[10px] text-text-muted font-mono whitespace-nowrap mt-1">
              {formatTime(segment.start)}
            </span>
            <input
              type="text"
              value={segment.text}
              onChange={(e) => updateSegmentText(segment.id, e.target.value)}
              onClick={(e) => e.stopPropagation()}
              className="flex-1 bg-transparent text-sm text-text-primary border-none focus:bg-bg-tertiary rounded px-1 py-0.5"
            />
            <div className="flex gap-0.5">
              {segment.words.length > 1 && (
                <button
                  className="text-[10px] text-text-muted hover:text-text-primary px-1"
                  onClick={(e) => {
                    e.stopPropagation();
                    const mid = Math.floor(segment.words.length / 2);
                    splitSegment(segment.id, mid);
                  }}
                  title="Split segment"
                >
                  Split
                </button>
              )}
              {idx < transcription.segments.length - 1 && (
                <button
                  className="text-[10px] text-text-muted hover:text-text-primary px-1"
                  onClick={(e) => {
                    e.stopPropagation();
                    mergeSegments(segment.id, transcription.segments[idx + 1].id);
                  }}
                  title="Merge with next"
                >
                  Merge
                </button>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}
