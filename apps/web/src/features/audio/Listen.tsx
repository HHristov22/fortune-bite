import { useEffect, useRef, useState } from "react";
import { Volume2, Pause } from "lucide-react";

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
