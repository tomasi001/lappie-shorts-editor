'use client';

import { useRef, useState, useCallback, useEffect } from 'react';
import { useEditorStore } from '@/stores/editorStore';

interface CropFrameProps {
  videoWidth: number;
  videoHeight: number;
  containerWidth: number;
  containerHeight: number;
}

export function CropFrame({ videoWidth, videoHeight, containerWidth, containerHeight }: CropFrameProps) {
  const { cropFrame, setCropFrame } = useEditorStore();
  const overlayRef = useRef<HTMLDivElement>(null);
  const [isDragging, setIsDragging] = useState(false);

  // Calculate the 9:16 crop rectangle in container coordinates
  const targetRatio = 9 / 16;
  const sourceRatio = videoWidth / videoHeight;

  // How the video fits in the container
  const videoScale = Math.min(containerWidth / videoWidth, containerHeight / videoHeight);
  const displayW = videoWidth * videoScale;
  const displayH = videoHeight * videoScale;
  const offsetX = (containerWidth - displayW) / 2;
  const offsetY = (containerHeight - displayH) / 2;

  // Crop size in source pixels
  let cropW: number, cropH: number;
  if (sourceRatio > targetRatio) {
    cropH = videoHeight;
    cropW = Math.round(cropH * targetRatio);
  } else {
    cropW = videoWidth;
    cropH = Math.round(cropW / targetRatio);
  }

  // Crop position in display coordinates
  const cropDisplayW = cropW * videoScale;
  const cropDisplayH = cropH * videoScale;
  const maxCropX = displayW - cropDisplayW;
  const maxCropY = displayH - cropDisplayH;
  const cropDisplayX = offsetX + maxCropX * cropFrame.centerX;
  const cropDisplayY = offsetY + maxCropY * cropFrame.centerY;

  const handleMouseDown = useCallback((e: React.MouseEvent) => {
    e.preventDefault();
    setIsDragging(true);
  }, []);

  useEffect(() => {
    if (!isDragging) return;

    const handleMouseMove = (e: MouseEvent) => {
      const overlay = overlayRef.current;
      if (!overlay) return;
      const rect = overlay.getBoundingClientRect();
      const x = e.clientX - rect.left - offsetX;
      const y = e.clientY - rect.top - offsetY;

      const newCenterX = maxCropX > 0 ? Math.max(0, Math.min(1, (x - cropDisplayW / 2) / maxCropX)) : 0.5;
      const newCenterY = maxCropY > 0 ? Math.max(0, Math.min(1, (y - cropDisplayH / 2) / maxCropY)) : 0.5;

      setCropFrame({
        ...cropFrame,
        centerX: newCenterX,
        centerY: newCenterY,
      });
    };

    const handleMouseUp = () => setIsDragging(false);

    window.addEventListener('mousemove', handleMouseMove);
    window.addEventListener('mouseup', handleMouseUp);
    return () => {
      window.removeEventListener('mousemove', handleMouseMove);
      window.removeEventListener('mouseup', handleMouseUp);
    };
  }, [isDragging, cropFrame, setCropFrame, offsetX, offsetY, maxCropX, maxCropY, cropDisplayW, cropDisplayH]);

  return (
    <div ref={overlayRef} className="absolute inset-0 pointer-events-none">
      {/* Darkened area outside crop */}
      <div className="absolute inset-0 bg-black/50" />
      {/* Crop window */}
      <div
        className="absolute border-2 border-white/80 cursor-move pointer-events-auto"
        style={{
          left: cropDisplayX,
          top: cropDisplayY,
          width: cropDisplayW,
          height: cropDisplayH,
        }}
        onMouseDown={handleMouseDown}
      >
        {/* Clear the darkened area inside the crop */}
        <div className="w-full h-full" style={{ boxShadow: '0 0 0 9999px rgba(0,0,0,0.5)' }} />
        {/* Grid lines */}
        <div className="absolute inset-0">
          <div className="absolute left-1/3 top-0 bottom-0 w-px bg-white/30" />
          <div className="absolute left-2/3 top-0 bottom-0 w-px bg-white/30" />
          <div className="absolute top-1/3 left-0 right-0 h-px bg-white/30" />
          <div className="absolute top-2/3 left-0 right-0 h-px bg-white/30" />
        </div>
      </div>
    </div>
  );
}
