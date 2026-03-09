import { NextRequest, NextResponse } from 'next/server';
import fs from 'fs/promises';
import path from 'path';
import { execFile, spawn } from 'child_process';
import { promisify } from 'util';
import { Project } from '@/lib/types';
import { FFMPEG_PATH, PROJECTS_DIR, PYTHON_PATH } from '@/lib/config';

const execFileAsync = promisify(execFile);

// Track active transcriptions
const activeTranscriptions = new Map<string, { progress: number; status: string; error?: string }>();

export async function POST(request: NextRequest) {
  try {
    const { projectId, clipId } = await request.json();

    if (!projectId || !clipId) {
      return NextResponse.json({ error: 'projectId and clipId are required' }, { status: 400 });
    }

    const projectDir = path.join(PROJECTS_DIR, projectId);
    const projectJsonPath = path.join(projectDir, 'project.json');
    const projectData = await fs.readFile(projectJsonPath, 'utf-8');
    const project: Project = JSON.parse(projectData);

    const clip = project.clips.find((c) => c.id === clipId);
    if (!clip) {
      return NextResponse.json({ error: 'Clip not found' }, { status: 404 });
    }

    const source = project.sources.find((s) => s.id === clip.sourceId);
    if (!source) {
      return NextResponse.json({ error: 'Source video not found' }, { status: 404 });
    }

    const sourcePath = path.join(projectDir, source.path);
    const audioPath = path.join(projectDir, 'clips', `${clipId}.wav`);
    const outputJsonPath = path.join(projectDir, 'transcriptions', `${clipId}.json`);
    const duration = clip.outPoint - clip.inPoint;

    // Extract audio
    activeTranscriptions.set(clipId, { progress: 0, status: 'extracting_audio' });

    try {
      await execFileAsync(FFMPEG_PATH, [
        '-y',
        '-ss', clip.inPoint.toString(),
        '-i', sourcePath,
        '-t', duration.toString(),
        '-vn',
        '-acodec', 'pcm_s16le',
        '-ar', '16000',
        '-ac', '1',
        audioPath,
      ]);
    } catch (err) {
      activeTranscriptions.set(clipId, { progress: 0, status: 'error', error: 'Failed to extract audio. Is FFmpeg installed?' });
      return NextResponse.json({ error: 'Failed to extract audio' }, { status: 500 });
    }

    // Run transcription in background
    activeTranscriptions.set(clipId, { progress: 0.1, status: 'transcribing' });

    const scriptPath = path.join(process.cwd(), 'scripts', 'transcribe.py');
    const proc = spawn(PYTHON_PATH, [
      scriptPath,
      audioPath,
      outputJsonPath,
      '--model', 'medium',
      '--language', 'en',
    ]);

    proc.stderr.on('data', (data) => {
      const line = data.toString().trim();
      try {
        const progress = JSON.parse(line);
        if (progress.progress !== undefined) {
          activeTranscriptions.set(clipId, {
            progress: 0.1 + progress.progress * 0.9,
            status: progress.status || 'transcribing',
          });
        }
      } catch {
        // Not JSON progress line
      }
    });

    proc.on('close', async (code) => {
      if (code === 0) {
        try {
          // Read transcription and update project
          const transcriptionData = await fs.readFile(outputJsonPath, 'utf-8');
          const transcription = JSON.parse(transcriptionData);

          const freshProjectData = await fs.readFile(projectJsonPath, 'utf-8');
          const freshProject: Project = JSON.parse(freshProjectData);
          const clipIndex = freshProject.clips.findIndex((c) => c.id === clipId);
          if (clipIndex !== -1) {
            freshProject.clips[clipIndex].transcription = transcription;
            freshProject.updatedAt = new Date().toISOString();
            await fs.writeFile(projectJsonPath, JSON.stringify(freshProject, null, 2));
          }

          activeTranscriptions.set(clipId, { progress: 1, status: 'done' });
        } catch {
          activeTranscriptions.set(clipId, { progress: 0, status: 'error', error: 'Failed to save transcription' });
        }
      } else {
        activeTranscriptions.set(clipId, { progress: 0, status: 'error', error: `Transcription failed with code ${code}` });
      }
    });

    return NextResponse.json({ started: true, clipId });
  } catch (err) {
    console.error('Transcribe error:', err);
    return NextResponse.json({ error: 'Failed to start transcription' }, { status: 500 });
  }
}

export { activeTranscriptions };
