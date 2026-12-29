import { useState } from "react";

// A poll can change the current settings (or make a guest the new owner).
// Only an explicit acknowledgement changes the action the user chose.
export function useFortuneIntent(review: boolean, withAudio = false) {
  const [intent, select] = useState({ review, withAudio });
  const changed = intent.review !== review || intent.withAudio !== withAudio;

  function confirmChange(save: { isPending: boolean; reset: () => void }) {
    return (
      <>
        <p role="alert">
          Начинът на добавяне се промени.{" "}
          {intent.review !== review &&
            (review
              ? "Късметите ще влизат в баницата след одобрение. "
              : "Късметите ще влизат в баницата без одобрение. ")}
          {intent.withAudio !== withAudio &&
            (withAudio
              ? "Текстът ще бъде озвучен."
              : "Късметът ще е само с текст.")}
        </p>
        <button
          type="button"
          disabled={save.isPending}
          onClick={() => {
            save.reset();
            select({ review, withAudio });
          }}
        >
          Разбрах
        </button>
      </>
    );
  }
  return { intent, changed, confirmChange };
}
