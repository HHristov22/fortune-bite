import { useId } from "react";
import artwork from "./banitsa.png";

export function Logo({ compact = false }: { compact?: boolean }) {
  const id = useId();
  // Reuse the supplied artwork in both layouts without duplicating the bitmap.
  return (
    <svg
      role="img"
      aria-label="FortuneBite"
      className="banitsa-logo"
      viewBox={compact ? "0 0 1570 220" : "46 192 1162 862"}
    >
      <defs>
        <image id={id} href={artwork} width="1254" height="1254" />
        {/* Key out the dark green so the winter sky shows through. */}
        <filter
          id={id + "-sky"}
          colorInterpolationFilters="sRGB"
          x="0"
          y="0"
          width="100%"
          height="100%"
        >
          <feColorMatrix values="1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  1.15 0 0 0 -0.035" />
        </filter>
      </defs>
      <g filter={`url(#${id}-sky)`}>
        {compact ? (
          <>
            <svg width="365" height="220" viewBox="108 194 1100 660">
              <use href={"#" + id} />
            </svg>
            <svg x="396" width="1162" height="220" viewBox="46 850 1162 220">
              <use href={"#" + id} />
            </svg>
          </>
        ) : (
          <use href={"#" + id} />
        )}
      </g>
    </svg>
  );
}
