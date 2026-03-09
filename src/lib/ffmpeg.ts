import { SourceVideo, CropFrame } from './types';

export function calculateCrop(source: SourceVideo, crop: CropFrame) {
  const targetRatio = 9 / 16;
  const sourceRatio = source.width / source.height;

  let cropW: number, cropH: number;

  if (sourceRatio > targetRatio) {
    cropH = source.height;
    cropW = Math.round(cropH * targetRatio);
  } else {
    cropW = source.width;
    cropH = Math.round(cropW / targetRatio);
  }

  const cropX = Math.round((source.width - cropW) * crop.centerX);
  const cropY = Math.round((source.height - cropH) * crop.centerY);

  return {
    cropW,
    cropH,
    cropX: Math.max(0, Math.min(cropX, source.width - cropW)),
    cropY: Math.max(0, Math.min(cropY, source.height - cropH)),
  };
}

export function buildExtractAudioCommand(
  sourcePath: string,
  inPoint: number,
  duration: number,
  outputPath: string,
): string[] {
  return [
    'ffmpeg', '-y',
    '-ss', inPoint.toString(),
    '-i', sourcePath,
    '-t', duration.toString(),
    '-vn',
    '-acodec', 'pcm_s16le',
    '-ar', '16000',
    '-ac', '1',
    outputPath,
  ];
}

export function buildExportCommand(
  sourcePath: string,
  inPoint: number,
  duration: number,
  cropW: number,
  cropH: number,
  cropX: number,
  cropY: number,
  assPath: string,
  outputPath: string,
): string[] {
  return [
    'ffmpeg', '-y',
    '-ss', inPoint.toString(),
    '-i', sourcePath,
    '-t', duration.toString(),
    '-vf', `crop=${cropW}:${cropH}:${cropX}:${cropY},scale=1080:1920,ass=${assPath}`,
    '-c:v', 'libx264',
    '-preset', 'medium',
    '-crf', '18',
    '-profile:v', 'high',
    '-c:a', 'aac',
    '-b:a', '128k',
    '-ar', '44100',
    '-r', '30',
    '-pix_fmt', 'yuv420p',
    '-movflags', '+faststart',
    outputPath,
  ];
}

export function buildProbeCommand(filePath: string): string[] {
  return [
    'ffprobe',
    '-v', 'quiet',
    '-print_format', 'json',
    '-show_format',
    '-show_streams',
    filePath,
  ];
}
