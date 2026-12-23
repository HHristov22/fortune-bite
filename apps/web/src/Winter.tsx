import { Snowflake } from "lucide-react";

// Fixed placement keeps the sky still when a form re-renders.
const fraction = (i: number) => (Math.sin(i * 764.31) * 14387.7) % 1;
function Garland() {
  return (
    <svg id="bough" className="garland" viewBox="0 0 450 310" fill="none">
      <defs>
        <radialGradient id="berry" cx=".28" cy=".22" r=".8">
          <stop stopColor="#ff866c" />
          <stop offset=".45" stopColor="#d93237" />
          <stop offset="1" stopColor="#790e23" />
        </radialGradient>
        <radialGradient id="amber" cx=".28" cy=".22" r=".8">
          <stop stopColor="#fff8d5" />
          <stop offset=".48" stopColor="#ffc463" />
          <stop offset="1" stopColor="#b86022" />
        </radialGradient>
        <g id="fir">
          <path stroke="#705336" strokeWidth="3" d="M0 0Q35 18 105 3" />
          {Array.from({ length: 26 }, (_, i) => (
            <path
              key={i}
              stroke={["#16604e", "#377963", "#104b41", "#43866a"][i % 4]}
              strokeWidth="2.7"
              strokeLinecap="round"
              d={`M${i * 3} ${8 - i * 0.19}l${22 + i * 0.45} ${-32 + i * 0.8} M${i * 3} ${7 - i * 0.19}l${25 + i * 0.4} ${33 - i * 1.1}`}
            />
          ))}
        </g>
        <g id="bauble">
          <path d="M0 -205V-32" stroke="#f8d68e" />
          <rect x="-7" y="-35" width="14" height="9" rx="2" fill="#eaba66" />
          <circle r="28" />
          <path
            stroke="#ffe2a1"
            fill="none"
            strokeWidth="1.6"
            d="M-26 -9Q0 0 26 -9M-26 9Q0 18 26 9M-27 -5L-20 6 -12 -1 -4 9 4 0 12 9 20 -2 27 4"
          />
          <ellipse
            cx="-12"
            cy="-16"
            rx="6"
            ry="3"
            transform="rotate(-36 -12 -16)"
            fill="white"
            opacity=".55"
          />
        </g>
      </defs>
      <use
        href="#bauble"
        transform="translate(48 242) scale(.75)"
        fill="url(#amber)"
      />
      <use
        href="#bauble"
        transform="translate(150 165) scale(1.13)"
        fill="url(#berry)"
      />
      <use
        href="#bauble"
        transform="translate(274 119) scale(.65)"
        fill="url(#amber)"
      />
      <path stroke="#ae9157" strokeWidth="2" d="M0 160Q124 120 195 52T435 -8" />
      {Array.from({ length: 12 }, (_, i) => (
        <g
          key={i}
          transform={`translate(${i * 33 - 25} ${108 * Math.exp(-i * 0.26) - 30})`}
        >
          <use href="#fir" transform="rotate(84)" />
          <use href="#fir" transform="rotate(41)" />
          <use href="#fir" transform="rotate(5)" />
          <circle cx="22" cy="37" r="5" fill="#ffefb0" className="bulb" />
          {i % 3 === 0 && (
            <g fill="url(#berry)">
              <circle cy="59" r="8" />
              <circle cx="15" cy="63" r="7" />
              <circle cx="11" cy="48" r="8" />
            </g>
          )}
        </g>
      ))}
      <path
        d="M-8 157 Q110 123 172 65 T380 16"
        stroke="#af914a"
        strokeWidth="1.5"
      />
      {[
        [8, 152],
        [48, 136],
        [85, 119],
        [121, 99],
        [154, 79],
        [183, 56],
        [214, 39],
        [250, 28],
        [289, 20],
        [330, 17],
        [367, 16],
      ].map(([x, y]) => (
        <circle
          key={x}
          cx={x}
          cy={y}
          r={x % 3 === 0 ? 5 : 3.5}
          className="bulb"
          fill="#fff3ba"
        />
      ))}
    </svg>
  );
}

function Village() {
  return (
    <svg className="village" viewBox="0 0 1440 370" preserveAspectRatio="none">
      <defs>
        <linearGradient id="snow" x2="0" y2="1">
          <stop stopColor="#fff9e9" />
          <stop offset="1" stopColor="#accfd1" />
        </linearGradient>
        <g id="pine">
          <path
            d="M0 -205L-36 -115L-22 -119L-51 -56L-35 -60L-68 0Q0 17 68 0L34 -60L51 -56L22 -119L36 -115Z"
            fill="#093c37"
          />
          {[-178, -133, -83].map((y, i) => (
            <g
              key={y}
              transform={`translate(0 ${y}) scale(${0.62 + i * 0.26})`}
            >
              <path fill="#257065" d="M0 -39L-57 69L-13 57L0 67L25 53L54 64Z" />
              <path
                fill="url(#snow)"
                d="M0 -42Q-19 8 -49 41Q-43 50 -24 38Q-17 47 0 31Q21 47 26 35Q43 48 48 40Z"
              />
            </g>
          ))}
        </g>
        <g id="window" fill="#ffca70" stroke="#652f25" strokeWidth="3">
          <rect width="25" height="33" rx="3" />
          <path d="M12 0V33M0 16H25" />
          <path stroke="#fff5df" strokeWidth="5" d="M-2 34H27" />
        </g>
        <g id="house">
          <path fill="#91402c" d="M117 -153h20v71h-20z" />
          <path stroke="#fffae9" strokeWidth="8" d="M113 -154h28" />
          <path fill="#833425" d="M0 0V-83L55 -139L109 -85V0Z" />
          <path fill="#572e27" d="M109 0V-85L184 -85V0Z" />
          <path fill="#34615c" d="M55 -140L139 -140L196 -80H109Z" />
          <path
            stroke="#fff9e9"
            strokeWidth="13"
            strokeLinejoin="round"
            strokeLinecap="round"
            fill="none"
            d="M-8 -78L55 -142L114 -78H196L138 -142H55"
          />
          <path fill="#bcdadc" d="M69 -136H136L183 -86H119Z" />
          <use href="#window" x="41" y="-103" />
          <use href="#window" x="13" y="-56" />
          <use href="#window" x="73" y="-56" />
          <use href="#window" x="127" y="-56" />
          <path fill="#411e1c" d="M43 0V-42Q55 -58 67 -42V0Z" />
          {Array.from({ length: 16 }, (_, i) => (
            <circle
              key={i}
              cx={i * 12}
              cy={i < 10 ? -70 - Math.min(i, 9 - i) * 12 : -68}
              r="2.7"
              fill="#ffcf67"
              className="bulb"
            />
          ))}
        </g>
      </defs>
      {Array.from({ length: 45 }, (_, i) => (
        <use
          key={i}
          href="#pine"
          opacity=".34"
          transform={`translate(${i * 34} ${275 - 90 * Math.abs(i / 22 - 1)}) scale(${0.32 + 0.36 * Math.abs(fraction(i))})`}
        />
      ))}
      <path
        d="M0 146Q290 158 600 283Q1130 195 1440 106V370H0Z"
        fill="#76a8a6"
      />
      <path
        d="M0 165Q310 165 690 308Q1160 151 1440 168V370H0Z"
        fill="#b2d1cf"
      />
      <use href="#pine" transform="translate(325 235) scale(.72)" />
      <use href="#pine" transform="translate(1140 218) scale(.9)" />
      <use href="#house" transform="translate(1030 248) scale(.55)" />
      <use href="#house" transform="translate(125 253) scale(1.03)" />
      <use href="#house" transform="translate(1344 234) scale(-.91 .91)" />
      <path
        fill="url(#snow)"
        d="M0 251Q196 203 490 291T1090 254Q1300 195 1440 232V370H0Z"
      />
      {[
        [4, 285, 1.33],
        [98, 276, 1.06],
        [354, 304, 0.95],
        [419, 313, 0.55],
        [1110, 286, 0.77],
        [1384, 269, 1.25],
        [1450, 300, 1.04],
      ].map(([x, y, s]) => (
        <use
          key={x}
          href="#pine"
          transform={`translate(${x} ${y}) scale(${s})`}
        />
      ))}
      <path fill="#e9f4ed" d="M0 280Q154 232 509 328Q870 249 1440 327V370H0Z" />
      <path fill="#fffaef" d="M0 327Q380 388 930 306T1440 297V370H0Z" />
    </svg>
  );
}
export function Winter() {
  return (
    <div className="winter" aria-hidden="true">
      <div className="flakes">
        {Array.from({ length: 90 }, (_, i) => (
          <i
            key={i}
            style={{
              left: Math.abs(fraction(i)) * 100 + "%",
              top: Math.abs(fraction(i + 107)) * 100 + "%",
              animationDelay: -i * 0.71 + "s",
              width: 2 + (i % 4),
            }}
          />
        ))}
      </div>
      <Garland />
      <svg className="garland mirror" viewBox="0 0 450 310">
        <use href="#bough" />
      </svg>
      <Village />
      {[
        [12, 47],
        [25, 32],
        [84, 36],
        [88, 29],
        [69, 18],
        [19, 53],
      ].map(([x, y], i) => (
        <Snowflake
          key={x}
          style={{
            left: x + "%",
            top: y + "%",
            width: 18 + (i % 3) * 9,
            height: "auto",
          }}
        />
      ))}
    </div>
  );
}
