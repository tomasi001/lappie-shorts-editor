import { create } from 'zustand';
import { Transcription, TranscriptionSegment, SubtitleStyle, SUBTITLE_PRESETS } from '@/lib/types';

interface SubtitleState {
  transcription: Transcription | null;
  selectedStyle: SubtitleStyle;
  isTranscribing: boolean;
  transcriptionProgress: number;

  setTranscription: (transcription: Transcription | null) => void;
  setSelectedStyle: (style: SubtitleStyle) => void;
  setIsTranscribing: (value: boolean) => void;
  setTranscriptionProgress: (progress: number) => void;

  updateSegmentText: (segmentId: string, text: string) => void;
  updateSegment: (segmentId: string, updates: Partial<TranscriptionSegment>) => void;
  splitSegment: (segmentId: string, atWordIndex: number) => void;
  mergeSegments: (segmentId1: string, segmentId2: string) => void;
}

export const useSubtitleStore = create<SubtitleState>((set) => ({
  transcription: null,
  selectedStyle: SUBTITLE_PRESETS[0],
  isTranscribing: false,
  transcriptionProgress: 0,

  setTranscription: (transcription) => set({ transcription }),
  setSelectedStyle: (style) => set({ selectedStyle: style }),
  setIsTranscribing: (value) => set({ isTranscribing: value }),
  setTranscriptionProgress: (progress) => set({ transcriptionProgress: progress }),

  updateSegmentText: (segmentId, text) =>
    set((state) => {
      if (!state.transcription) return state;
      return {
        transcription: {
          ...state.transcription,
          segments: state.transcription.segments.map((seg) =>
            seg.id === segmentId ? { ...seg, text } : seg,
          ),
        },
      };
    }),

  updateSegment: (segmentId, updates) =>
    set((state) => {
      if (!state.transcription) return state;
      return {
        transcription: {
          ...state.transcription,
          segments: state.transcription.segments.map((seg) =>
            seg.id === segmentId ? { ...seg, ...updates } : seg,
          ),
        },
      };
    }),

  splitSegment: (segmentId, atWordIndex) =>
    set((state) => {
      if (!state.transcription) return state;
      const segments = [...state.transcription.segments];
      const idx = segments.findIndex((s) => s.id === segmentId);
      if (idx === -1) return state;

      const seg = segments[idx];
      if (atWordIndex <= 0 || atWordIndex >= seg.words.length) return state;

      const words1 = seg.words.slice(0, atWordIndex);
      const words2 = seg.words.slice(atWordIndex);

      const seg1: TranscriptionSegment = {
        ...seg,
        end: words1[words1.length - 1].end,
        text: words1.map((w) => w.word).join(' '),
        words: words1,
      };

      const seg2: TranscriptionSegment = {
        id: segmentId + '_split',
        start: words2[0].start,
        end: seg.end,
        text: words2.map((w) => w.word).join(' '),
        words: words2,
      };

      segments.splice(idx, 1, seg1, seg2);

      return {
        transcription: { ...state.transcription, segments },
      };
    }),

  mergeSegments: (segmentId1, segmentId2) =>
    set((state) => {
      if (!state.transcription) return state;
      const segments = [...state.transcription.segments];
      const idx1 = segments.findIndex((s) => s.id === segmentId1);
      const idx2 = segments.findIndex((s) => s.id === segmentId2);
      if (idx1 === -1 || idx2 === -1) return state;

      const s1 = segments[Math.min(idx1, idx2)];
      const s2 = segments[Math.max(idx1, idx2)];

      const merged: TranscriptionSegment = {
        id: s1.id,
        start: s1.start,
        end: s2.end,
        text: s1.text + ' ' + s2.text,
        words: [...s1.words, ...s2.words],
      };

      const minIdx = Math.min(idx1, idx2);
      const maxIdx = Math.max(idx1, idx2);
      segments.splice(maxIdx, 1);
      segments.splice(minIdx, 1, merged);

      return {
        transcription: { ...state.transcription, segments },
      };
    }),
}));
