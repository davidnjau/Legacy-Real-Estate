import Link from 'next/link';

type AgencyMarkProps = {
  size?: 'small' | 'default';
};

type AgencyBrandProps = AgencyMarkProps & {
  href?: string;
  className?: string;
  compact?: boolean;
};

export function AgencyMark({ size = 'default' }: AgencyMarkProps) {
  const isSmall = size === 'small';
  return (
    <span
      className={`relative grid shrink-0 place-items-center overflow-hidden rounded-[1.05rem] bg-[#173b2d] text-[#d7f06a] shadow-[0_6px_18px_rgba(23,59,45,0.2)] ${
        isSmall ? 'size-9 rounded-xl' : 'size-11'
      }`}
    >
      <svg aria-hidden="true" viewBox="0 0 40 40" className={isSmall ? 'size-7' : 'size-8'}>
        <path
          d="M5 34h30M8 32V16l12-8 12 8v16M14 32V19h12v13M18 32v-8h4v8"
          fill="none"
          stroke="currentColor"
          strokeLinecap="round"
          strokeLinejoin="round"
          strokeWidth="1.8"
        />
        <path
          d="M4.5 15.5 20 5l15.5 10.5"
          fill="none"
          stroke="currentColor"
          strokeLinecap="round"
          strokeLinejoin="round"
          strokeWidth="1.8"
        />
      </svg>
      <span className="absolute right-1.5 top-1.5 size-1.5 rounded-full bg-[#f0a66c]" />
    </span>
  );
}

export function AgencyBrand({
  href = '/',
  size = 'default',
  className = '',
  compact = false,
}: AgencyBrandProps) {
  return (
    <Link
      href={href}
      aria-label="Legacy Agency — Property, in good hands"
      className={`group inline-flex min-w-0 items-center gap-3 ${className}`}
    >
      <AgencyMark size={size} />
      <span className="min-w-0">
        <span className={`block truncate font-bold tracking-[-0.03em] text-[#173b2d] ${compact ? 'text-sm' : 'text-[15px] sm:text-base'}`}>
          Legacy Agency
        </span>
        <span className={`block truncate font-semibold uppercase tracking-[0.13em] text-slate-500 ${compact ? 'text-[8px]' : 'mt-0.5 text-[9px]'}`}>
          Property, in good hands
        </span>
      </span>
    </Link>
  );
}
