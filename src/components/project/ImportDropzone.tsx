'use client';

import { useState, useCallback, DragEvent } from 'react';
import { toast } from '@/components/ui/Toast';

interface ImportDropzoneProps {
  projectId: string;
  onImported: () => void;
}

export function ImportDropzone({ projectId, onImported }: ImportDropzoneProps) {
  const [isDragging, setIsDragging] = useState(false);
  const [isUploading, setIsUploading] = useState(false);

  const handleDrop = useCallback(
    async (e: DragEvent) => {
      e.preventDefault();
      setIsDragging(false);

      const files = Array.from(e.dataTransfer.files).filter((f) =>
        f.type.startsWith('video/') || /\.(mp4|mov|mkv|avi|webm)$/i.test(f.name)
      );

      if (files.length === 0) {
        toast('error', 'No video files detected');
        return;
      }

      setIsUploading(true);

      for (const file of files) {
        try {
          const formData = new FormData();
          formData.append('projectId', projectId);
          formData.append('file', file);

          const res = await fetch('/api/import', { method: 'POST', body: formData });
          if (!res.ok) throw new Error('Import failed');

          toast('success', `Imported ${file.name}`);
        } catch {
          toast('error', `Failed to import ${file.name}`);
        }
      }

      setIsUploading(false);
      onImported();
    },
    [projectId, onImported]
  );

  const handleFileSelect = useCallback(async () => {
    const input = document.createElement('input');
    input.type = 'file';
    input.accept = 'video/*,.mp4,.mov,.mkv,.avi,.webm';
    input.multiple = true;
    input.onchange = async () => {
      const files = Array.from(input.files || []);
      if (files.length === 0) return;

      setIsUploading(true);

      for (const file of files) {
        try {
          const formData = new FormData();
          formData.append('projectId', projectId);
          formData.append('file', file);

          const res = await fetch('/api/import', { method: 'POST', body: formData });
          if (!res.ok) throw new Error('Import failed');

          toast('success', `Imported ${file.name}`);
        } catch {
          toast('error', `Failed to import ${file.name}`);
        }
      }

      setIsUploading(false);
      onImported();
    };
    input.click();
  }, [projectId, onImported]);

  return (
    <div
      className={`border-2 border-dashed rounded-xl p-8 text-center transition-colors cursor-pointer ${
        isDragging
          ? 'border-accent-timeline bg-accent-timeline/5'
          : 'border-border hover:border-text-muted'
      }`}
      onDragOver={(e) => {
        e.preventDefault();
        setIsDragging(true);
      }}
      onDragLeave={() => setIsDragging(false)}
      onDrop={handleDrop}
      onClick={handleFileSelect}
    >
      {isUploading ? (
        <div className="text-text-secondary">
          <div className="text-2xl mb-2">Importing...</div>
          <p className="text-sm text-text-muted">This may take a moment for large files</p>
        </div>
      ) : (
        <div className="text-text-secondary">
          <div className="text-2xl mb-2">Drop video files here</div>
          <p className="text-sm text-text-muted">
            or click to browse — MP4, MOV, MKV, AVI, WebM
          </p>
        </div>
      )}
    </div>
  );
}
