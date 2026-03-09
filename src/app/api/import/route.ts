import { NextRequest, NextResponse } from 'next/server';
import fs from 'fs/promises';
import path from 'path';
import { execFile } from 'child_process';
import { promisify } from 'util';
import { nanoid } from 'nanoid';
import { Project, SourceVideo } from '@/lib/types';
import { FFPROBE_PATH, PROJECTS_DIR } from '@/lib/config';

const execFileAsync = promisify(execFile);

export async function POST(request: NextRequest) {
  try {
    const formData = await request.formData();
    const projectId = formData.get('projectId') as string;
    const file = formData.get('file') as File;

    if (!projectId || !file) {
      return NextResponse.json({ error: 'Project ID and file are required' }, { status: 400 });
    }

    const projectDir = path.join(PROJECTS_DIR, projectId);
    const projectJsonPath = path.join(projectDir, 'project.json');

    // Read project
    const projectData = await fs.readFile(projectJsonPath, 'utf-8');
    const project: Project = JSON.parse(projectData);

    // Save file to source directory
    const sourceDir = path.join(projectDir, 'source');
    const filename = file.name;
    const filePath = path.join(sourceDir, filename);
    const buffer = Buffer.from(await file.arrayBuffer());
    await fs.writeFile(filePath, buffer);

    // Get video metadata via ffprobe
    let width = 1920, height = 1080, duration = 0, fps = 30;
    try {
      const { stdout } = await execFileAsync(FFPROBE_PATH, [
        '-v', 'quiet',
        '-print_format', 'json',
        '-show_format',
        '-show_streams',
        filePath,
      ]);
      const probe = JSON.parse(stdout);
      const videoStream = probe.streams?.find((s: any) => s.codec_type === 'video');
      if (videoStream) {
        width = videoStream.width || 1920;
        height = videoStream.height || 1080;
        const [num, den] = (videoStream.r_frame_rate || '30/1').split('/');
        fps = Math.round(parseInt(num) / parseInt(den));
      }
      duration = parseFloat(probe.format?.duration || '0');
    } catch {
      // ffprobe not available — use defaults
      console.warn('ffprobe not available, using default video metadata');
    }

    const sourceVideo: SourceVideo = {
      id: nanoid(10),
      filename,
      path: `source/${filename}`,
      duration,
      width,
      height,
      fps,
      importedAt: new Date().toISOString(),
    };

    project.sources.push(sourceVideo);
    project.updatedAt = new Date().toISOString();

    await fs.writeFile(projectJsonPath, JSON.stringify(project, null, 2));

    return NextResponse.json(sourceVideo);
  } catch (err) {
    console.error('Import error:', err);
    return NextResponse.json({ error: 'Failed to import video' }, { status: 500 });
  }
}
