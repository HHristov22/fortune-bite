import { useId } from "react";
export function Cookie({ open = false }: { open?: boolean }) {
  const id = useId();
  return (
    <svg
      viewBox="0 0 360 236"
      className={open ? "cookie cracked" : "cookie"}
      aria-hidden="true"
    >
      <defs>
        <linearGradient id={id + "a"} x1="0" x2=".6" y2="1">
          <stop stopColor="#ffe99e" />
          <stop offset=".47" stopColor="#f9bd56" />
          <stop offset="1" stopColor="#ca5925" />
        </linearGradient>
        <linearGradient id={id + "b"} x1=".5" x2="0" y2="1">
          <stop stopColor="#9b361c" />
          <stop offset="1" stopColor="#ec8a34" />
        </linearGradient>
        <path
          id={id + "s"}
          d="M0 -13Q1 -1 10 0Q1 1 0 13Q-1 1 -10 0Q-1 -1 0 -13Z"
        />
      </defs>
      <ellipse cx="176" cy="210" rx="112" ry="9" fill="#b77023" opacity=".12" />
      <g fill="#cc7c27">
        <use href={"#" + id + "s"} x="57" y="71" />
        <use href={"#" + id + "s"} x="281" y="60" />
        <use href={"#" + id + "s"} transform="translate(311 85) scale(.52)" />
        <circle cx="92" cy="43" r="3" />
        <circle cx="308" cy="177" r="3" />
      </g>
      <g stroke="#ae5021" strokeWidth="2" strokeLinejoin="round">
        <g className="right-shell">
          <path
            fill={`url(#${id}b)`}
            d="M166 135Q213 40 256 99C300 168 273 204 239 199Q200 188 166 135Z"
          />
          <path
            fill="#fffdf5"
            stroke="#cfac78"
            d="M211 113Q262 147 332 99L327 116L338 128Q284 175 208 151Z"
          />
          <g fill="none" stroke="#b04627" strokeLinecap="round">
            <path d="M257 137q19 1 32-6M257 143q17 0 25-3" />
            <use
              href={"#" + id + "s"}
              transform="translate(306 126) rotate(-24) scale(.58)"
              fill="#b04627"
            />
          </g>
          <path
            d="M155 33C221 8 268 57 276 107Q279 118 268 113C224 92 206 138 194 155Q171 154 151 126Z"
            fill={`url(#${id}a)`}
          />
          <path
            d="M198 37Q246 45 263 89"
            fill="none"
            stroke="#ffea9d"
            strokeWidth="6"
            strokeLinecap="round"
          />
        </g>
        <g className="left-shell">
          <path
            fill={`url(#${id}a)`}
            d="M188 30C129 7 76 63 65 124C54 185 84 218 122 199C162 179 158 127 203 107Q211 103 220 104C201 76 216 45 188 30Z"
          />
          <path
            d="M215 104C151 98 144 227 91 199C115 210 141 108 184 96Q203 91 215 104Z"
            fill="#ac421d"
          />
          <path
            d="M84 139C86 95 117 44 154 40"
            fill="none"
            stroke="#ffebae"
            strokeWidth="8"
            strokeLinecap="round"
          />
        </g>
      </g>
      <g fill="#a95625" opacity=".62">
        {[
          [130, 89],
          [156, 76],
          [112, 122],
          [149, 104],
          [128, 142],
          [109, 168],
          [241, 80],
          [230, 72],
          [120, 109],
          [178, 51],
          [91, 161],
        ].map(([x, y]) => (
          <circle
            className={x > 210 ? "right-shell" : "left-shell"}
            key={x + "-" + y}
            cx={x}
            cy={y}
            r={(x % 2) + 1.5}
          />
        ))}
      </g>
      <g className="left-shell">
        <g
          transform="translate(95 -19) rotate(-17 53 48)"
          strokeLinejoin="round"
        >
          <path
            fill="#d82435"
            stroke="#871d29"
            strokeWidth="2"
            d="M-23 51Q-20 -19 20 -24Q55 -32 111 50L-3 52L-5 12Z"
          />
          <path fill="#ff6060" d="M-3 14Q23 -55 83 26Q22 -29 -3 14" />
          <path fill="#921526" d="M-2 10L13 -1L4 29L22 11L17 39H-2Z" />
          <path
            fill="#fff5df"
            stroke="#d3b890"
            strokeWidth="2"
            d="M-6 39Q-8 30 3 28Q66 8 111 38Q123 48 109 64Q104 69 96 65Q59 42 3 58Q-9 61 -6 39Z"
          />
          <path
            stroke="white"
            fill="none"
            strokeLinecap="round"
            strokeWidth="7"
            d="M3 38Q57 17 106 46"
          />
          <circle fill="#ffefd7" cx="-24" cy="51" r="17" />
          <circle fill="white" cx="-27" cy="47" r="13" />
        </g>
      </g>
    </svg>
  );
}
