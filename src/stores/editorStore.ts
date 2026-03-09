import { create } from 'zustand';
import { Clip, CropFrame, SourceVideo } from '@/lib/types';

interface EditorState {
  // Source
  currentSource: SourceVideo | null;
  setCurrentSource: (source: SourceVideo | null) => void;

  // Playback
  currentTime: number;
  duration: number;
  isPlaying: boolean;
  setCurrentTime: (time: number) => void;
  setDuration: (duration: number) => void;
  setIsPlaying: (playing: boolean) => void;

  // Clip marking
  inPoint: number | null;
  outPoint: number | null;
  setInPoint: (time: number | null) => void;
  setOutPoint: (time: number | null) => void;

  // Active clip
  activeClip: Clip | null;
  setActiveClip: (clip: Clip | null) => void;

  // Crop
  cropFrame: CropFrame;
  setCropFrame: (crop: CropFrame) => void;

  // Reset
  reset: () => void;
}

const defaultCrop: CropFrame = {
  centerX: 0.5,
  centerY: 0.5,
  outputWidth: 1080,
  outputHeight: 1920,
};

export const useEditorStore = create<EditorState>((set) => ({
  currentSource: null,
  setCurrentSource: (source) => set({ currentSource: source }),

  currentTime: 0,
  duration: 0,
  isPlaying: false,
  setCurrentTime: (time) => set({ currentTime: time }),
  setDuration: (duration) => set({ duration }),
  setIsPlaying: (playing) => set({ isPlaying: playing }),

  inPoint: null,
  outPoint: null,
  setInPoint: (time) => set({ inPoint: time }),
  setOutPoint: (time) => set({ outPoint: time }),

  activeClip: null,
  setActiveClip: (clip) =>
    set({
      activeClip: clip,
      cropFrame: clip?.crop ?? defaultCrop,
    }),

  cropFrame: defaultCrop,
  setCropFrame: (crop) => set({ cropFrame: crop }),

  reset: () =>
    set({
      currentSource: null,
      currentTime: 0,
      duration: 0,
      isPlaying: false,
      inPoint: null,
      outPoint: null,
      activeClip: null,
      cropFrame: defaultCrop,
    }),
}));
