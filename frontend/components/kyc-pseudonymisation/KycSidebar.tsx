'use client';

import { cn } from '@/lib/utils';

export type KycView = 'exemples' | 'direct' | 'methode';

interface Props {
  activeView: KycView;
  onViewChange: (v: KycView) => void;
}

const VIEWS: { id: KycView; label: string; icon: string }[] = [
  { id: 'exemples', label: 'Exemples',          icon: '🗂️' },
  { id: 'direct',   label: 'Test en direct',    icon: '⚡' },
  { id: 'methode',  label: 'Méthode et limites', icon: '📐' },
];

// Mobile : rangée d'onglets horizontale ; à partir de md : menu latéral vertical (comme SG)
export default function KycSidebar({ activeView, onViewChange }: Props) {
  return (
    <aside className="w-full md:w-64 shrink-0">
      <div className="border rounded-lg bg-white overflow-hidden">
        <p className="hidden md:block text-xs font-semibold text-gray-500 uppercase tracking-wide px-4 py-3 border-b">
          Vue
        </p>
        <div className="flex md:block">
          {VIEWS.map(({ id, label, icon }) => (
            <button
              key={id}
              onClick={() => onViewChange(id)}
              className={cn(
                'flex-1 md:w-full flex flex-col md:flex-row items-center gap-1 md:gap-3 px-2 py-2 md:px-4 md:py-3',
                'text-xs md:text-sm font-medium transition-colors text-center md:text-left',
                activeView === id
                  ? 'bg-blue-50 text-blue-700'
                  : 'text-gray-600 hover:bg-gray-50'
              )}
            >
              <span>{icon}</span>
              <span>{label}</span>
            </button>
          ))}
        </div>
      </div>
    </aside>
  );
}
