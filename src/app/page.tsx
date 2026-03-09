'use client';

import { useEffect, useState } from 'react';
import { useProjectStore } from '@/stores/projectStore';
import { ProjectCard } from '@/components/project/ProjectCard';
import { Button } from '@/components/ui/Button';
import { ToastContainer, toast } from '@/components/ui/Toast';

export default function Home() {
  const { projects, loading, fetchProjects, createProject, deleteProject } = useProjectStore();
  const [showNewProject, setShowNewProject] = useState(false);
  const [newName, setNewName] = useState('');

  useEffect(() => {
    fetchProjects();
  }, [fetchProjects]);

  const handleCreate = async () => {
    if (!newName.trim()) return;
    const project = await createProject(newName.trim());
    if (project) {
      toast('success', `Created "${project.name}"`);
      setNewName('');
      setShowNewProject(false);
    }
  };

  const handleDelete = async (id: string) => {
    const project = projects.find((p) => p.id === id);
    if (!confirm(`Delete "${project?.name}"? This cannot be undone.`)) return;
    await deleteProject(id);
    toast('info', 'Project deleted');
  };

  return (
    <div className="min-h-screen bg-bg-primary">
      <div className="max-w-4xl mx-auto px-6 py-12">
        {/* Header */}
        <div className="flex items-center justify-between mb-10">
          <div>
            <h1 className="text-3xl font-bold text-text-primary">Lappie Shorts</h1>
            <p className="text-text-muted mt-1">Turn long-form footage into polished vertical shorts</p>
          </div>
          <Button variant="primary" onClick={() => setShowNewProject(true)}>
            New Project
          </Button>
        </div>

        {/* New Project Dialog */}
        {showNewProject && (
          <div className="bg-bg-secondary border border-border rounded-xl p-5 mb-6">
            <h3 className="text-sm font-semibold text-text-secondary mb-3">New Project</h3>
            <div className="flex gap-3">
              <input
                type="text"
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && handleCreate()}
                placeholder="Project name..."
                className="flex-1 bg-bg-tertiary border border-border rounded-lg px-3 py-2 text-sm text-text-primary placeholder:text-text-muted"
                autoFocus
              />
              <Button variant="primary" onClick={handleCreate}>
                Create
              </Button>
              <Button variant="ghost" onClick={() => { setShowNewProject(false); setNewName(''); }}>
                Cancel
              </Button>
            </div>
          </div>
        )}

        {/* Project List */}
        {loading ? (
          <div className="text-center text-text-muted py-20">Loading projects...</div>
        ) : projects.length === 0 ? (
          <div className="text-center py-20">
            <p className="text-text-muted text-lg mb-4">No projects yet</p>
            <Button variant="primary" onClick={() => setShowNewProject(true)}>
              Create your first project
            </Button>
          </div>
        ) : (
          <div className="grid gap-4 grid-cols-1 sm:grid-cols-2 lg:grid-cols-3">
            {projects.map((project) => (
              <ProjectCard
                key={project.id}
                project={project}
                onDelete={handleDelete}
              />
            ))}
          </div>
        )}
      </div>
      <ToastContainer />
    </div>
  );
}
