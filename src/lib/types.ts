export interface Project {
  id: string;
  name: string;
  createdAt: string;
  updatedAt: string;
  sources: SourceVideo[];
  clips: Clip[];
}

export interface SourceVideo {
  id: string;
  filename: string;
  path: string;
  duration: number;
  width: number;
  height: number;
  fps: number;
  importedAt: string;
}

export interface Clip {
  id: string;
  sourceId: string;
  name: string;
  inPoint: number;
  outPoint: number;
  crop: CropFrame;
  subtitleStyleId: string;
  transcription: Transcription | null;
  exportStatus: 'idle' | 'rendering' | 'done' | 'error';
  exportPath: string | null;
}

export interface CropFrame {
  centerX: number;
  centerY: number;
  outputWidth: 1080;
  outputHeight: 1920;
}

export interface Transcription {
  language: string;
  segments: TranscriptionSegment[];
}

export interface TranscriptionSegment {
  id: string;
  start: number;
  end: number;
  text: string;
  words: TranscriptionWord[];
}

export interface TranscriptionWord {
  word: string;
  start: number;
  end: number;
  confidence: number;
}

export type SubtitleAnimation =
  | 'none'
  | 'word-highlight'
  | 'word-pop'
  | 'fade-segment'
  | 'typewriter';

export interface SubtitleStyle {
  id: string;
  name: string;
  fontFamily: string;
  fontSize: number;
  fontWeight: number;
  color: string;
  strokeColor: string;
  strokeWidth: number;
  position: 'bottom' | 'center';
  animation: SubtitleAnimation;
}

export const SUBTITLE_PRESETS: SubtitleStyle[] = [
  {
    id: 'clean',
    name: 'Clean',
    fontFamily: 'Inter',
    fontSize: 64,
    fontWeight: 700,
    color: '#FFFFFF',
    strokeColor: '#000000',
    strokeWidth: 3,
    position: 'bottom',
    animation: 'none',
  },
  {
    id: 'highlight',
    name: 'Highlight',
    fontFamily: 'Inter',
    fontSize: 68,
    fontWeight: 800,
    color: '#FFFFFF',
    strokeColor: '#000000',
    strokeWidth: 3,
    position: 'bottom',
    animation: 'word-highlight',
  },
  {
    id: 'pop',
    name: 'Pop',
    fontFamily: 'Inter',
    fontSize: 72,
    fontWeight: 900,
    color: '#FFFFFF',
    strokeColor: '#000000',
    strokeWidth: 3,
    position: 'center',
    animation: 'word-pop',
  },
  {
    id: 'fade',
    name: 'Fade',
    fontFamily: 'Inter',
    fontSize: 60,
    fontWeight: 600,
    color: '#FFFFFF',
    strokeColor: '#000000',
    strokeWidth: 3,
    position: 'bottom',
    animation: 'fade-segment',
  },
  {
    id: 'type',
    name: 'Type',
    fontFamily: 'Inter',
    fontSize: 66,
    fontWeight: 700,
    color: '#FFFFFF',
    strokeColor: '#000000',
    strokeWidth: 3,
    position: 'center',
    animation: 'typewriter',
  },
];
