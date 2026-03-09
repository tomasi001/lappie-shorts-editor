import { Transcription, SubtitleStyle, TranscriptionSegment } from './types';

function toAssTime(seconds: number): string {
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = seconds % 60;
  return `${h}:${m.toString().padStart(2, '0')}:${s.toFixed(2).padStart(5, '0')}`;
}

function hexToAssColor(hex: string): string {
  // ASS uses &HBBGGRR& format
  const r = hex.slice(1, 3);
  const g = hex.slice(3, 5);
  const b = hex.slice(5, 7);
  return `&H00${b}${g}${r}`;
}

function getAlignment(position: 'bottom' | 'center'): number {
  return position === 'bottom' ? 2 : 5; // ASS alignment: 2=bottom-center, 5=middle-center
}

function getMarginV(position: 'bottom' | 'center'): number {
  return position === 'bottom' ? 180 : 0;
}

export function generateAssSubtitles(
  transcription: Transcription,
  style: SubtitleStyle,
): string {
  const assColor = hexToAssColor(style.color);
  const assStrokeColor = hexToAssColor(style.strokeColor);
  const alignment = getAlignment(style.position);
  const marginV = getMarginV(style.position);
  const highlightColor = hexToAssColor('#FACC15');

  let ass = `[Script Info]
Title: Lappie Shorts Subtitles
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0

[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Default,${style.fontFamily},${style.fontSize},${assColor},&H000000FF,${assStrokeColor},&H80000000,-1,0,0,0,100,100,0,0,1,${style.strokeWidth},0,${alignment},40,40,${marginV},1

[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
`;

  for (const segment of transcription.segments) {
    switch (style.animation) {
      case 'none':
        ass += buildStaticDialogue(segment);
        break;
      case 'word-highlight':
        ass += buildHighlightDialogue(segment, highlightColor, assColor);
        break;
      case 'word-pop':
        ass += buildPopDialogue(segment, highlightColor, assColor);
        break;
      case 'fade-segment':
        ass += buildFadeDialogue(segment);
        break;
      case 'typewriter':
        ass += buildTypewriterDialogue(segment);
        break;
    }
  }

  return ass;
}

function buildStaticDialogue(segment: TranscriptionSegment): string {
  return `Dialogue: 0,${toAssTime(segment.start)},${toAssTime(segment.end)},Default,,0,0,0,,${segment.text}\n`;
}

function buildHighlightDialogue(
  segment: TranscriptionSegment,
  highlightColor: string,
  defaultColor: string,
): string {
  if (segment.words.length === 0) return buildStaticDialogue(segment);

  let text = '';
  const segStart = segment.start;

  for (const word of segment.words) {
    const wordStartMs = Math.round((word.start - segStart) * 1000);
    const wordEndMs = Math.round((word.end - segStart) * 1000);
    text += `{\\c${defaultColor}\\t(${wordStartMs},${wordStartMs},\\c${highlightColor})\\t(${wordEndMs},${wordEndMs},\\c${defaultColor})}${word.word} `;
  }

  return `Dialogue: 0,${toAssTime(segment.start)},${toAssTime(segment.end)},Default,,0,0,0,,${text.trim()}\n`;
}

function buildPopDialogue(
  segment: TranscriptionSegment,
  highlightColor: string,
  defaultColor: string,
): string {
  if (segment.words.length === 0) return buildStaticDialogue(segment);

  let text = '';
  const segStart = segment.start;

  for (const word of segment.words) {
    const wordStartMs = Math.round((word.start - segStart) * 1000);
    const wordEndMs = Math.round((word.end - segStart) * 1000);
    text += `{\\c${defaultColor}\\fscx100\\fscy100\\t(${wordStartMs},${wordStartMs},\\c${highlightColor}\\fscx110\\fscy110)\\t(${wordEndMs},${wordEndMs},\\c${defaultColor}\\fscx100\\fscy100)}${word.word} `;
  }

  return `Dialogue: 0,${toAssTime(segment.start)},${toAssTime(segment.end)},Default,,0,0,0,,${text.trim()}\n`;
}

function buildFadeDialogue(segment: TranscriptionSegment): string {
  return `Dialogue: 0,${toAssTime(segment.start)},${toAssTime(segment.end)},Default,,0,0,0,,{\\fad(150,150)}${segment.text}\n`;
}

function buildTypewriterDialogue(segment: TranscriptionSegment): string {
  if (segment.words.length === 0) return buildStaticDialogue(segment);

  let text = '';
  const segStart = segment.start;

  for (const word of segment.words) {
    const wordStartMs = Math.round((word.start - segStart) * 1000);
    text += `{\\alpha&HFF&\\t(${wordStartMs},${wordStartMs},\\alpha&H00&)\\fscx105\\fscy105\\t(${wordStartMs},${wordStartMs + 100},\\fscx100\\fscy100)}${word.word} `;
  }

  return `Dialogue: 0,${toAssTime(segment.start)},${toAssTime(segment.end)},Default,,0,0,0,,${text.trim()}\n`;
}
