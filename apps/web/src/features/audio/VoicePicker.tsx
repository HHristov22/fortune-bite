import { voices as availableVoices } from "./api";
import { useId, useState } from "react";
import { useData } from "../../shared/api/client";
import { Feedback } from "../../shared/components/ui";
import { Listen } from "./Listen";

export function VoicePicker({
  initial,
  existing = false,
}: {
  initial: string;
  existing?: boolean;
}) {
  const id = useId();
  // A saved reader may have been retired since the creation form.
  const voices = useData(
    existing ? { ...availableVoices, freshFor: 0 } : availableVoices,
  );
  const [value, set] = useState(initial);
  const choices = voices.data?.filter(
    (v) => v.id === "lora" || v.id === "yavor",
  );
  const current = choices?.find((v) => v.id === value);
  // An unchanged reader may have been retired since the event was created.
  const keepExisting = existing && value === initial && !current;
  const sample = current?.sample_url;
  return (
    <div className="voice-picker">
      <label htmlFor={id}>Кой ще прочете късметите?</label>
      <select
        id={id}
        name={keepExisting ? undefined : "voice_id"}
        required={!keepExisting}
        value={current?.id ?? ""}
        onChange={(ev) => set(ev.target.value)}
      >
        {!current && (
          <option value="" disabled>
            {keepExisting ? "Запази текущия глас" : "Избери глас"}
          </option>
        )}
        {choices?.map((v) => (
          <option key={v.id} value={v.id}>
            {v.label}
          </option>
        ))}
      </select>
      {choices?.length === 0 ? (
        <p role="status">В момента няма гласове за избор.</p>
      ) : (
        choices &&
        !current && (
          <p role="status">
            {keepExisting
              ? "Текущият глас вече не е достъпен. Можеш да го запазиш или да избереш друг глас."
              : "Този глас вече не е достъпен. Избери друг."}
          </p>
        )
      )}
      <Feedback error={voices.error} busy={voices.isPending} />
      {sample ? (
        <Listen key={sample} url={sample} label={`Чуй ${current.label}`} />
      ) : (
        current && <p>Все още няма примерен запис.</p>
      )}
    </div>
  );
}
