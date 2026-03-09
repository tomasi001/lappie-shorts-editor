'use client';

import { useEffect, useState, useCallback } from 'react';

interface ToastMessage {
  id: string;
  type: 'success' | 'error' | 'info';
  message: string;
}

let addToastFn: ((type: ToastMessage['type'], message: string) => void) | null = null;

export function toast(type: ToastMessage['type'], message: string) {
  addToastFn?.(type, message);
}

export function ToastContainer() {
  const [toasts, setToasts] = useState<ToastMessage[]>([]);

  const addToast = useCallback((type: ToastMessage['type'], message: string) => {
    const id = Math.random().toString(36).slice(2);
    setToasts((prev) => [...prev, { id, type, message }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 4000);
  }, []);

  useEffect(() => {
    addToastFn = addToast;
    return () => { addToastFn = null; };
  }, [addToast]);

  if (toasts.length === 0) return null;

  return (
    <div className="fixed bottom-4 right-4 z-50 flex flex-col gap-2">
      {toasts.map((t) => (
        <div
          key={t.id}
          className={`px-4 py-2.5 rounded-lg text-sm font-medium shadow-lg border animate-in slide-in-from-right ${
            t.type === 'success'
              ? 'bg-accent-success/10 text-accent-success border-accent-success/30'
              : t.type === 'error'
              ? 'bg-accent-error/10 text-accent-error border-accent-error/30'
              : 'bg-bg-tertiary text-text-primary border-border'
          }`}
        >
          {t.message}
        </div>
      ))}
    </div>
  );
}
