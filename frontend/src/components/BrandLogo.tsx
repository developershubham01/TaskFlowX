import type { SVGProps } from 'react';

export function BrandLogo({
  className = 'h-7 w-7',
  ...props
}: SVGProps<SVGSVGElement>) {
  return (
    <svg
      viewBox="0 0 36 36"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden="true"
      {...props}
    >
      <rect
        width="36"
        height="36"
        rx="9"
        fill="#6366F1"
        fillOpacity="0.14"
        stroke="#6366F1"
        strokeWidth="1.5"
      />
      <path
        d="M11 11L18 18M11 25L18 18M18 18L26 18"
        stroke="#8B5CF6"
        strokeWidth="2"
        strokeLinecap="round"
      />
      <circle cx="10.5" cy="11" r="3" fill="#6366F1" />
      <circle cx="10.5" cy="25" r="3" fill="#6366F1" />
      <circle cx="18" cy="18" r="3.2" fill="#8B5CF6" />
      <circle cx="26" cy="18" r="3" fill="#22C55E" />
    </svg>
  );
}
