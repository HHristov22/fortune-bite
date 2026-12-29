import { Heart, Lightbulb, Wrench } from "lucide-react";
import type { components } from "../../api/generated/types";

export type Input = components["schemas"]["FeedbackInput"];
export type Kind = Input["kind"];
export type Area = NonNullable<Input["area"]>;
export const categories = {
  opinion: {
    name: "Мнение",
    icon: Heart,
    send: "Изпрати мнение",
    success: "Благодарим за мнението!",
    empty: "Избери оценка или напиши няколко думи.",
  },
  idea: {
    name: "Идея",
    icon: Lightbulb,
    send: "Изпрати идея",
    success: "Благодарим за идеята!",
    empty: "Опиши идеята си с няколко думи.",
  },
  problem: {
    name: "Проблем",
    icon: Wrench,
    send: "Съобщи за проблема",
    success: "Благодарим, че ни съобщи!",
    empty: "Опиши какво се случи, за да можем да проверим.",
  },
};
export const ratings = [
  "Загоря баницата!",
  "Нещо ми липсваше",
  "Горе-долу",
  "Хареса ми!",
  "Искам още едно парче!",
];
export const areas: Record<Area, string> = {
  login: "Вход или регистрация",
  table: "Създаване на трапеза",
  invite: "Покани и кодове",
  add: "Добавяне на късмет",
  draw: "Теглене на късмет",
  voice: "Четене на глас",
  profile: "Моят профил",
  other: "Друго",
};
export const blank = { opinion: "", idea: "", problem: "" };

export function fields(kind: Kind, rating: number) {
  if (kind === "problem")
    return {
      label: "Какво се обърка?",
      placeholder: "Опиши какво се случи и какво очакваше да стане.",
      help: "Не включвай пароли или кодове за покани.",
    };
  if (kind === "idea")
    return {
      label: "Какво да добавим?",
      placeholder: "Би било хубаво да мога да…",
      help: "",
    };
  return {
    label: !rating
      ? "Коментар за баницата"
      : rating < 3
        ? "Какво те затрудни?"
        : rating === 3
          ? "Какво да подобрим?"
          : "Какво ти хареса най-много?",
    placeholder: !rating
      ? "Какво ти хареса или какво да подобрим?"
      : rating < 4
        ? "Разкажи ни с няколко думи…"
        : "Усмихна ме…",
    help: "Можеш да оставиш оценка, коментар или и двете.",
  };
}

// Reuse a submission ID after a lost response, even if a different tab was
// selected in the meantime. An edited payload is a new submission.
export function feedbackInput(
  {
    kind,
    message,
    rating,
    area,
  }: { kind: Kind; message: string; rating: number; area: Area | "" },
  previous?: Input,
) {
  const input: Input = {
    kind,
    message,
    request_id: previous?.request_id ?? crypto.randomUUID(),
    ...(kind === "opinion" && rating ? { rating } : {}),
    ...(kind === "problem" && area ? { area } : {}),
  };
  if (
    previous &&
    (previous.kind !== kind ||
      previous.message !== input.message ||
      previous.area !== input.area ||
      previous.rating !== input.rating)
  )
    input.request_id = crypto.randomUUID();
  return input;
}
