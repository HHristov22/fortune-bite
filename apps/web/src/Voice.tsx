import type { components } from "./api/generated/types";
import { useEffect, useRef, useState } from "react";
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
export function VoicePicker({ initial }: { initial: string }) {
  const voices = useData<Voice[]>("/voices");
  const [value, set] = useState(initial);
  const current = voices.data?.find((v) => v.id === value);
  const sample = current?.sample_url;
  return (
    <>
      <label>
        Глас от GlasLab
        <select
          name="voice_id"
          required
          value={current?.id ?? ""}
          onChange={(ev) => set(ev.target.value)}
        >
          {!current && (
            <option value="" disabled>
              Избери глас
            </option>
          )}
          {voices.data?.map((v) => (
            <option key={v.id} value={v.id}>
              {v.label}
            </option>
          ))}
        </select>
      </label>
      {voices.data && !current && (
        <p role="status">
          Избраният глас вече не е наличен. Избери друг за новите записи.
        </p>
      )}
      <Feedback error={voices.error} busy={voices.isPending} />
      {sample ? (
        <Listen key={sample} url={sample} label="Чуй пример" />
      ) : (
        current && <p>Все още няма примерен запис за този глас.</p>
      )}
    </>
  );
}
export function AudioNotice() {
  return (
    <p>
      За озвучаване изпращаме на GlasLab текста за прочит или самия късмет, ако
      няма отделен текст. Не включвай лични данни.
    </p>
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
      <p>Записът не бе създаден.</p>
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
