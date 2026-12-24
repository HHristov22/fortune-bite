import { Check } from "lucide-react";
import "./avatar.css";

// Stable IDs are persisted in the database. Keep the two rows of five per cast.
const cast = [
  ["Синди Лу", "Grinch", "#39bfa7", "#ffd445", "#e23349"],
  ["Кейт Маккалистър", "Home Alone", "#99d8fa", "#ad3b1f", "#de302b"],
  ["Джови", "Elf", "#ef8188", "#ffe48a", "#008767"],
  ["Баба Коледа", "The Santa Clause", "#58b6a7", "#fff6de", "#c62e47"],
  ["Анна", "Frozen", "#c7a6ff", "#ce591e", "#ab2a76"],
  ["Елза", "Frozen", "#579bef", "#fff6d4", "#81ebff"],
  ["Сали", "The Nightmare Before Christmas", "#ffbb4a", "#b82134", "#87519c"],
  ["Луси", "A Charlie Brown Christmas", "#f590ae", "#2a2039", "#5484e7"],
  ["Марта Мей", "Grinch", "#84d49a", "#f14b28", "#b11036"],
  ["Захарната фея", "The Nutcracker", "#926cd3", "#ff9fca", "#ef4580"],
  ["Кевин", "Home Alone", "#5dc7d7", "#ffc243", "#c5262b"],
  ["Хари", "Home Alone", "#f3ab41", "#442d24", "#744e38"],
  ["Марв", "Home Alone", "#93d692", "#8a4524", "#873a23"],
  ["Бъди", "Elf", "#f8b96c", "#85401f", "#029261"],
  ["Гринч", "Grinch", "#f64a57", "#8bce28", "#c50631"],
  ["Дядо Коледа", "Klaus", "#49b6a0", "#fff9e6", "#e52b38"],
  [
    "Джак Скелингтън",
    "The Nightmare Before Christmas",
    "#ab92e6",
    "#fff9e8",
    "#241d38",
  ],
  ["Скрудж", "A Christmas Carol", "#77c9d4", "#e0e0e6", "#35304c"],
  ["Олаф", "Frozen", "#6798ef", "#59352a", "#fff"],
  ["Кларк Гризуолд", "Christmas Vacation", "#fa896d", "#543120", "#076049"],
] as const;
const ink = "#321c2a",
  white = "#fff9ee";
function Cap({ elf }: { elf: boolean }) {
  return (
    <>
      <path
        d="M17 37Q16 4 54 7Q78 5 88 34L75 30L80 41Z"
        fill={elf ? "#008052" : "#e22a35"}
      />
      <path
        d="M21 36Q48 25 77 36"
        stroke={elf ? "#ffcf42" : white}
        strokeWidth="12"
        fill="none"
        strokeLinecap="round"
      />
      <circle cx="87" cy="33" r="8" fill={elf ? "#ffcf42" : white} />
    </>
  );
}
function Portrait({ id }: { id: number }) {
  const [, , bg, hair, coat] = cast[id - 1];
  const skin =
    id === 15
      ? "#a8da36"
      : id === 7
        ? "#a5e3de"
        : id === 17 || id === 19
          ? white
          : id === 10
            ? "#a85339"
            : id === 14 || id === 13
              ? "#eda16a"
              : "#ffc18a";
  const curls = [2, 4, 9, 10, 13, 14].includes(id);
  const open = [2, 8, 11, 13, 19].includes(id);
  const glasses = [4, 18, 20].includes(id);
  const long = id <= 10 && id !== 4;
  return (
    <svg viewBox="0 0 100 100" className="cinema-face" aria-hidden="true">
      <rect width="100" height="100" fill={bg} />
      <g transform={`rotate(${[-5, 5, 0, -8][id % 4]} 50 55)`}>
        <path d="M9 110Q14 77 50 77Q86 77 91 110" fill={coat} />
        <path
          d="M28 82L50 99L72 82"
          fill="none"
          stroke={id === 19 ? ink : white}
          strokeWidth="6"
        />
        {long && (
          <path
            d="M9 85Q16 69 14 47Q11 12 50 12Q89 12 86 47Q84 69 91 85Q78 95 62 82H38Q22 95 9 85"
            fill={hair}
          />
        )}
        {curls &&
          Array.from({ length: 11 }, (_, i) => (
            <circle
              key={i}
              cx={50 + 32 * Math.cos(i * 0.38 - 0.3)}
              cy={48 - 30 * Math.sin(i * 0.38 - 0.3)}
              r={12 + (i % 3)}
              fill={hair}
            />
          ))}
        {id === 1 && (
          <path
            fill={hair}
            d="M16 48Q26 6 50 6Q70 5 84 46L95 62L77 74L72 40H26L22 74L4 62Z"
          />
        )}
        {id === 4 && <circle cx="54" cy="16" r="15" fill={hair} />}
        {id === 15 && (
          <path
            d="M19 54L8 49L14 64L9 63Q16 80 50 85Q84 80 91 63L86 64L92 49L81 54"
            fill={skin}
          />
        )}
        {[5, 6].includes(id) &&
          [0, 1, 2].map((i) => (
            <g key={i} fill={hair}>
              <ellipse cx={75 + i * 2} cy={69 + i * 11} rx="10" ry="9" />
              {id === 5 && <circle cx="20" cy={69 + i * 11} r="9" />}
            </g>
          ))}
        {id !== 17 &&
          id !== 19 &&
          [19, 81].map((x) => (
            <circle key={x} cx={x} cy="57" r="8" fill={skin} />
          ))}
        <ellipse
          cx="50"
          cy="54"
          rx={id === 17 ? 40 : id === 19 ? 26 : 32}
          ry={id === 19 ? 37 : 33}
          fill={skin}
        />
        {id === 16 && (
          <path
            fill={white}
            d="M17 49Q8 79 29 89Q47 107 71 89Q92 79 83 49L72 64H28Z"
          />
        )}
        {id === 13 && (
          <path d="M20 61Q48 80 80 61Q78 92 50 93Q22 91 20 61" fill={hair} />
        )}
        {![15, 16, 17, 18, 19, 12].includes(id) && (
          <path
            fill={hair}
            d={
              id === 8
                ? "M17 52Q10 10 50 11Q87 12 85 51L72 32Q65 49 53 34Q47 48 36 34Q27 46 27 35Z"
                : id === 6 || id === 2 || id === 5
                  ? "M17 49Q4 14 44 14Q96 1 82 53L65 28Q49 43 23 38Z"
                  : "M17 51Q6 10 50 13Q90 12 83 50L71 34L60 38L62 30Q46 42 23 35Z"
            }
          />
        )}
        {[3, 14, 15, 16].includes(id) && <Cap elf={id === 14 || id === 3} />}
        {id === 1 && (
          <path d="M49 22Q20 -1 28 26L49 23Q78 36 70 11Z" fill="#df1532" />
        )}
        {id === 9 && (
          <path d="M35 17L45 23L51 11L58 23L68 16L64 32H38Z" fill="#ffda40" />
        )}
        {id === 10 && (
          <path
            d="M49 3L53 15L65 18L53 21L49 33L45 21L33 18L45 15Z"
            fill="#fff5a2"
          />
        )}
        {id === 12 && (
          <>
            <path d="M16 37Q13 7 50 7Q85 6 84 37" fill="#252234" />
            <rect x="11" y="27" width="78" height="14" rx="6" fill="#433d52" />
          </>
        )}
        {id === 18 && (
          <>
            <path fill={ink} d="M20 -2H80L74 34H26Z" />
            <path stroke="#b53f38" strokeWidth="7" d="M25 25H75" />
            <path
              stroke={ink}
              strokeWidth="9"
              strokeLinecap="round"
              d="M9 34H91"
            />
          </>
        )}
        {id === 19 && (
          <path
            stroke={hair}
            strokeLinecap="round"
            strokeWidth="4"
            fill="none"
            d="M48 22L39 4M48 22L51 1M48 21L64 8"
          />
        )}
        {[34, 66].map((x, i) => (
          <g key={x} transform={`translate(${x} 54)`}>
            {id !== 17 && (
              <ellipse cy="10" rx="8" ry="4" fill="#f35d5a" opacity=".52" />
            )}
            {id === 17 ? (
              <ellipse
                rx="12"
                ry="14"
                fill={ink}
                transform={`rotate(${i ? 22 : -22})`}
              />
            ) : (
              <>
                {i === 0 && [1, 3, 5, 9, 14, 20].includes(id) ? (
                  <path
                    d="M-7 2Q0 -6 7 2"
                    stroke={ink}
                    strokeWidth="4"
                    fill="none"
                    strokeLinecap="round"
                  />
                ) : (
                  <>
                    <ellipse
                      rx="9"
                      ry={id === 15 ? 6 : 10}
                      fill={id === 15 ? "#ffdf45" : white}
                    />
                    <circle
                      cx={(id % 3) - 1 + (i ? -1 : 1)}
                      cy={id === 11 ? -2 : 0}
                      r="5.6"
                      fill={ink}
                    />
                    <circle cx="-2" cy="-2" r="2" fill="white" />
                  </>
                )}
                <path
                  transform={`scale(${i ? -1 : 1} 1)`}
                  d={
                    id === 15 || id === 12
                      ? "M-12 -12Q-8 -7 10 -5"
                      : "M-7 -12Q-3 -17 5 -14"
                  }
                  fill="none"
                  stroke={ink}
                  strokeWidth={id === 15 ? 5 : 3}
                  strokeLinecap="round"
                />
                {glasses && (
                  <circle r="13" stroke={ink} strokeWidth="3" fill="none" />
                )}
              </>
            )}
          </g>
        ))}
        {glasses && <path d="M47 54H53" stroke={ink} strokeWidth="3" />}
        {id === 17 ? (
          <path
            d="M47 63L46 68M52 63L54 68M19 67Q50 91 81 67M29 70L25 76M39 74L37 81M50 75V84M61 74L63 81M71 70L75 76"
            stroke={ink}
            strokeWidth="2.5"
            strokeLinecap="round"
            fill="none"
          />
        ) : (
          <>
            {open ? (
              <ellipse
                cx="50"
                cy="74"
                rx={id === 11 ? 9 : 12}
                ry="10"
                fill={ink}
              />
            ) : (
              <path
                d={
                  id === 15
                    ? "M19 62Q48 84 81 61Q52 98 19 62"
                    : "M36 69Q51 76 66 66Q53 91 36 69"
                }
                fill={ink}
              />
            )}
            {open && <ellipse cx="50" cy="80" rx="6" ry="3" fill="#ed6274" />}
            {id !== 11 && (
              <path
                d="M42 70Q50 72 59 69"
                stroke={white}
                strokeWidth="3"
                fill="none"
              />
            )}
            {id === 16 && (
              <path
                d="M50 65Q44 55 24 72Q37 81 50 69Q63 81 76 72Q56 55 50 65"
                fill={white}
              />
            )}
            {id === 19 ? (
              <path d="M48 57L85 59L48 68Q39 63 48 57" fill="#f37321" />
            ) : (
              <ellipse
                cx="50"
                cy="62"
                rx={id === 16 ? 10 : 5}
                ry={id === 16 ? 7 : 3.6}
                fill={id === 15 ? "#40511d" : "#e77854"}
              />
            )}
          </>
        )}
        {id === 7 && (
          <path
            stroke={ink}
            strokeWidth="1.7"
            fill="none"
            d="M24 64L43 76M29 64L25 69M36 68L32 75M67 28L57 43M59 34L66 39"
          />
        )}
        {id === 11 &&
          [0, 1].map((i) => (
            <g key={i} transform={i ? "translate(100) scale(-1 1)" : ""}>
              <path
                d="M22 100L11 63Q10 55 15 58L27 75L25 62Q28 56 33 67L36 89L40 100"
                fill="#ffcd9b"
                stroke="#bc5d36"
                strokeWidth="1.6"
              />
              <path d="M17 91L37 86L44 106H18" fill={coat} />
            </g>
          ))}
        {id === 20 &&
          ["#fff64b", "#e43445", "#6dee7e", "#45deff"].map((fill, i) => (
            <circle
              key={i}
              cx={22 + i * 18}
              cy={i % 2 ? 25 : 20}
              fill={fill}
              r="5"
            />
          ))}
      </g>
    </svg>
  );
}
export function Avatar({ id }: { id: number }) {
  return (
    <span className="avatar">
      <Portrait id={id} />
    </span>
  );
}
export function AvatarPicker({
  value,
  onChange,
}: {
  value?: number;
  onChange: (id: number) => void;
}) {
  const selected = value ? cast[value - 1] : undefined;
  return (
    <fieldset className="avatar-picker">
      <legend>Избери си герой</legend>
      <p aria-live="polite">
        {selected
          ? selected[0] + " · " + selected[1]
          : "Кой ще играе твоята роля?"}
      </p>
      <div className="avatar-grid">
        {cast.map(([name, film], index) => (
          <label key={name} title={name + " · " + film}>
            <input
              type="radio"
              name="avatar_id"
              value={index + 1}
              aria-label={name}
              checked={value === index + 1}
              onChange={() => onChange(index + 1)}
            />
            <Avatar id={index + 1} />
            {value === index + 1 && <Check aria-hidden="true" />}
          </label>
        ))}
      </div>
    </fieldset>
  );
}
export function Person({
  person: p,
}: {
  person: {
    first_name: string;
    last_name: string;
    avatar_id: number;
    username: string;
  };
}) {
  return (
    <span className="group-person">
      <Avatar id={p.avatar_id} />
      <span>
        {p.first_name} {p.last_name}
        <small>@{p.username}</small>
      </span>
    </span>
  );
}
