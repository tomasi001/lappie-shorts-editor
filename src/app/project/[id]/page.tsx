'use client';

import { useEffect, useState, useCallback, use } from 'react';
import { useRouter } from 'next/navigation';
import { Project, Clip, SourceVideo } from '@/lib/types';
import { useEditorStore } from '@/stores/editorStore';
import { useSubtitleStore } from '@/stores/subtitleStore';
import { SUBTITLE_PRESETS } from '@/lib/types';
import { VideoPlayer } from '@/components/editor/VideoPlayer';
import { Timeline } from '@/components/editor/Timeline';
import { ClipControls } from '@/components/editor/ClipControls';
import { CropFrame } from '@/components/editor/CropFrame';
import { SubtitleOverlay } from '@/components/editor/SubtitleOverlay';
import { SubtitleEditor } from '@/components/editor/SubtitleEditor';
import { SubtitleStylePicker } from '@/components/editor/SubtitleStylePicker';
import { ImportDropzone } from '@/components/project/ImportDropzone';
import { Button } from '@/components/ui/Button';
import { ProgressBar } from '@/components/ui/ProgressBar';
import { ToastContainer, toast } from '@/components/ui/Toast';
import { formatTime } from '@/lib/timeline';
import { nanoid } from 'nanoid';

export default function EditorPage({ params }: { params: Promise<{ id: string }> }) {
  const { id: projectId } = use(params);
  const router = useRouter();
  const [project, setProject] = useState<Project | null>(null);
  const [loading, setLoading] = useState(true);
  const [showShortcuts, setShowShortcuts] = useState(false);

  const {
    currentSource,
    setCurrentSource,
    inPoint,
    outPoint,
    setInPoint,
    setOutPoint,
    activeClip,
    setActiveClip,
    cropFrame,
    currentTime,
    setCurrentTime,
    reset,
  } = useEditorStore();

  const {
    transcription,
    selectedStyle,
    isTranscribing,
    transcriptionProgress,
    setTranscription,
    setSelectedStyle,
    setIsTranscribing,
    setTranscriptionProgress,
  } = useSubtitleStore();

  // Fetch project data
  const fetchProject = useCallback(async () => {
    try {
      const res = await fetch('/api/projects');
      const data = await res.json();
      const proj = data.projects?.find((p: Project) => p.id === projectId);
      if (proj) {
        setProject(proj);
        // Auto-select first source if available
        if (proj.sources.length > 0) {
          const current = useEditorStore.getState().currentSource;
          if (!current) {
            setCurrentSource(proj.sources[0]);
          }
        }
      }
    } catch (err) {
      console.error('Failed to fetch project:', err);
    } finally {
      setLoading(false);
    }
  }, [projectId, setCurrentSource]);

  useEffect(() => {
    fetchProject();
    return () => reset();
  }, []);  // eslint-disable-line react-hooks/exhaustive-deps

  // Keyboard shortcuts
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      // Don't handle when typing in inputs
      if ((e.target as HTMLElement).tagName === 'INPUT' || (e.target as HTMLElement).tagName === 'TEXTAREA') return;

      const controls = (window as any).__videoControls;

      switch (e.key) {
        case ' ':
          e.preventDefault();
          controls?.togglePlay();
          break;
        case 'j':
        case 'J':
          controls?.skip(-2);
          break;
        case 'l':
        case 'L':
          controls?.skip(2);
          break;
        case 'k':
        case 'K':
          controls?.togglePlay();
          break;
        case 'i':
        case 'I':
          setInPoint(currentTime);
          toast('info', `In point: ${formatTime(currentTime)}`);
          break;
        case 'o':
        case 'O':
          setOutPoint(currentTime);
          toast('info', `Out point: ${formatTime(currentTime)}`);
          break;
        case 'Enter':
          if (!e.metaKey && !e.ctrlKey) {
            handleCreateClip();
          } else {
            handleExport();
          }
          break;
        case 'ArrowLeft':
          if (e.shiftKey) controls?.skip(-10);
          else controls?.stepFrame(-1);
          break;
        case 'ArrowRight':
          if (e.shiftKey) controls?.skip(10);
          else controls?.stepFrame(1);
          break;
        case '1': case '2': case '3': case '4': case '5':
          setSelectedStyle(SUBTITLE_PRESETS[parseInt(e.key) - 1]);
          break;
        case '?':
          setShowShortcuts((prev) => !prev);
          break;
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [currentTime, setInPoint, setOutPoint, setSelectedStyle]);

  // Create clip
  const handleCreateClip = useCallback(async () => {
    if (!project || !currentSource || inPoint === null || outPoint === null || inPoint >= outPoint) return;

    const clipNum = project.clips.length + 1;
    const clip: Clip = {
      id: nanoid(10),
      sourceId: currentSource.id,
      name: `Clip ${clipNum}`,
      inPoint,
      outPoint,
      crop: { ...cropFrame },
      subtitleStyleId: selectedStyle.id,
      transcription: null,
      exportStatus: 'idle',
      exportPath: null,
    };

    const updated = { ...project, clips: [...project.clips, clip], updatedAt: new Date().toISOString() };

    // Save to server
    try {
      await fetch('/api/projects', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(updated),
      });
    } catch {
      // PUT not implemented yet — save via local state only
    }

    setProject(updated);
    setActiveClip(clip);
    toast('success', `Created ${clip.name}`);
  }, [project, currentSource, inPoint, outPoint, cropFrame, selectedStyle, setActiveClip]);

  // Transcribe clip
  const handleTranscribe = useCallback(async () => {
    if (!activeClip) return;

    setIsTranscribing(true);
    setTranscriptionProgress(0);

    try {
      const res = await fetch('/api/transcribe', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ projectId, clipId: activeClip.id }),
      });

      if (!res.ok) throw new Error('Failed to start transcription');

      // Poll for progress
      const pollInterval = setInterval(async () => {
        const statusRes = await fetch(`/api/transcribe/status?clipId=${activeClip.id}`);
        const status = await statusRes.json();

        setTranscriptionProgress(status.progress);

        if (status.status === 'done') {
          clearInterval(pollInterval);
          setIsTranscribing(false);
          // Reload project to get transcription
          await fetchProject();
          toast('success', 'Transcription complete');
        } else if (status.status === 'error') {
          clearInterval(pollInterval);
          setIsTranscribing(false);
          toast('error', status.error || 'Transcription failed');
        }
      }, 1000);
    } catch (err) {
      setIsTranscribing(false);
      toast('error', 'Failed to start transcription. Make sure FFmpeg and faster-whisper are installed.');
    }
  }, [activeClip, projectId, fetchProject, setIsTranscribing, setTranscriptionProgress]);

  // Export clip
  const handleExport = useCallback(async () => {
    if (!activeClip) return;

    try {
      const res = await fetch('/api/export', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ projectId, clipId: activeClip.id }),
      });

      if (!res.ok) throw new Error('Failed to start export');

      toast('info', 'Export started...');

      // Poll for progress
      const pollInterval = setInterval(async () => {
        const statusRes = await fetch(`/api/export/status?clipId=${activeClip.id}`);
        const status = await statusRes.json();

        if (status.status === 'done') {
          clearInterval(pollInterval);
          await fetchProject();
          toast('success', 'Export complete!');
        } else if (status.status === 'error') {
          clearInterval(pollInterval);
          toast('error', status.error || 'Export failed');
        }
      }, 1000);
    } catch (err) {
      toast('error', 'Failed to start export');
    }
  }, [activeClip, projectId, fetchProject]);

  // Load clip transcription when active clip changes
  useEffect(() => {
    if (activeClip?.transcription) {
      setTranscription(activeClip.transcription);
    } else {
      setTranscription(null);
    }
  }, [activeClip, setTranscription]);

  if (loading) {
    return <div className="flex items-center justify-center h-screen text-text-muted">Loading...</div>;
  }

  if (!project) {
    return <div className="flex items-center justify-center h-screen text-text-muted">Project not found</div>;
  }

  return (
    <div className="h-screen flex flex-col bg-bg-primary overflow-hidden">
      {/* Header */}
      <header className="flex items-center justify-between px-4 py-2 bg-bg-secondary border-b border-border shrink-0">
        <div className="flex items-center gap-3">
          <Button variant="ghost" size="sm" onClick={() => router.push('/')}>
            Back
          </Button>
          <h1 className="text-sm font-semibold">{project.name}</h1>
          {/* Source selector */}
          {project.sources.length > 0 && (
            <select
              className="bg-bg-tertiary border border-border rounded px-2 py-1 text-xs text-text-secondary"
              value={currentSource?.id || ''}
              onChange={(e) => {
                const src = project.sources.find((s) => s.id === e.target.value);
                if (src) setCurrentSource(src);
              }}
            >
              {project.sources.map((src) => (
                <option key={src.id} value={src.id}>{src.filename}</option>
              ))}
            </select>
          )}
        </div>
        <div className="flex items-center gap-2">
          <Button variant="secondary" size="sm" onClick={() => {
            const input = document.createElement('input');
            input.type = 'file';
            input.accept = 'video/*,.mp4,.mov,.mkv';
            input.multiple = true;
            input.onchange = async () => {
              const files = Array.from(input.files || []);
              for (const file of files) {
                const formData = new FormData();
                formData.append('projectId', projectId);
                formData.append('file', file);
                try {
                  const res = await fetch('/api/import', { method: 'POST', body: formData });
                  if (res.ok) {
                    const source = await res.json();
                    toast('success', `Imported ${file.name}`);
                    setCurrentSource(source);
                  }
                } catch { toast('error', `Failed to import ${file.name}`); }
              }
              await fetchProject();
            };
            input.click();
          }}>
            + Import
          </Button>
          <Button variant="ghost" size="sm" onClick={() => setShowShortcuts(true)}>?</Button>
          {activeClip && (
            <Button
              variant="primary"
              size="sm"
              onClick={handleExport}
              disabled={!activeClip.transcription}
            >
              Export
            </Button>
          )}
        </div>
      </header>

      {/* Main content */}
      <div className="flex-1 flex overflow-hidden">
        {/* Left: Video + Timeline */}
        <div className="flex-1 flex flex-col min-w-0">
          {/* Video area */}
          <div className="flex-1 flex gap-2 p-2 min-h-0">
            {/* Source video with crop overlay */}
            <div className="flex-1 relative bg-black rounded-lg overflow-hidden">
              {currentSource ? (
                <>
                  <VideoPlayer projectId={projectId} videoPath={currentSource.path} />
                  <CropFrame
                    videoWidth={currentSource.width}
                    videoHeight={currentSource.height}
                    containerWidth={800}
                    containerHeight={500}
                  />
                </>
              ) : (
                <div className="flex items-center justify-center h-full p-8">
                  <ImportDropzone projectId={projectId} onImported={async () => {
                    await fetchProject();
                    // Auto-select newly imported source
                    const res = await fetch('/api/projects');
                    const data = await res.json();
                    const proj = data.projects?.find((p: Project) => p.id === projectId);
                    if (proj?.sources?.length > 0) {
                      setCurrentSource(proj.sources[proj.sources.length - 1]);
                      setProject(proj);
                    }
                  }} />
                </div>
              )}
            </div>

            {/* 9:16 Preview */}
            <div className="w-48 shrink-0 bg-black rounded-lg overflow-hidden flex items-center justify-center">
              <div className="w-full aspect-[9/16] bg-bg-tertiary rounded relative overflow-hidden">
                {activeClip && currentSource && (
                  <SubtitleOverlay
                    width={270}
                    height={480}
                    clipInPoint={activeClip.inPoint}
                  />
                )}
                <div className="absolute inset-0 flex items-center justify-center text-text-muted text-xs">
                  {!activeClip ? '9:16 Preview' : ''}
                </div>
              </div>
            </div>
          </div>

          {/* Controls + Timeline */}
          <div className="px-2 pb-1 shrink-0">
            <ClipControls onCreateClip={handleCreateClip} />
          </div>
          <div className="px-2 pb-2 shrink-0">
            <Timeline
              clips={project.clips}
              onSeek={(time) => {
                const controls = (window as any).__videoControls;
                controls?.seekTo(time);
              }}
            />
          </div>
        </div>

        {/* Right sidebar: Clips + Subtitles */}
        <div className="w-80 shrink-0 border-l border-border flex flex-col bg-bg-secondary">
          {/* Clip list */}
          <div className="border-b border-border">
            <div className="px-3 py-2 text-xs font-semibold text-text-secondary uppercase tracking-wider">
              Clips ({project.clips.length})
            </div>
            <div className="max-h-40 overflow-y-auto">
              {project.clips.length === 0 ? (
                <div className="px-3 py-4 text-xs text-text-muted text-center">
                  Set in/out points and create a clip
                </div>
              ) : (
                project.clips.map((clip) => (
                  <div
                    key={clip.id}
                    className={`px-3 py-2 cursor-pointer text-sm flex items-center justify-between transition-colors ${
                      activeClip?.id === clip.id
                        ? 'bg-accent-timeline/10 text-text-primary'
                        : 'text-text-secondary hover:bg-bg-hover'
                    }`}
                    onClick={() => {
                      setActiveClip(clip);
                      const controls = (window as any).__videoControls;
                      controls?.seekTo(clip.inPoint);
                    }}
                  >
                    <span className="truncate">{clip.name}</span>
                    <span className="text-xs text-text-muted font-mono ml-2">
                      {formatTime(clip.inPoint)}-{formatTime(clip.outPoint)}
                    </span>
                  </div>
                ))
              )}
            </div>
          </div>

          {/* Subtitle section */}
          <div className="flex-1 flex flex-col min-h-0">
            <div className="px-3 py-2 flex items-center justify-between border-b border-border">
              <span className="text-xs font-semibold text-text-secondary uppercase tracking-wider">
                Subtitles
              </span>
              <div className="flex items-center gap-2">
                <SubtitleStylePicker />
                {activeClip && !isTranscribing && (
                  <Button variant="secondary" size="sm" onClick={handleTranscribe}>
                    Transcribe
                  </Button>
                )}
              </div>
            </div>

            {isTranscribing && (
              <div className="px-3 py-2">
                <ProgressBar progress={transcriptionProgress} label="Transcribing..." />
              </div>
            )}

            <div className="flex-1 overflow-y-auto">
              <SubtitleEditor />
            </div>
          </div>
        </div>
      </div>

      {/* Shortcuts modal */}
      {showShortcuts && (
        <div
          className="fixed inset-0 bg-black/60 z-50 flex items-center justify-center"
          onClick={() => setShowShortcuts(false)}
        >
          <div
            className="bg-bg-secondary border border-border rounded-xl p-6 max-w-md w-full"
            onClick={(e) => e.stopPropagation()}
          >
            <h2 className="text-lg font-semibold mb-4">Keyboard Shortcuts</h2>
            <div className="grid grid-cols-2 gap-y-2 text-sm">
              {[
                ['Space', 'Play / Pause'],
                ['J', 'Rewind 2s'],
                ['L', 'Forward 2s'],
                ['K', 'Pause'],
                ['I', 'Set in-point'],
                ['O', 'Set out-point'],
                ['Enter', 'Create clip'],
                ['Arrow Left/Right', 'Frame step'],
                ['Shift + Arrows', 'Skip 10s'],
                ['1-5', 'Subtitle preset'],
                ['Cmd+Enter', 'Export clip'],
                ['?', 'Toggle shortcuts'],
              ].map(([key, action]) => (
                <div key={key} className="contents">
                  <kbd className="text-xs bg-bg-tertiary px-2 py-1 rounded font-mono">{key}</kbd>
                  <span className="text-text-secondary">{action}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      <ToastContainer />
    </div>
  );
}
