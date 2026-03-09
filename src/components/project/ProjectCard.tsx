'use client';

import { Project } from '@/lib/types';
import { Button } from '@/components/ui/Button';
import { useRouter } from 'next/navigation';

interface ProjectCardProps {
  project: Project;
  onDelete: (id: string) => void;
}

export function ProjectCard({ project, onDelete }: ProjectCardProps) {
  const router = useRouter();
  const clipCount = project.clips.length;
  const sourceCount = project.sources.length;

  const timeAgo = getTimeAgo(project.updatedAt);

  return (
    <div
      className="bg-bg-secondary border border-border rounded-xl p-5 hover:border-text-muted transition-colors cursor-pointer group"
      onClick={() => router.push(`/project/${project.id}`)}
    >
      <div className="flex items-start justify-between mb-3">
        <h3 className="text-lg font-semibold text-text-primary truncate pr-2">
          {project.name}
        </h3>
        <Button
          variant="ghost"
          size="sm"
          className="opacity-0 group-hover:opacity-100 shrink-0"
          onClick={(e) => {
            e.stopPropagation();
            onDelete(project.id);
          }}
        >
          Delete
        </Button>
      </div>
      <div className="flex items-center gap-4 text-xs text-text-muted">
        <span>{sourceCount} source{sourceCount !== 1 ? 's' : ''}</span>
        <span>{clipCount} clip{clipCount !== 1 ? 's' : ''}</span>
        <span className="ml-auto">{timeAgo}</span>
      </div>
    </div>
  );
}

function getTimeAgo(dateStr: string): string {
  const diff = Date.now() - new Date(dateStr).getTime();
  const mins = Math.floor(diff / 60000);
  if (mins < 1) return 'just now';
  if (mins < 60) return `${mins}m ago`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  return `${days}d ago`;
}
