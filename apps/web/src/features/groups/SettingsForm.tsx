import { useChange } from "../changes";
import { createGroup, renameGroup, type Group } from "./api";
import { Options } from "./Defaults";
import { Deadline, Reading } from "../events/TableFields";
import { useWriters } from "../events/Writers";
import { useNavigate } from "react-router-dom";
import { Back, Feedback } from "../../shared/components/ui";
import { kinds } from "./GroupLabels";

export function SettingsForm({
  group: g,
}: {
  group?: Pick<Group, "name" | "id" | "kind">;
}) {
  const nav = useNavigate();
  const { rules, field } = useWriters({
    is_owner: true,
    writer_mode: "review",
  });
  const save = useChange(async (form: FormData, refresh) => {
    const name = String(form.get("name")).trim();
    if (g) {
      await renameGroup(g.id, name, refresh);
      return;
    }
    const kind = form.get("kind");
    if (kind !== "family" && kind !== "friends" && kind !== "community")
      throw new Error("Избери кого ще поканиш.");
    const created = await createGroup(
      {
        name,
        kind,
        ...rules,
        ends_on: String(form.get("ends_on")),
        audio_mode:
          form.get("audio_mode") === "text_only" ? "text_only" : "required",
        default_voice_id: String(form.get("voice_id") ?? "lora"),
      },
      refresh,
    );
    nav("/groups/" + created.id, { replace: true });
  });
  return (
    <>
      {!g && (
        <>
          <Back to="/groups">Моите трапези</Back>
          <h1>Сложи трапеза</h1>
        </>
      )}
      <form
        className={"card stack group-form " + (g ? "narrow" : "table-setup")}
        onSubmit={(e) => {
          e.preventDefault();
          if (!save.isPending) save.mutate(new FormData(e.currentTarget));
        }}
      >
        {g && <h2>За трапезата</h2>}
        <fieldset disabled={save.isPending} className={g ? "stack" : "columns"}>
          <div className="stack">
            <label>
              Име на трапезата
              <input
                name="name"
                placeholder="Например Коледа у дома"
                required
                pattern=".*\S.*"
                maxLength={100}
                defaultValue={g?.name}
              />
            </label>
            {!g && (
              <>
                <label>
                  Кого ще поканиш?
                  <select name="kind" defaultValue="family">
                    <Options items={kinds} />
                  </select>
                </label>
                <Deadline />
              </>
            )}
          </div>
          {!g && (
            <div className="stack">
              {field}
              <Reading />
            </div>
          )}
        </fieldset>
        <Feedback
          error={save.error}
          success={g && save.isSuccess ? "Името е запазено." : ""}
        />
        <button disabled={save.isPending}>
          {g ? "Запази името" : "Сложи трапеза"}
        </button>
      </form>
    </>
  );
}
