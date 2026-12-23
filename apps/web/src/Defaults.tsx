export const modes = {
  manual: "От групата",
  builtin: "От FortuneBite",
  mixed: "Смесено",
};
const voices = {
  woman: "Жена 1",
  woman2: "Жена 2",
  woman3: "Жена 3",
  man: "Мъж 1",
  man2: "Мъж 2",
  man3: "Мъж 3",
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
      <label>
        Глас
        <select name="voice_id" defaultValue={voice}>
          <Options items={voices} />
        </select>
      </label>
    </>
  );
}
