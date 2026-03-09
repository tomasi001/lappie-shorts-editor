import { NextRequest, NextResponse } from 'next/server';
import { activeExports } from '../route';

export async function GET(request: NextRequest) {
  const { searchParams } = new URL(request.url);
  const clipId = searchParams.get('clipId');

  if (!clipId) {
    return NextResponse.json({ error: 'clipId is required' }, { status: 400 });
  }

  const status = activeExports.get(clipId);
  if (!status) {
    return NextResponse.json({ progress: 0, status: 'unknown' });
  }

  return NextResponse.json(status);
}
