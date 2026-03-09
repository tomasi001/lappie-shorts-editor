import { create } from 'zustand';
import { Project } from '@/lib/types';

interface ProjectState {
  projects: Project[];
  activeProjectId: string | null;
  loading: boolean;

  setProjects: (projects: Project[]) => void;
  setActiveProject: (id: string | null) => void;
  setLoading: (loading: boolean) => void;
  updateProject: (project: Project) => void;

  fetchProjects: () => Promise<void>;
  createProject: (name: string) => Promise<Project | null>;
  deleteProject: (id: string) => Promise<void>;
}

export const useProjectStore = create<ProjectState>((set, get) => ({
  projects: [],
  activeProjectId: null,
  loading: false,

  setProjects: (projects) => set({ projects }),
  setActiveProject: (id) => set({ activeProjectId: id }),
  setLoading: (loading) => set({ loading }),
  updateProject: (project) =>
    set((state) => ({
      projects: state.projects.map((p) => (p.id === project.id ? project : p)),
    })),

  fetchProjects: async () => {
    set({ loading: true });
    try {
      const res = await fetch('/api/projects');
      const data = await res.json();
      set({ projects: data.projects ?? [] });
    } catch (err) {
      console.error('Failed to fetch projects:', err);
    } finally {
      set({ loading: false });
    }
  },

  createProject: async (name: string) => {
    try {
      const res = await fetch('/api/projects', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name }),
      });
      const project = await res.json();
      set((state) => ({ projects: [...state.projects, project] }));
      return project;
    } catch (err) {
      console.error('Failed to create project:', err);
      return null;
    }
  },

  deleteProject: async (id: string) => {
    try {
      await fetch(`/api/projects?id=${id}`, { method: 'DELETE' });
      set((state) => ({
        projects: state.projects.filter((p) => p.id !== id),
        activeProjectId: state.activeProjectId === id ? null : state.activeProjectId,
      }));
    } catch (err) {
      console.error('Failed to delete project:', err);
    }
  },
}));
