'use client';

import { useSubtitleStore } from '@/stores/subtitleStore';
import { SUBTITLE_PRESETS } from '@/lib/types';

export function SubtitleStylePicker() {
  const { selectedStyle, setSelectedStyle } = useSubtitleStore();

  return (
    <div className="flex gap-2">
      {SUBTITLE_PRESETS.map((preset, idx) => (
        <button
          key={preset.id}
          className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${
            selectedStyle.id === preset.id
              ? 'bg-accent-timeline text-white'
              : 'bg-bg-tertiary text-text-secondary hover:bg-bg-hover'
          }`}
          onClick={() => setSelectedStyle(preset)}
          title={`${preset.name} (${idx + 1})`}
        >
          {preset.name}
        </button>
      ))}
    </div>
  );
}
