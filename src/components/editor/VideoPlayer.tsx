'use client';

import { useRef, useEffect, useCallback } from 'react';
import { useEditorStore } from '@/stores/editorStore';

interface VideoPlayerProps {
  projectId: string;
  videoPath: string;
}

export function VideoPlayer({ projectId, videoPath }: VideoPlayerProps) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const {
    currentTime,
    isPlaying,
    activeClip,
    setCurrentTime,
    setDuration,
    setIsPlaying,
  } = useEditorStore();

  const videoSrc = `/api/video?projectId=${projectId}&path=${encodeURIComponent(videoPath)}`;

  useEffect(() => {
    const video = videoRef.current;
    if (!video) return;

    const onTimeUpdate = () => {
      setCurrentTime(video.currentTime);
      // If we have an active clip, stop at the out point
      if (activeClip && video.currentTime >= activeClip.outPoint) {
        video.pause();
        video.currentTime = activeClip.outPoint;
        setIsPlaying(false);
      }
    };

    const onLoadedMetadata = () => {
      setDuration(video.duration);
    };

    const onPlay = () => setIsPlaying(true);
    const onPause = () => setIsPlaying(false);

    video.addEventListener('timeupdate', onTimeUpdate);
    video.addEventListener('loadedmetadata', onLoadedMetadata);
    video.addEventListener('play', onPlay);
    video.addEventListener('pause', onPause);

    return () => {
      video.removeEventListener('timeupdate', onTimeUpdate);
      video.removeEventListener('loadedmetadata', onLoadedMetadata);
      video.removeEventListener('play', onPlay);
      video.removeEventListener('pause', onPause);
    };
  }, [activeClip, setCurrentTime, setDuration, setIsPlaying]);

  const togglePlay = useCallback(() => {
    const video = videoRef.current;
    if (!video) return;

    if (video.paused) {
      // If at clip end, restart from clip start
      if (activeClip && video.currentTime >= activeClip.outPoint) {
        video.currentTime = activeClip.inPoint;
      }
      video.play();
    } else {
      video.pause();
    }
  }, [activeClip]);

  const seekTo = useCallback((time: number) => {
    const video = videoRef.current;
    if (!video) return;
    video.currentTime = time;
    setCurrentTime(time);
  }, [setCurrentTime]);

  const stepFrame = useCallback((direction: 1 | -1) => {
    const video = videoRef.current;
    if (!video) return;
    const fps = 30;
    video.currentTime += direction / fps;
  }, []);

  const skip = useCallback((seconds: number) => {
    const video = videoRef.current;
    if (!video) return;
    video.currentTime += seconds;
  }, []);

  // Expose methods for keyboard shortcuts
  useEffect(() => {
    (window as any).__videoControls = { togglePlay, seekTo, stepFrame, skip };
    return () => { delete (window as any).__videoControls; };
  }, [togglePlay, seekTo, stepFrame, skip]);

  return (
    <div className="relative bg-black rounded-lg overflow-hidden">
      <video
        ref={videoRef}
        src={videoSrc}
        className="w-full h-full object-contain"
        preload="metadata"
      />
    </div>
  );
}
