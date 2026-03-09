import path from 'path';

// FFmpeg paths — D:\FFMPEG\bin is the known installation location
const FFMPEG_DIR = process.env.FFMPEG_DIR || 'D:/FFMPEG/bin';

export const FFMPEG_PATH = process.env.FFMPEG_PATH || path.join(FFMPEG_DIR, 'ffmpeg.exe');
export const FFPROBE_PATH = process.env.FFPROBE_PATH || path.join(FFMPEG_DIR, 'ffprobe.exe');
export const PROJECTS_DIR = path.join(process.cwd(), 'projects');
export const PYTHON_PATH = process.env.PYTHON_PATH || path.join(process.cwd(), 'venv', 'Scripts', 'python.exe');
