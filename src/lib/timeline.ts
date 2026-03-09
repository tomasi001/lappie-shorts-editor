export function formatTime(seconds: number): string {
  const mins = Math.floor(seconds / 60);
  const secs = Math.floor(seconds % 60);
  const ms = Math.floor((seconds % 1) * 100);
  return `${mins}:${secs.toString().padStart(2, '0')}.${ms.toString().padStart(2, '0')}`;
}

export function parseTime(timeStr: string): number {
  const [minPart, secPart] = timeStr.split(':');
  const mins = parseInt(minPart, 10);
  const secs = parseFloat(secPart);
  return mins * 60 + secs;
}

export function clamp(value: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, value));
}

export function getClipDuration(inPoint: number, outPoint: number): number {
  return outPoint - inPoint;
}
