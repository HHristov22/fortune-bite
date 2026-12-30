import { ratings } from "./form";

export function Ornaments({
  rating,
  choose,
}: {
  rating: number;
  choose: (n: number) => void;
}) {
  return (
    <>
      <h3 className="fb-question">Как беше баницата?</h3>
      <div className="fb-faces" role="group" aria-label="Оценка по желание">
        {ratings.map((label, i) => (
          <button
            type="button"
            key={label}
            className="fb-face"
            aria-label={label}
            aria-pressed={rating === i + 1}
            onClick={() => choose(rating === i + 1 ? 0 : i + 1)}
          >
            <span className="fb-ball" aria-hidden="true">
              <i />
              <b />
              <em />
            </span>
          </button>
        ))}
      </div>
      <div className="fb-scale" aria-live="polite">
        {rating ? ratings[rating - 1] : ""}
      </div>
    </>
  );
}
