import { ArrowRight } from "lucide-react";
import { Link } from "react-router-dom";
import { Banitsa } from "../../shared/components/Banitsa";
import tableSeat from "./table-seat.svg";

const actions = [
  {
    to: "/groups/new",
    title: "Сложи трапеза",
    hint: "Събери близките си и пригответе баница с късмети.",
  },
  {
    to: "/groups/join",
    title: "Седни на трапезата",
    hint: "Въведи код и се присъедини към празника.",
  },
];

export function TableActions() {
  return (
    <div className="table-actions">
      <h1>Хайде на трапезата!</h1>
      <div className="table-choices">
        {actions.map(({ to, title, hint }, index) => (
          <Link
            key={to}
            to={to}
            aria-label={title}
            aria-describedby={"choice-" + index}
            className="table-choice"
          >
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
          </Link>
        ))}
      </div>
    </div>
  );
}
