import { NextRequest, NextResponse } from 'next/server';
import fs from 'fs/promises';
import path from 'path';
import { nanoid } from 'nanoid';
import { Project } from '@/lib/types';
import { PROJECTS_DIR } from '@/lib/config';

async function ensureDir(dir: string) {
  await fs.mkdir(dir, { recursive: true });
}

export async function GET() {
  try {
    await ensureDir(PROJECTS_DIR);
    const entries = await fs.readdir(PROJECTS_DIR, { withFileTypes: true });
    const projects: Project[] = [];

    for (const entry of entries) {
      if (!entry.isDirectory()) continue;
      const projectJsonPath = path.join(PROJECTS_DIR, entry.name, 'project.json');
      try {
        const data = await fs.readFile(projectJsonPath, 'utf-8');
        projects.push(JSON.parse(data));
      } catch {
        // Skip directories without valid project.json
      }
    }

    projects.sort((a, b) => new Date(b.updatedAt).getTime() - new Date(a.updatedAt).getTime());
    return NextResponse.json({ projects });
  } catch (err) {
    return NextResponse.json({ error: 'Failed to list projects' }, { status: 500 });
  }
}

export async function POST(request: NextRequest) {
  try {
    const { name } = await request.json();
    if (!name || typeof name !== 'string') {
      return NextResponse.json({ error: 'Name is required' }, { status: 400 });
    }

    const id = nanoid(10);
    const now = new Date().toISOString();
    const projectDir = path.join(PROJECTS_DIR, id);

    // Create project directory structure
    await ensureDir(path.join(projectDir, 'source'));
    await ensureDir(path.join(projectDir, 'clips'));
    await ensureDir(path.join(projectDir, 'transcriptions'));
    await ensureDir(path.join(projectDir, 'subtitles'));
    await ensureDir(path.join(projectDir, 'exports'));

    const project: Project = {
      id,
      name: name.trim(),
      createdAt: now,
      updatedAt: now,
      sources: [],
      clips: [],
    };

    await fs.writeFile(
      path.join(projectDir, 'project.json'),
      JSON.stringify(project, null, 2),
    );

    return NextResponse.json(project);
  } catch (err) {
    return NextResponse.json({ error: 'Failed to create project' }, { status: 500 });
  }
}

export async function PUT(request: NextRequest) {
  try {
    const project: Project = await request.json();
    if (!project.id) {
      return NextResponse.json({ error: 'Project ID is required' }, { status: 400 });
    }

    const projectDir = path.join(PROJECTS_DIR, project.id);
    const projectJsonPath = path.join(projectDir, 'project.json');

    project.updatedAt = new Date().toISOString();
    await fs.writeFile(projectJsonPath, JSON.stringify(project, null, 2));

    return NextResponse.json(project);
  } catch (err) {
    return NextResponse.json({ error: 'Failed to update project' }, { status: 500 });
  }
}

export async function DELETE(request: NextRequest) {
  try {
    const { searchParams } = new URL(request.url);
    const id = searchParams.get('id');
    if (!id) {
      return NextResponse.json({ error: 'Project ID is required' }, { status: 400 });
    }

    const projectDir = path.join(PROJECTS_DIR, id);
    await fs.rm(projectDir, { recursive: true, force: true });

    return NextResponse.json({ success: true });
  } catch (err) {
    return NextResponse.json({ error: 'Failed to delete project' }, { status: 500 });
  }
}
