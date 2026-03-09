'use client';

import { InputHTMLAttributes } from 'react';

interface SliderProps extends Omit<InputHTMLAttributes<HTMLInputElement>, 'type'> {
  label?: string;
}

export function Slider({ label, className = '', ...props }: SliderProps) {
  return (
    <div className={`flex items-center gap-2 ${className}`}>
      {label && <span className="text-xs text-text-secondary whitespace-nowrap">{label}</span>}
      <input
        type="range"
        className="w-full h-1.5 bg-bg-tertiary rounded-full appearance-none cursor-pointer accent-accent-timeline"
        {...props}
      />
    </div>
  );
}
