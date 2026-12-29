import type { components } from "../../api/generated/types";
import { Check } from "lucide-react";
import "./avatar.css";

import santa from "../../avatars/01-santa.png";
import elf from "../../avatars/02-elf.png";
import reindeer from "../../avatars/03-reindeer.png";
import mrsClaus from "../../avatars/04-mrs-claus.png";
import snowman from "../../avatars/05-snowman.png";
import koledar from "../../avatars/06-koledar.png";
import gingerbread from "../../avatars/07-gingerbread.png";
import snowPrincess from "../../avatars/08-snow-princess.png";
import nutcracker from "../../avatars/09-nutcracker.png";
import christmasTree from "../../avatars/10-christmas-tree.png";
import penguin from "../../avatars/11-penguin.png";
import peppermint from "../../avatars/12-peppermint.png";
import partyKing from "../../avatars/13-party-king.png";
import ornaments from "../../avatars/14-ornaments.png";
import polarBear from "../../avatars/15-polar-bear.png";
import grandpa from "../../avatars/16-grandpa.png";
import angel from "../../avatars/17-angel.png";
import cat from "../../avatars/18-cat.png";
import fairyLights from "../../avatars/19-fairy-lights.png";
import gnome from "../../avatars/20-gnome.png";

// The database stores the one-based position in this catalog.
const cast = [
  ["Дядо Коледа", santa],
  ["Коледен елф", elf],
  ["Рудолф", reindeer],
  ["Баба Коледа", mrsClaus],
  ["Снежен човек", snowman],
  ["Коледар", koledar],
  ["Джинджифилово човече", gingerbread],
  ["Снежна принцеса", snowPrincess],
  ["Лешникотрошачката", nutcracker],
  ["Коледна елха", christmasTree],
  ["Пингвин със слушалки", penguin],
  ["Ментова бонбонка", peppermint],
  ["Крал на купона", partyKing],
  ["Коледни топки", ornaments],
  ["Полярно мече", polarBear],
  ["Веселият дядо", grandpa],
  ["Коледно ангелче", angel],
  ["Котарак с панделка", cat],
  ["Коледни светлинки", fairyLights],
  ["Коледно джудже", gnome],
] as const;
export function Avatar({ id }: { id: number }) {
  return (
    <span className="avatar">
      <img src={cast[id - 1][1]} alt="" width="268" height="268" />
    </span>
  );
}
export function AvatarPicker({
  value,
  onChange,
}: {
  value?: number;
  onChange: (id: number) => void;
}) {
  const selected = value ? cast[value - 1] : undefined;
  return (
    <fieldset className="avatar-picker">
      <legend>Избери си герой</legend>
      <p aria-live="polite">
        {selected ? selected[0] : "Кой ще играе твоята роля?"}
      </p>
      <div className="avatar-grid">
        {cast.map(([name], index) => (
          <label key={name} title={name}>
            <input
              type="radio"
              name="avatar_id"
              value={index + 1}
              aria-label={name}
              checked={value === index + 1}
              onChange={() => onChange(index + 1)}
            />
            <Avatar id={index + 1} />
            {value === index + 1 && <Check aria-hidden="true" />}
          </label>
        ))}
      </div>
    </fieldset>
  );
}
export function Person({
  person: p,
}: {
  person: Omit<components["schemas"]["Member"], "id">;
}) {
  return (
    <span className="group-person">
      <Avatar id={p.avatar_id} />
      <span className="person-info">
        <span className="person-heading">
          <span>
            {p.first_name} {p.last_name}
          </span>
          <span className={"role-label " + p.role}>{p.role_label}</span>
        </span>
        <small>@{p.username}</small>
      </span>
    </span>
  );
}
