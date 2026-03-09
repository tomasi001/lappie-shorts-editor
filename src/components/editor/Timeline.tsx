'use client';

import { useRef, useCallback, MouseEvent } from 'react';
import { useEditorStore } from '@/stores/editorStore';
import { Clip } from '@/lib/types';
import { formatTime } from '@/lib/timeline';

interface TimelineProps {
  clips: Clip[];
  onSeek: (time: number) => void;
}

export function Timeline({ clips, onSeek }: TimelineProps) {
  const trackRef = useRef<HTMLDivElement>(null);
  const { currentTime, duration, inPoint, outPoint } = useEditorStore();

  const getTimeFromPosition = useCallback(
    (e: MouseEvent) => {
      const track = trackRef.current;
      if (!track || duration === 0) return 0;
      const rect = track.getBoundingClientRect();
      const x = Math.max(0, Math.min(e.clientX - rect.left, rect.width));
      return (x / rect.width) * duration;
    },
    [duration]
  );

  const handleClick = useCallback(
    (e: MouseEvent) => {
      const time = getTimeFromPosition(e);
      onSeek(time);
    },
    [getTimeFromPosition, onSeek]
  );

  const progress = duration > 0 ? (currentTime / duration) * 100 : 0;

  return (
    <div className="w-full select-none">
      {/* Time display */}
      <div className="flex justify-between text-xs text-text-muted mb-1.5 px-1">
        <span>{formatTime(currentTime)}</span>
        <span>{formatTime(duration)}</span>
      </div>

      {/* Track */}
      <div
        ref={trackRef}
        className="relative w-full h-10 bg-bg-tertiary rounded-lg cursor-pointer overflow-hidden"
        onClick={handleClick}
      >
        {/* Clip regions */}
        {clips.map((clip) => {
          if (duration === 0) return null;
          const left = (clip.inPoint / duration) * 100;
          const width = ((clip.outPoint - clip.inPoint) / duration) * 100;
          return (
            <div
              key={clip.id}
              className="absolute top-0 bottom-0 bg-accent-timeline/20 border-l-2 border-r-2 border-accent-timeline/40"
              style={{ left: `${left}%`, width: `${width}%` }}
            >
              <span className="absolute top-0.5 left-1 text-[10px] text-accent-timeline truncate">
                {clip.name}
              </span>
            </div>
          );
        })}

        {/* In/Out markers */}
        {inPoint !== null && duration > 0 && (
          <div
            className="absolute top-0 bottom-0 w-0.5 bg-accent-success z-10"
            style={{ left: `${(inPoint / duration) * 100}%` }}
          >
            <div className="absolute -top-0.5 -left-1.5 w-3.5 h-2 bg-accent-success rounded-t text-[8px] text-center text-bg-primary font-bold">
              I
            </div>
          </div>
        )}
        {outPoint !== null && duration > 0 && (
          <div
            className="absolute top-0 bottom-0 w-0.5 bg-accent-error z-10"
            style={{ left: `${(outPoint / duration) * 100}%` }}
          >
            <div className="absolute -top-0.5 -left-1.5 w-3.5 h-2 bg-accent-error rounded-t text-[8px] text-center text-bg-primary font-bold">
              O
            </div>
          </div>
        )}

        {/* In/Out selection region */}
        {inPoint !== null && outPoint !== null && duration > 0 && (
          <div
            className="absolute top-0 bottom-0 bg-accent-highlight/10"
            style={{
              left: `${(inPoint / duration) * 100}%`,
              width: `${((outPoint - inPoint) / duration) * 100}%`,
            }}
          />
        )}

        {/* Playhead */}
        <div
          className="absolute top-0 bottom-0 w-0.5 bg-white z-20"
          style={{ left: `${progress}%` }}
        >
          <div className="absolute -top-1 -left-1.5 w-3.5 h-3 bg-white rounded-sm" />
        </div>
      </div>
    </div>
  );
}
