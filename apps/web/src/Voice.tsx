import type { components } from "./api/generated/types";
import { useEffect, useId, useRef, useState } from "react";
import { Volume2, Pause } from "lucide-react";
import { api, useAction, useData } from "./api";
import { Feedback } from "./ui";

type Voice = components["schemas"]["Voice"];
type Item = components["schemas"]["Item"];
type Preparation = components["schemas"]["Preparation"];
let active: HTMLAudioElement | undefined;
export function Listen({ url, label }: { url: string; label: string }) {
  const ref = useRef<HTMLAudioElement>(null);
  const [state, set] = useState<"idle" | "playing" | "ended" | "error">("idle");
  useEffect(() => {
    const audio = ref.current!;
    return () => {
      if (active === audio) active = undefined;
      audio.pause();
      audio.removeAttribute("src");
      audio.load();
    };
  }, []);
  async function toggle() {
    const audio = ref.current!;
    if (!audio.paused) {
      audio.pause();
      return;
    }
    active?.pause();
    active = audio;
    if (state === "error") {
      audio.load();
      set("idle");
    }
    try {
      await audio.play();
    } catch {
      set("error");
    }
  }
  return (
    <div>
      <audio
        ref={ref}
        src={url}
        preload="none"
        onPlaying={() => set("playing")}
        onPause={() => set((last) => (last === "playing" ? "idle" : last))}
        onEnded={() => set("ended")}
        onError={() => set("error")}
      />
      <button type="button" className="secondary" onClick={toggle}>
        {state === "playing" ? (
          <>
            <Pause />
            Пауза
          </>
        ) : (
          <>
            <Volume2 />
            {state === "ended"
              ? "Чуй отново"
              : state === "error"
                ? "Опитай отново"
                : label}
          </>
        )}
      </button>
      {state === "error" && (
        <p role="alert" className="error">
          Записът не е достъпен в момента.
        </p>
      )}
    </div>
  );
}
export function VoicePicker({
  initial,
  existing = false,
}: {
  initial: string;
  existing?: boolean;
}) {
  const id = useId();
  const voices = useData<Voice[]>("/voices");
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
              ? "Текущият глас вече не е достъпен. Можеш да промениш срока или да избереш друг глас."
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
export function usePreparation(base: string, enabled: boolean, poll: boolean) {
  const progress = useData<Preparation>(
    base + "/preparation",
    poll ? 3000 : undefined,
    enabled,
  );
  const pending = progress.data?.items.some(
    (item) => item.status === "pending",
  );
  // The event poll can observe the last completed recording before this query does.
  const { refetch } = progress;
  useEffect(() => {
    if (enabled && !poll && pending) void refetch();
  }, [enabled, poll, pending, refetch]);
  useEffect(() => {
    if (!import.meta.env.PROD || !enabled || !poll || !pending) return;
    const wake = () => {
      if (!document.hidden)
        void api(base + "/process", "POST").catch(() => undefined);
    };
    const handle = window.setInterval(wake, 15000);
    return () => window.clearInterval(handle);
  }, [enabled, poll, pending, base]);
  return progress;
}
export function Recording({ item, base }: { item: Item; base: string }) {
  const retry = useAction(() =>
    api(base + "/fortunes/" + item.fortune_id + "/retry", "POST", {}),
  );
  if (item.preview_url)
    return (
      <div className="mt-3">
        <Listen
          url={item.preview_url}
          key={item.preview_url}
          label="Чуй записа"
        />
      </div>
    );
  return item.status === "failed" ? (
    <div>
      <p>Не успяхме да подготвим записа.</p>
      <Feedback error={retry.error} />
      <button
        type="button"
        className="secondary"
        disabled={retry.isPending}
        onClick={() => retry.mutate(undefined)}
      >
        Опитай отново
      </button>
    </div>
  ) : null;
}
