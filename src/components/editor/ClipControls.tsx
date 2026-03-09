'use client';

import { useEditorStore } from '@/stores/editorStore';
import { Button } from '@/components/ui/Button';
import { formatTime } from '@/lib/timeline';

interface ClipControlsProps {
  onCreateClip: () => void;
}

export function ClipControls({ onCreateClip }: ClipControlsProps) {
  const {
    currentTime,
    isPlaying,
    inPoint,
    outPoint,
    setInPoint,
    setOutPoint,
  } = useEditorStore();

  const controls = (window as any).__videoControls;

  return (
    <div className="flex items-center gap-2 px-2 py-2 bg-bg-secondary border border-border rounded-lg">
      {/* Transport controls */}
      <Button variant="ghost" size="sm" onClick={() => controls?.skip(-2)} title="Rewind 2s (J)">
        <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M11 19l-7-7 7-7m8 14l-7-7 7-7" /></svg>
      </Button>
      <Button variant="ghost" size="sm" onClick={() => controls?.togglePlay()} title="Play/Pause (Space)">
        {isPlaying ? (
          <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 24 24"><path d="M6 4h4v16H6V4zm8 0h4v16h-4V4z" /></svg>
        ) : (
          <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 24 24"><path d="M8 5v14l11-7z" /></svg>
        )}
      </Button>
      <Button variant="ghost" size="sm" onClick={() => controls?.skip(2)} title="Forward 2s (L)">
        <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 5l7 7-7 7M5 5l7 7-7 7" /></svg>
      </Button>

      <div className="w-px h-6 bg-border mx-1" />

      {/* In/Out controls */}
      <Button
        variant="ghost"
        size="sm"
        onClick={() => setInPoint(currentTime)}
        title="Set In Point (I)"
      >
        <span className="text-accent-success font-mono text-xs">I</span>
        {inPoint !== null && (
          <span className="text-text-muted text-xs ml-1">{formatTime(inPoint)}</span>
        )}
      </Button>
      <Button
        variant="ghost"
        size="sm"
        onClick={() => setOutPoint(currentTime)}
        title="Set Out Point (O)"
      >
        <span className="text-accent-error font-mono text-xs">O</span>
        {outPoint !== null && (
          <span className="text-text-muted text-xs ml-1">{formatTime(outPoint)}</span>
        )}
      </Button>

      <div className="w-px h-6 bg-border mx-1" />

      {/* Create clip */}
      <Button
        variant="primary"
        size="sm"
        onClick={onCreateClip}
        disabled={inPoint === null || outPoint === null || inPoint >= outPoint}
        title="Create Clip (Enter)"
      >
        + Clip
      </Button>

      {/* Current time */}
      <span className="ml-auto text-xs text-text-muted font-mono">
        {formatTime(currentTime)}
      </span>
    </div>
  );
}
