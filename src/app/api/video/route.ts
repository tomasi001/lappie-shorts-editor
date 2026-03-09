import { NextRequest, NextResponse } from 'next/server';
import fs from 'fs';
import path from 'path';
import { stat } from 'fs/promises';
import { PROJECTS_DIR } from '@/lib/config';

export async function GET(request: NextRequest) {
  try {
    const { searchParams } = new URL(request.url);
    const projectId = searchParams.get('projectId');
    const filePath = searchParams.get('path');

    if (!projectId || !filePath) {
      return NextResponse.json({ error: 'projectId and path are required' }, { status: 400 });
    }

    // Prevent path traversal
    const normalizedPath = path.normalize(filePath);
    if (normalizedPath.includes('..')) {
      return NextResponse.json({ error: 'Invalid path' }, { status: 400 });
    }

    const fullPath = path.join(PROJECTS_DIR, projectId, normalizedPath);
    const fileStat = await stat(fullPath);
    const fileSize = fileStat.size;

    const range = request.headers.get('range');

    if (range) {
      const parts = range.replace(/bytes=/, '').split('-');
      const start = parseInt(parts[0], 10);
      // Cap chunk size to 10MB for large files
      const maxChunk = 10 * 1024 * 1024;
      const end = parts[1]
        ? Math.min(parseInt(parts[1], 10), fileSize - 1)
        : Math.min(start + maxChunk - 1, fileSize - 1);
      const chunkSize = end - start + 1;

      const stream = fs.createReadStream(fullPath, { start, end });
      const readableStream = new ReadableStream({
        start(controller) {
          stream.on('data', (chunk) => controller.enqueue(chunk));
          stream.on('end', () => controller.close());
          stream.on('error', (err) => controller.error(err));
        },
      });

      return new Response(readableStream, {
        status: 206,
        headers: {
          'Content-Range': `bytes ${start}-${end}/${fileSize}`,
          'Accept-Ranges': 'bytes',
          'Content-Length': chunkSize.toString(),
          'Content-Type': 'video/mp4',
        },
      });
    }

    const stream = fs.createReadStream(fullPath);
    const readableStream = new ReadableStream({
      start(controller) {
        stream.on('data', (chunk) => controller.enqueue(chunk));
        stream.on('end', () => controller.close());
        stream.on('error', (err) => controller.error(err));
      },
    });

    return new Response(readableStream, {
      headers: {
        'Content-Length': fileSize.toString(),
        'Content-Type': 'video/mp4',
        'Accept-Ranges': 'bytes',
      },
    });
  } catch (err) {
    return NextResponse.json({ error: 'Video not found' }, { status: 404 });
  }
}
