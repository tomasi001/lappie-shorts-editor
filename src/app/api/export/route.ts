import { NextRequest, NextResponse } from 'next/server';
import fs from 'fs/promises';
import path from 'path';
import { spawn } from 'child_process';
import { Project } from '@/lib/types';
import { calculateCrop } from '@/lib/ffmpeg';
import { generateAssSubtitles } from '@/lib/subtitles';
import { SUBTITLE_PRESETS } from '@/lib/types';
import { FFMPEG_PATH, PROJECTS_DIR } from '@/lib/config';

const activeExports = new Map<string, { progress: number; status: string; error?: string }>();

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

    if (!clip.transcription) {
      return NextResponse.json({ error: 'Clip has no transcription' }, { status: 400 });
    }

    const style = SUBTITLE_PRESETS.find((p) => p.id === clip.subtitleStyleId) || SUBTITLE_PRESETS[0];
    const { cropW, cropH, cropX, cropY } = calculateCrop(source, clip.crop);
    const duration = clip.outPoint - clip.inPoint;

    // Generate ASS file
    const assContent = generateAssSubtitles(clip.transcription, style);
    const assPath = path.join(projectDir, 'subtitles', `${clipId}.ass`);
    await fs.writeFile(assPath, assContent);

    // Build and run FFmpeg export
    const sourcePath = path.join(projectDir, source.path);
    const outputPath = path.join(projectDir, 'exports', `${clip.name.replace(/[^a-zA-Z0-9]/g, '_')}_${clipId}.mp4`);

    // Update clip export status
    const clipIndex = project.clips.findIndex((c) => c.id === clipId);
    project.clips[clipIndex].exportStatus = 'rendering';
    project.updatedAt = new Date().toISOString();
    await fs.writeFile(projectJsonPath, JSON.stringify(project, null, 2));

    activeExports.set(clipId, { progress: 0, status: 'rendering' });

    const assPathEscaped = assPath.replace(/\\/g, '/').replace(/:/g, '\\:');

    const proc = spawn(FFMPEG_PATH, [
      '-y',
      '-ss', clip.inPoint.toString(),
      '-i', sourcePath,
      '-t', duration.toString(),
      '-vf', `crop=${cropW}:${cropH}:${cropX}:${cropY},scale=1080:1920,ass='${assPathEscaped}'`,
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
    ]);

    proc.stderr.on('data', (data) => {
      const line = data.toString();
      // Parse FFmpeg progress from time= output
      const timeMatch = line.match(/time=(\d+):(\d+):(\d+\.?\d*)/);
      if (timeMatch) {
        const elapsed = parseInt(timeMatch[1]) * 3600 + parseInt(timeMatch[2]) * 60 + parseFloat(timeMatch[3]);
        const progress = Math.min(elapsed / duration, 0.99);
        activeExports.set(clipId, { progress, status: 'rendering' });
      }
    });

    proc.on('close', async (code) => {
      const freshProjectData = await fs.readFile(projectJsonPath, 'utf-8');
      const freshProject: Project = JSON.parse(freshProjectData);
      const idx = freshProject.clips.findIndex((c) => c.id === clipId);

      if (code === 0) {
        freshProject.clips[idx].exportStatus = 'done';
        freshProject.clips[idx].exportPath = `exports/${path.basename(outputPath)}`;
        activeExports.set(clipId, { progress: 1, status: 'done' });
      } else {
        freshProject.clips[idx].exportStatus = 'error';
        activeExports.set(clipId, { progress: 0, status: 'error', error: `FFmpeg exited with code ${code}` });
      }

      freshProject.updatedAt = new Date().toISOString();
      await fs.writeFile(projectJsonPath, JSON.stringify(freshProject, null, 2));
    });

    return NextResponse.json({ started: true, clipId });
  } catch (err) {
    console.error('Export error:', err);
    return NextResponse.json({ error: 'Failed to start export' }, { status: 500 });
  }
}

export { activeExports };
