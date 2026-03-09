'use client';

import { useRef, useEffect } from 'react';
import { useSubtitleStore } from '@/stores/subtitleStore';
import { useEditorStore } from '@/stores/editorStore';
import { TranscriptionSegment, TranscriptionWord, SubtitleStyle } from '@/lib/types';

interface SubtitleOverlayProps {
  width: number;
  height: number;
  clipInPoint: number;
}

export function SubtitleOverlay({ width, height, clipInPoint }: SubtitleOverlayProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const { transcription, selectedStyle } = useSubtitleStore();
  const { currentTime } = useEditorStore();

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    canvas.width = width;
    canvas.height = height;
    ctx.clearRect(0, 0, width, height);

    if (!transcription) return;

    const relativeTime = currentTime - clipInPoint;
    const currentSegment = transcription.segments.find(
      (seg) => relativeTime >= seg.start && relativeTime <= seg.end
    );

    if (!currentSegment) return;

    renderSubtitle(ctx, currentSegment, relativeTime, selectedStyle, width, height);
  }, [currentTime, transcription, selectedStyle, width, height, clipInPoint]);

  return (
    <canvas
      ref={canvasRef}
      className="absolute inset-0 pointer-events-none"
      style={{ width: '100%', height: '100%' }}
    />
  );
}

function renderSubtitle(
  ctx: CanvasRenderingContext2D,
  segment: TranscriptionSegment,
  currentTime: number,
  style: SubtitleStyle,
  canvasWidth: number,
  canvasHeight: number,
) {
  const scale = canvasWidth / 1080;
  const fontSize = style.fontSize * scale;

  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';

  const y = style.position === 'bottom'
    ? canvasHeight - 180 * scale
    : canvasHeight / 2;

  switch (style.animation) {
    case 'none':
      drawText(ctx, segment.text, canvasWidth / 2, y, fontSize, style, 1);
      break;

    case 'word-highlight':
      drawHighlightedWords(ctx, segment, currentTime, canvasWidth / 2, y, fontSize, style);
      break;

    case 'word-pop':
      drawPoppedWords(ctx, segment, currentTime, canvasWidth / 2, y, fontSize, style);
      break;

    case 'fade-segment': {
      const segDuration = segment.end - segment.start;
      const fadeTime = 0.15;
      let opacity = 1;
      const elapsed = currentTime - segment.start;
      const remaining = segment.end - currentTime;
      if (elapsed < fadeTime) opacity = elapsed / fadeTime;
      if (remaining < fadeTime) opacity = remaining / fadeTime;
      drawText(ctx, segment.text, canvasWidth / 2, y, fontSize, style, Math.max(0, Math.min(1, opacity)));
      break;
    }

    case 'typewriter':
      drawTypewriterWords(ctx, segment, currentTime, canvasWidth / 2, y, fontSize, style);
      break;
  }
}

function drawText(
  ctx: CanvasRenderingContext2D,
  text: string,
  x: number,
  y: number,
  fontSize: number,
  style: SubtitleStyle,
  opacity: number,
  scaleX: number = 1,
) {
  ctx.save();
  ctx.globalAlpha = opacity;
  ctx.font = `${style.fontWeight} ${fontSize * scaleX}px ${style.fontFamily}, sans-serif`;

  // Stroke
  ctx.strokeStyle = style.strokeColor;
  ctx.lineWidth = style.strokeWidth * 2;
  ctx.lineJoin = 'round';
  ctx.strokeText(text, x, y);

  // Fill
  ctx.fillStyle = style.color;
  ctx.fillText(text, x, y);

  ctx.restore();
}

function drawHighlightedWords(
  ctx: CanvasRenderingContext2D,
  segment: TranscriptionSegment,
  currentTime: number,
  centerX: number,
  y: number,
  fontSize: number,
  style: SubtitleStyle,
) {
  const words = segment.words;
  if (words.length === 0) {
    drawText(ctx, segment.text, centerX, y, fontSize, style, 1);
    return;
  }

  // Measure total width
  ctx.font = `${style.fontWeight} ${fontSize}px ${style.fontFamily}, sans-serif`;
  const fullText = words.map((w) => w.word).join(' ');
  const totalWidth = ctx.measureText(fullText).width;
  let x = centerX - totalWidth / 2;

  for (let i = 0; i < words.length; i++) {
    const word = words[i];
    const isActive = currentTime >= word.start && currentTime <= word.end;
    const wordText = word.word + (i < words.length - 1 ? ' ' : '');
    const wordWidth = ctx.measureText(wordText).width;

    ctx.save();
    ctx.font = `${style.fontWeight} ${fontSize}px ${style.fontFamily}, sans-serif`;
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';

    // Stroke
    ctx.strokeStyle = style.strokeColor;
    ctx.lineWidth = style.strokeWidth * 2;
    ctx.lineJoin = 'round';
    ctx.strokeText(wordText, x, y);

    // Fill with color based on active state
    ctx.fillStyle = isActive ? '#FACC15' : style.color;
    ctx.fillText(wordText, x, y);
    ctx.restore();

    x += wordWidth;
  }
}

function drawPoppedWords(
  ctx: CanvasRenderingContext2D,
  segment: TranscriptionSegment,
  currentTime: number,
  centerX: number,
  y: number,
  fontSize: number,
  style: SubtitleStyle,
) {
  const words = segment.words;
  if (words.length === 0) {
    drawText(ctx, segment.text, centerX, y, fontSize, style, 1);
    return;
  }

  ctx.font = `${style.fontWeight} ${fontSize}px ${style.fontFamily}, sans-serif`;
  const fullText = words.map((w) => w.word).join(' ');
  const totalWidth = ctx.measureText(fullText).width;
  let x = centerX - totalWidth / 2;

  for (let i = 0; i < words.length; i++) {
    const word = words[i];
    const isActive = currentTime >= word.start && currentTime <= word.end;
    const wordText = word.word + (i < words.length - 1 ? ' ' : '');
    const wordWidth = ctx.measureText(wordText).width;

    const scale = isActive ? 1.1 : 1;
    const scaledFontSize = fontSize * scale;

    ctx.save();
    ctx.font = `${style.fontWeight} ${scaledFontSize}px ${style.fontFamily}, sans-serif`;
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';

    ctx.strokeStyle = style.strokeColor;
    ctx.lineWidth = style.strokeWidth * 2;
    ctx.lineJoin = 'round';
    ctx.strokeText(wordText, x, y);

    ctx.fillStyle = isActive ? '#FACC15' : style.color;
    ctx.fillText(wordText, x, y);
    ctx.restore();

    x += wordWidth;
  }
}

function drawTypewriterWords(
  ctx: CanvasRenderingContext2D,
  segment: TranscriptionSegment,
  currentTime: number,
  centerX: number,
  y: number,
  fontSize: number,
  style: SubtitleStyle,
) {
  const words = segment.words;
  if (words.length === 0) return;

  const visibleWords = words.filter((w) => currentTime >= w.start);
  if (visibleWords.length === 0) return;

  const text = visibleWords.map((w) => w.word).join(' ');
  drawText(ctx, text, centerX, y, fontSize, style, 1);
}
