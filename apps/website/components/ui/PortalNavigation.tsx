'use client';

import {
  createContext,
  useContext,
  useCallback,
  useRef,
  useState,
  type MouseEvent,
  type ReactNode,
} from 'react';
import { Menu, X } from 'lucide-react';

type PortalNavigationContextValue = {
  open: boolean;
  openSidebar: (trigger: HTMLButtonElement) => void;
  closeSidebar: (restoreFocus?: boolean) => void;
};

const PortalNavigationContext = createContext<PortalNavigationContextValue | null>(null);

export function PortalNavigationProvider({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const triggerRef = useRef<HTMLButtonElement | null>(null);

  const openSidebar = useCallback((trigger: HTMLButtonElement) => {
    triggerRef.current = trigger;
    setOpen(true);
  }, []);
  const closeSidebar = useCallback((restoreFocus = true) => {
    setOpen(false);
    if (restoreFocus) requestAnimationFrame(() => triggerRef.current?.focus());
  }, []);

  return (
    <PortalNavigationContext.Provider value={{ open, openSidebar, closeSidebar }}>
      {children}
    </PortalNavigationContext.Provider>
  );
}

export function usePortalNavigation() {
  const context = useContext(PortalNavigationContext);
  if (!context) throw new Error('Portal navigation context is unavailable.');
  return context;
}

export function PortalNavigationToggle({ label = 'Portal navigation' }: { label?: string }) {
  const { open, openSidebar, closeSidebar } = usePortalNavigation();

  const handleClick = (event: MouseEvent<HTMLButtonElement>) => {
    if (open) closeSidebar();
    else openSidebar(event.currentTarget);
  };

  return (
    <button
      type="button"
      aria-controls="portal-navigation"
      aria-expanded={open}
      aria-label={`${open ? 'Close' : 'Open'} ${label}`}
      title={`${open ? 'Close' : 'Open'} ${label}`}
      onClick={handleClick}
      className="inline-flex min-h-10 shrink-0 items-center gap-2 rounded-xl border border-[#dfe5df] bg-white/80 px-3 text-xs font-semibold text-[#385343] shadow-sm backdrop-blur transition hover:border-[#cbd8c8] hover:bg-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#83a95d] focus-visible:ring-offset-2 lg:hidden"
    >
      {open ? <X size={17} aria-hidden="true" /> : <Menu size={17} aria-hidden="true" />}
      <span className="hidden sm:inline">{open ? 'Close menu' : 'Menu'}</span>
    </button>
  );
}
