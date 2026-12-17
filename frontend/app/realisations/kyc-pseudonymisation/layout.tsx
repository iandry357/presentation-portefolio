import type { Metadata } from 'next';

export const metadata: Metadata = {
  title: 'KYC pseudonymisation | Réalisations',
  description:
    'POC : pseudonymisation de formulaires KYC scannés (OCR local, NER zero-shot GLiNER2 + règles, pseudonymes cohérents, contrôle des fuites).',
  robots: { index: false, follow: false },
};

export default function KycPseudonymisationLayout({ children }: { children: React.ReactNode }) {
  return <>{children}</>;
}
