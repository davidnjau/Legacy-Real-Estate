// app/layout.tsx
import type { Metadata } from 'next';
import { PortalNavigationProvider } from '../components/ui/PortalNavigation';
import './globals.css';

export const metadata: Metadata = {
  title: 'Legacy Agency | Property, in good hands',
  description:
    'Manage property portfolios, rental finances, leasing and resident service in one connected workspace with Legacy Agency.',
  openGraph: {
    title: 'Legacy Agency | Property, in good hands',
    description:
      'Manage property portfolios, rental finances, leasing and resident service in one connected workspace with Legacy Agency.',
    type: 'website',
  },
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body className="font-sans bg-slate-50 text-slate-900 antialiased">
        <PortalNavigationProvider>{children}</PortalNavigationProvider>
      </body>
    </html>
  );
}