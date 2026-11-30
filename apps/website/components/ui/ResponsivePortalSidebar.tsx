'use client';

import { usePathname } from 'next/navigation';
import { useEffect, useRef, useState, type ReactNode } from 'react';
import { X } from 'lucide-react';
import { usePortalNavigation } from './PortalNavigation';

type ResponsivePortalSidebarProps = {
  children: ReactNode;
  label: string;
  className?: string;
  desktopWidthClass?: string;
  fillDesktopHeight?: boolean;
  surface?: 'dark' | 'light';
};

export function ResponsivePortalSidebar({
  children,
  label,
  className = '',
  desktopWidthClass = 'md:w-64',
  surface = 'dark',
}: ResponsivePortalSidebarProps) {
  const pathname = usePathname();
  const { open, closeSidebar } = usePortalNavigation();
  const panelRef = useRef<HTMLElement>(null);
  const isLightSurface = surface === 'light';
  const [isDesktop, setIsDesktop] = useState(false);
  const isDrawerOpen = open && !isDesktop;

  useEffect(() => {
    const desktopQuery = window.matchMedia('(min-width: 1024px)');
    const updateViewport = () => setIsDesktop(desktopQuery.matches);
    updateViewport();
    desktopQuery.addEventListener('change', updateViewport);
    return () => desktopQuery.removeEventListener('change', updateViewport);
  }, []);

  useEffect(() => {
    closeSidebar(false);
  }, [pathname, closeSidebar]);

  useEffect(() => {
    if (isDesktop && open) closeSidebar(false);
  }, [isDesktop, open, closeSidebar]);

  useEffect(() => {
    const panel = panelRef.current;
    if (panel) panel.inert = !isDesktop && !open;
    if (!isDrawerOpen) return;

    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    panel
      ?.querySelector<HTMLElement>('button:not([disabled]), a[href], input:not([disabled])')
      ?.focus();

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        closeSidebar();
        return;
      }

      if (event.key !== 'Tab' || !panel) return;
      const focusable = Array.from(
        panel.querySelectorAll<HTMLElement>(
          'button:not([disabled]), a[href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])',
        ),
      );
      if (focusable.length === 0) return;

      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };

    document.addEventListener('keydown', handleKeyDown);
    return () => {
      document.body.style.overflow = previousOverflow;
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, [isDrawerOpen, isDesktop, open, closeSidebar]);

  return (
    <>
      {isDrawerOpen && (
        <button
          type="button"
          aria-label={`Close ${label}`}
          onClick={() => closeSidebar()}
          className="fixed inset-0 z-50 bg-slate-950/35 backdrop-blur-[2px] transition-opacity duration-300 motion-reduce:transition-none"
        />
      )}
      <aside
        ref={panelRef}
        id="portal-navigation"
        aria-label={label}
        aria-hidden={!isDesktop && !open}
        role={isDrawerOpen ? 'dialog' : undefined}
        aria-modal={isDrawerOpen ? true : undefined}
        data-portal-surface={surface}
        className={`portal-sidebar-glass fixed inset-y-0 left-0 z-[60] flex h-dvh w-[min(20rem,88vw)] shrink-0 flex-col overflow-y-auto overscroll-contain shadow-2xl transition-transform duration-300 ease-out motion-reduce:transition-none lg:static lg:inset-auto lg:z-auto lg:h-full lg:min-h-full lg:translate-x-0 lg:shadow-none lg:transition-none ${desktopWidthClass} ${isDrawerOpen ? 'translate-x-0' : '-translate-x-full'} ${className} ${isLightSurface ? 'text-[#172820]' : 'text-white'}`}
      >
        <div
          className={`flex min-h-14 shrink-0 items-center justify-between border-b px-4 lg:hidden ${
            isLightSurface ? 'border-slate-200/80 text-slate-800' : 'border-white/10 text-white'
          }`}
        >
          <span className="text-sm font-semibold">Navigation</span>
          <button
            type="button"
            aria-label={`Close ${label}`}
            onClick={() => closeSidebar()}
            className={`grid h-11 w-11 place-items-center rounded-xl transition focus-visible:outline-none focus-visible:ring-2 ${
              isLightSurface
                ? 'hover:bg-slate-100/70 focus-visible:ring-emerald-500'
                : 'hover:bg-white/10 focus-visible:ring-emerald-400'
            }`}
          >
            <X size={20} aria-hidden="true" />
          </button>
        </div>
        {children}
      </aside>
    </>
  );
}
