import type { Metadata } from 'next';

export const metadata: Metadata = {
  title: 'Agence 402 | Réalisations',
  description:
    'POC : activité, offres, secteurs, cas clients et postes ouverts de l’Agence 402, extraits de son site par un LLM local.',
  robots: { index: false, follow: false },
};

export default function Agence402Layout({ children }: { children: React.ReactNode }) {
  return <>{children}</>;
}