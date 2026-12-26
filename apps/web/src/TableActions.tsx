import tableSeat from "./table-seat.svg";
import { ArrowRight, KeyRound, Plus } from "lucide-react";
import { Link } from "react-router-dom";
import { Banitsa } from "./Banitsa";

const actions = [
  {
    to: "/groups/new",
    title: "Сложи трапеза",
    hint: "Събери близките си и пригответе баница с късмети.",
    icon: Plus,
  },
  {
    to: "/groups/join",
    title: "Седни на трапезата",
    hint: "Въведи код и се присъедини към празника.",
    icon: KeyRound,
  },
];

export function TableActions({ first }: { first: boolean }) {
  return (
    <div className={first ? "first-table" : "page-title"}>
      <h1>{first ? "Хайде на трапезата!" : "Моите трапези"}</h1>
      <div className={first ? "table-choices" : "page-actions table-actions"}>
        {actions.map(({ to, title, hint, icon: Icon }, index) => (
          <Link
            key={to}
            to={to}
            aria-label={title}
            aria-describedby={first ? "choice-" + index : undefined}
            className={first ? "table-choice" : index ? "btn secondary" : "btn"}
          >
            {first ? (
              <>
                <span className="table-art" aria-hidden="true">
                  {index ? (
                    <img width={96} height={96} alt="" src={tableSeat} />
                  ) : (
                    <Banitsa total={8} remaining={8} />
                  )}
                </span>
                <span>
                  <strong>{title}</strong>
                  <span id={"choice-" + index}>{hint}</span>
                </span>
                <ArrowRight />
              </>
            ) : (
              <>
                <Icon />
                {title}
              </>
            )}
          </Link>
        ))}
      </div>
    </div>
  );
}
