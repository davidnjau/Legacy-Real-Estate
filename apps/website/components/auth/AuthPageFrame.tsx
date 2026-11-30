import Link from 'next/link';
import { AgencyBrand } from '../brand/AgencyBrand';

export function AuthPageFrame({ children }: { children: React.ReactNode }) {
  return (
    <div className="auth-experience relative isolate min-h-screen overflow-hidden">
      <header className="absolute inset-x-0 top-0 z-20 flex items-center justify-between gap-4 px-5 py-4 sm:px-8 sm:py-5">
        <AgencyBrand />
        <Link
          href="/"
          className="rounded-full border border-white/70 bg-white/75 px-4 py-2 text-xs font-semibold text-[#34513f] shadow-sm backdrop-blur transition hover:border-[#cbd8c8] hover:bg-white"
        >
          Back to website
        </Link>
      </header>
      {children}
      <footer className="absolute inset-x-0 bottom-0 z-10 px-5 pb-4 text-center text-[10px] font-medium tracking-wide text-[#718078] sm:px-8">
        Legacy Agency · Property, in good hands
      </footer>
    </div>
  );
}
