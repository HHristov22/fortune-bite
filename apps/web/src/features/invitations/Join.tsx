import { joinGroup } from "./api";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAction } from "../../shared/api/client";
import { Back, Feedback } from "../../shared/components/ui";

export function Join({
  invitation,
  clearInvitation,
}: {
  invitation: string;
  clearInvitation: (v: string) => void;
}) {
  const nav = useNavigate();
  const [code] = useState(invitation);
  useEffect(() => {
    clearInvitation("");
    if (location.hash) nav("/groups/join", { replace: true });
  }, [clearInvitation, nav]);
  const join = useAction(joinGroup, (r) => nav("/groups/" + r.group_id));
  return (
    <>
      <Back to="/groups">Моите трапези</Back>
      <h1>Седни на трапезата</h1>
      <form
        className="card stack narrow group-form"
        onSubmit={(e) => {
          e.preventDefault();
          join.mutate(String(new FormData(e.currentTarget).get("code")).trim());
        }}
      >
        <label>
          Код за трапезата
          <input
            name="code"
            required
            defaultValue={code}
            autoComplete="off"
            autoCapitalize="characters"
            spellCheck={false}
            placeholder="Въведи кода от поканата"
            maxLength={128}
          />
        </label>
        <Feedback error={join.error} />
        <button disabled={join.isPending}>Седни на трапезата</button>
      </form>
    </>
  );
}
