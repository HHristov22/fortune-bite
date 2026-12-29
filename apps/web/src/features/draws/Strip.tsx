import { authorLabel } from "../../shared/authorLabel";
import type { components } from "../../api/generated/types";
import { Listen } from "../audio/Listen";
import { useId } from "react";
import "./draw.css";

export type Result = components["schemas"]["Result"];
function Ribbon() {
  const id = useId();
  return (
    <svg aria-hidden="true" className="silk" viewBox="0 0 220 132">
      <defs>
        <linearGradient id={id + "satin"} x1="0" x2="0.9" y1="0" y2="0.4">
          <stop stopColor="#780e21" />
          <stop offset=".18" stopColor="#ca132e" />
          <stop offset=".38" stopColor="#ff6956" />
          <stop offset=".52" stopColor="#e72536" />
          <stop offset=".8" stopColor="#b80926" />
          <stop offset="1" stopColor="#6d0921" />
        </linearGradient>
        <linearGradient id={id + "fold"} x1="0" x2=".2" y1="0" y2="1">
          <stop stopColor="#ee3648" />
          <stop offset=".55" stopColor="#9a0a22" />
          <stop offset="1" stopColor="#50081a" />
        </linearGradient>
      </defs>
      <rect
        className="tie-band"
        x="96"
        y="46"
        width="28"
        height="40"
        rx="4"
        fill={"url(#" + id + "satin)"}
      />
      {[false, true].map((right) => (
        <g
          key={String(right)}
          transform={right ? "translate(220 0) scale(-1 1)" : undefined}
        >
          <g className="tie-half">
            <path
              className="tie-tail"
              d="M111 64C84 57 74 87 30 88L45 100 35 113C89 106 86 77 113 73Z"
              fill={"url(#" + id + "satin)"}
            />
            <g className="tie-loop">
              <path
                d="M109 65C100 53 73 18 47 28C34 33 33 55 42 70Q56 90 109 70Z"
                fill={"url(#" + id + "satin)"}
              />
              <path
                d="M108 68C79 77 47 81 44 66C41 49 84 54 108 68Z"
                fill={"url(#" + id + "fold)"}
              />
              <path
                d="M44 65Q47 45 104 66M51 30Q68 24 83 40"
                fill="none"
                stroke="#ffafa0"
                strokeWidth="1.5"
                opacity=".65"
              />
            </g>
          </g>
        </g>
      ))}
      <path
        className="tie-knot"
        d="M98 54Q110 50 123 55L121 76Q109 83 97 76Z"
        fill={"url(#" + id + "satin)"}
      />
    </svg>
  );
}

export function Strip({
  result: r,
  opening = false,
}: {
  result: Result;
  opening?: boolean;
}) {
  return (
    <div className="fortune-scroll">
      <div className="paper-roll roll-head" aria-hidden="true" />
      <div className="strip stack">
        <svg className="gilding" viewBox="0 0 128 20" aria-hidden="true">
          <path d="M0 10H47M81 10H128" stroke="currentColor" />
          <path
            d="M64 0Q65 9 73 10Q65 11 64 20Q63 11 55 10Q63 9 64 0M51 7L54 10 51 13 48 10ZM77 7L80 10 77 13 74 10Z"
            fill="currentColor"
          />
        </svg>
        <blockquote>{r.display_text}</blockquote>
        <b>{authorLabel(r)}</b>
        {r.audio_url && (
          <Listen key={r.audio_url} url={r.audio_url} label="Чуй късмета" />
        )}
      </div>
      <div className="paper-roll roll-foot" aria-hidden="true" />
      {opening && <Ribbon />}
    </div>
  );
}
