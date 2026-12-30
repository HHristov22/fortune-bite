import { Crown, UserRound } from "lucide-react";
import type { components } from "../../api/generated/types";

type Group = components["schemas"]["Group"];
export const kinds = {
  family: "Семейство",
  friends: "Приятели",
  community: "Общност",
};
export function Role({
  role,
  label,
}: {
  role: Group["role"];
  label: Group["role_label"];
}) {
  const Symbol = role === "member" ? UserRound : Crown;
  return (
    <span className={"role-label " + role}>
      <Symbol />
      {label}
    </span>
  );
}
