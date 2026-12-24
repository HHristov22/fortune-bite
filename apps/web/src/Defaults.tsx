import { VoicePicker } from "./Voice";
export const modes = {
  manual: "Написани от админ",
  builtin: "От FortuneBite",
  mixed: "Смесено",
};
export function Options({ items }: { items: Record<string, string> }) {
  return Object.entries(items).map(([v, label]) => (
    <option key={v} value={v}>
      {label}
    </option>
  ));
}

export function Defaults({
  count,
  mode,
  voice,
}: {
  count: number;
  mode: string;
  voice: string;
}) {
  return (
    <>
      <label>
        Брой късмети
        <input
          required
          type="number"
          min={1}
          max={200}
          name="target_count"
          defaultValue={count}
        />
      </label>
      <label>
        Режим
        <select name="source_mode" defaultValue={mode}>
          <Options items={modes} />
        </select>
      </label>
      <VoicePicker initial={voice} />{" "}
    </>
  );
}
