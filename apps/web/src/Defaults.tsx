import { VoicePicker } from "./Voice";

export function Options({ items }: { items: Record<string, string> }) {
  return (
    <>
      {Object.entries(items).map(([v, label]) => (
        <option key={v} value={v}>
          {label}
        </option>
      ))}
    </>
  );
}

export function Defaults({ voice }: { voice: string }) {
  return <VoicePicker initial={voice} />;
}
