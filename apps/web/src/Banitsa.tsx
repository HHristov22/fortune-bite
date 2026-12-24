import { useId } from "react";

// The rolled pastry follows one continuous spiral, clipped to the share left.
const spiral = Array.from({ length: 241 }, (_, i) => {
  const t = (i * Math.PI) / 24;
  const r = 2 + (i * 73) / 240 + Math.sin(t * 5) * 0.65;
  return (
    (i ? "L" : "M") +
    (100 + Math.cos(t) * r).toFixed(2) +
    " " +
    (100 + Math.sin(t) * r).toFixed(2)
  );
}).join(" ");

export function Banitsa({
  total,
  remaining,
}: {
  total: number;
  remaining: number;
}) {
  const id = useId();
  const fraction = total ? Math.max(0, Math.min(1, remaining / total)) : 0;
  const end = 2 * Math.PI * fraction;
  const sector =
    fraction === 1
      ? "M0 0H200V200H0Z"
      : "M100 100V0A100 100 0 " +
        (fraction > 0.5 ? 1 : 0) +
        " 1 " +
        (100 + 100 * Math.sin(end)) +
        " " +
        (100 - 100 * Math.cos(end)) +
        "Z";
  return (
    <svg
      viewBox="0 0 200 200"
      role="img"
      aria-label={`Баница с ${remaining} от ${total} късмета`}
      className="banitsa-tray"
      style={{
        width: "100%",
        display: "block",
        filter: "drop-shadow(0 5px 5px #66300024)",
      }}
    >
      <defs>
        <clipPath id={id + "slice"}>
          <path d={sector} />
        </clipPath>
        <radialGradient id={id + "rim"}>
          <stop offset="70%" stopColor="#fff8e4" />
          <stop offset="84%" stopColor="#ebd5af" />
          <stop offset="90%" stopColor="#fffef2" />
          <stop offset="100%" stopColor="#ffedc5" />
        </radialGradient>
        <linearGradient id={id + "toast"} x2=".7" y2="1">
          <stop stopColor="#ffe394" />
          <stop offset=".48" stopColor="#ffb528" />
          <stop offset="1" stopColor="#e57812" />
        </linearGradient>
        <path id={id + "roll"} d={spiral} fill="none" strokeLinecap="round" />
      </defs>
      <circle
        cx="100"
        cy="100"
        r="96"
        fill={`url(#${id}rim)`}
        stroke="#b37c34"
        strokeWidth="2"
      />
      <circle
        cx="100"
        cy="100"
        r="91"
        fill="none"
        stroke="#286058"
        strokeWidth="4"
        strokeDasharray="2 3 6 3"
      />
      <circle cx="100" cy="100" r="86" fill="none" stroke="#bf9044" />
      {fraction < 1 && (
        <g fill="#cf8436">
          <path d="M75 41l4 4-6 2zM69 56l3-1-2 4zM83 73l6 1-3 3z" />
          <circle cx="81" cy="52" r="1.5" />
        </g>
      )}
      {fraction > 0 && (
        <g clipPath={`url(#${id}slice)`}>
          <circle cx="100" cy="100" r="81" fill="#ad4811" />
          <circle cx="100" cy="98" r="80" fill={`url(#${id}toast)`} />
          <g transform="translate(0 -2)">
            {(
              [
                ["#b54a0c", 15, ""],
                ["#ed871a", 13, ""],
                [`url(#${id}toast)`, 11, ""],
                ["#ffdb75", 8, "13 3 4 2 22 5"],
                ["#fbaf29", 6, "19 3 12 1"],
                ["#d4620b", 4, "4 16 1 4 7 28"],
                ["#fff1a7", 2, "2 9 6 17 2 12"],
              ] as const
            ).map(([stroke, width, dash]) => (
              <use
                key={width}
                href={"#" + id + "roll"}
                stroke={stroke}
                strokeWidth={width}
                strokeDasharray={dash || undefined}
                y={width < 10 ? -1.5 : 0}
              />
            ))}
          </g>
          {total <= 24 &&
            Array.from({ length: total }, (_, i) => (
              <path
                key={i}
                d="M100 20V100"
                transform={`rotate(${(i * 360) / total} 100 100)`}
                stroke="#863508"
                strokeOpacity=".47"
                strokeWidth="1.4"
              />
            ))}
        </g>
      )}
    </svg>
  );
}
