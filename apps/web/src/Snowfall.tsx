import { useEffect, useRef, useState } from "react";
import { Snowflake } from "lucide-react";

const motionQuery = "(prefers-reduced-motion: reduce)";
const clamp = (value: number) => Math.max(-1, Math.min(1, value));
const turn = 2 * Math.PI;
type SensorPermission =
  "ask" | "pending" | "granted" | "denied" | "off" | "automatic";

function orientationAPI() {
  return window.DeviceOrientationEvent as
    | (typeof DeviceOrientationEvent & {
        requestPermission?: () => Promise<PermissionState>;
      })
    | undefined;
}
function touchDevice() {
  return (
    navigator.maxTouchPoints > 0 ||
    window.matchMedia("(pointer: coarse)").matches
  );
}
function crystal() {
  const shape = new Path2D();
  for (let arm = 0; arm < 6; arm++) {
    const angle = (arm * turn) / 6;
    const x = Math.cos(angle),
      y = Math.sin(angle);
    shape.moveTo(0, 0);
    shape.lineTo(x, y);
    for (const direction of [-1, 1]) {
      shape.moveTo(0.54 * x, 0.54 * y);
      shape.lineTo(
        0.77 * x - 0.25 * direction * y,
        0.77 * y + 0.25 * direction * x,
      );
    }
  }
  return shape;
}

function startSnow(
  canvas: HTMLCanvasElement,
  reduced: boolean,
  tiltEnabled: boolean,
) {
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  const shape = crystal();
  let width = 0,
    height = 0,
    scale = 1,
    frame = 0,
    last = 0,
    elapsed = 0;
  let wind = 0,
    goal = 0,
    source = "calm";
  // The same snowfield survives viewport changes and modal navigation.
  const particles = Array.from({ length: 135 }, (_, i) => {
    const depth = Math.random();
    return {
      x: Math.random(),
      y: Math.random(),
      phase: Math.random() * turn,
      depth,
      radius: i % 9 === 0 ? 7 + 10 * depth : 1.55 + 2.6 * depth,
      crystal: i % 9 === 0,
    };
  });
  function render(context: CanvasRenderingContext2D, delta: number) {
    elapsed += delta;
    wind += (goal - wind) * (1 - Math.exp(-4.2 * delta));
    canvas.dataset.wind = wind.toFixed(2);
    canvas.dataset.source = source;
    context.setTransform(scale, 0, 0, scale, 0, 0);
    context.clearRect(0, 0, width, height);
    context.lineCap = "round";
    context.strokeStyle = "#fff4cc";
    context.fillStyle = "#fffcef";
    const count = Math.min(
      particles.length,
      Math.max(58, Math.round((width * height) / 7700)),
    );
    for (let i = 0; i < count; i++) {
      const p = particles[i];
      const sway = 9 * Math.sin(elapsed * 0.86 + p.phase);
      p.x += (delta * (wind * (78 + 128 * p.depth) + sway)) / (width + 40);
      p.y += (delta * (20 + 34 * p.depth)) / (height + 40);
      p.x -= Math.floor(p.x);
      p.y -= Math.floor(p.y);
      const x = p.x * (width + 40) - 20,
        y = p.y * (height + 40) - 20;
      // Leave space for the illustrated logo and the two primary actions.
      const distance = Math.hypot(
        (x - width / 2) / Math.min(width * 0.52, 315),
        (y - height * 0.48) / 300,
      );
      context.globalAlpha =
        (0.28 + p.depth * 0.44) *
        Math.min(1, Math.max(0.14, (distance - 0.5) * 1.8));
      if (p.crystal) {
        const angle = p.phase + elapsed * (0.11 + p.depth * 0.18) + wind * 0.38;
        const a = scale * p.radius * Math.cos(angle),
          b = scale * p.radius * Math.sin(angle);
        context.setTransform(a, b, -b, a, x * scale, y * scale);
        context.lineWidth = 0.117;
        context.stroke(shape);
        context.setTransform(scale, 0, 0, scale, 0, 0);
      } else {
        context.beginPath();
        context.arc(x, y, p.radius, 0, turn);
        context.fill();
      }
    }
  }
  const resize = () => {
    width = canvas.clientWidth;
    height = canvas.clientHeight;
    scale = Math.min(2, window.devicePixelRatio || 1);
    canvas.width = Math.round(width * scale);
    canvas.height = Math.round(height * scale);
    render(ctx, 0);
  };
  const observer = new ResizeObserver(resize);
  observer.observe(canvas);
  resize();
  if (reduced) return () => observer.disconnect();
  const step = (time: number) => {
    if (!last || time - last >= 1000 / 45) {
      render(ctx, last ? Math.min(0.075, (time - last) / 1000) : 0);
      last = time;
    }
    frame = requestAnimationFrame(step);
  };
  const visibility = () => {
    cancelAnimationFrame(frame);
    last = 0;
    if (!document.hidden) frame = requestAnimationFrame(step);
  };
  const calm = () => {
    source = "calm";
    goal = 0;
  };
  const move = (event: PointerEvent) => {
    if (event.pointerType !== "mouse") return;
    const rect = canvas.getBoundingClientRect();
    source = "pointer";
    goal = clamp((2 * (event.clientX - rect.left)) / rect.width - 1);
  };
  const tilt = (event: DeviceOrientationEvent) => {
    if (event.gamma === null && event.beta === null) return;
    const angle =
      ((screen.orientation?.angle ?? window.orientation ?? 0) * turn) / 360;
    const horizontal =
      (event.gamma ?? 0) * Math.cos(angle) +
      (event.beta ?? 0) * Math.sin(angle);
    if (!Number.isFinite(horizontal)) return;
    source = "tilt";
    goal = clamp(horizontal / 32);
  };
  visibility();
  document.addEventListener("visibilitychange", visibility);
  window.addEventListener("pointermove", move, { passive: true });
  document.documentElement.addEventListener("pointerleave", calm);
  window.addEventListener("blur", calm);
  if (tiltEnabled)
    window.addEventListener("deviceorientation", tilt, { passive: true });
  return () => {
    observer.disconnect();
    cancelAnimationFrame(frame);
    document.removeEventListener("visibilitychange", visibility);
    window.removeEventListener("pointermove", move);
    document.documentElement.removeEventListener("pointerleave", calm);
    window.removeEventListener("blur", calm);
    window.removeEventListener("deviceorientation", tilt);
  };
}
export function Snowfall() {
  const ref = useRef<HTMLCanvasElement>(null);
  const [reduced, setReduced] = useState(() => matchMedia(motionQuery).matches);
  const [permission, setPermission] = useState<SensorPermission>(() =>
    touchDevice() && orientationAPI()?.requestPermission ? "ask" : "automatic",
  );
  const enabled =
    touchDevice() && (permission === "automatic" || permission === "granted");
  useEffect(() => {
    const preference = matchMedia(motionQuery);
    const update = () => setReduced(preference.matches);
    preference.addEventListener("change", update);
    return () => preference.removeEventListener("change", update);
  }, []);
  useEffect(
    () => startSnow(ref.current!, reduced, enabled),
    [reduced, enabled],
  );
  async function toggle() {
    if (permission === "granted") {
      setPermission("off");
      return;
    }
    if (permission === "off") {
      setPermission("granted");
      return;
    }
    setPermission("pending");
    try {
      const answer = await orientationAPI()?.requestPermission?.();
      setPermission(answer === "granted" ? "granted" : "denied");
    } catch {
      setPermission("denied");
    }
  }
  return (
    <>
      <canvas
        className="flakes"
        aria-hidden="true"
        ref={ref}
        data-motion={reduced ? "reduced" : "active"}
      />
      {!reduced && permission !== "automatic" && (
        <div className="tilt-setting">
          {permission === "denied" ? (
            <p role="status">Няма достъп до датчика за наклон.</p>
          ) : (
            <button
              type="button"
              className="quiet"
              aria-label="Накланяй за вятър"
              aria-pressed={enabled}
              disabled={permission === "pending"}
              onClick={toggle}
            >
              <Snowflake aria-hidden="true" />
              Накланяй за вятър
            </button>
          )}
        </div>
      )}
    </>
  );
}
