import React from "react";

interface BrandEmblemProps {
  size?: number;
  className?: string;
}

/**
 * Vector emblem faithful to assets/reposyn-wordmark.svg and assets/reposyn-project-cover.png.
 */
export const BrandEmblem: React.FC<BrandEmblemProps> = ({
  size = 34,
  className = "",
}) => (
  <svg
    xmlns="http://www.w3.org/2000/svg"
    viewBox="0 0 280 280"
    width={size}
    height={size}
    className={className}
    aria-hidden="true"
  >
    <rect width="280" height="280" rx="44" fill="#090b0d" stroke="#222933" strokeWidth="8" />
    <g fill="none" strokeLinecap="round" strokeLinejoin="round">
      <path d="M40 72h86l24 24h90v112H40z" stroke="#ff7a18" strokeWidth="14" />
      <path
        d="M96 122l44 34-44 34M184 122l-44 34 44 34"
        stroke="#c7ff35"
        strokeWidth="10"
      />
      <circle cx="140" cy="156" r="14" fill="#ff7a18" stroke="#ff7a18" />
      <path
        d="M140 142v-34m0 96v-14m-14-34H92m96 0h-34"
        stroke="#c7ff35"
        strokeWidth="8"
      />
    </g>
  </svg>
);

interface BrandLogoProps {
  compact?: boolean;
  showTagline?: boolean;
}

export const BrandLogo: React.FC<BrandLogoProps> = ({
  compact = false,
  showTagline = false,
}) => {
  if (compact) {
    return (
      <div className="inline-flex items-center justify-center" title="REPOSYN">
        <BrandEmblem size={36} />
      </div>
    );
  }

  return (
    <div className="inline-flex items-center gap-3 select-none">
      <BrandEmblem size={38} />
      <div className="flex flex-col">
        <span className="font-display text-xl font-bold italic tracking-wider leading-none">
          <span className="text-[#f4f6f7]">REPO</span>
          <span className="text-[#c7ff35]">SYN</span>
        </span>
        {showTagline && (
          <span className="mt-1 text-[10px] font-medium tracking-[0.2em] text-[#aab2b9] uppercase">
            Repository Intelligence Rewired.
          </span>
        )}
      </div>
    </div>
  );
};
