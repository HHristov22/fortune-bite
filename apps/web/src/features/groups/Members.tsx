import { useChange } from "../changes";
import { groupMembers, removeMember } from "./api";
import { Person } from "../../shared/components/Avatar";
import { useData } from "../../shared/api/client";
import { Feedback } from "../../shared/components/ui";

export function Members({ groupId }: { groupId: string }) {
  const members = useData(groupMembers(groupId));
  const remove = useChange((id: string, refresh) =>
    removeMember(groupId, id, refresh),
  );
  return (
    <section className="card stack">
      <h2>На трапезата</h2>
      <Feedback
        busy={members.isPending}
        error={members.error || remove.error}
      />
      {members.data?.map((m) => (
        <div className="entry table-member" key={m.id}>
          <Person person={m} />
          {m.role !== "owner" && (
            <button
              className="quiet"
              disabled={remove.isPending}
              onClick={() => {
                if (confirm("Да премахна ли @" + m.username + " от трапезата?"))
                  remove.mutate(m.id);
              }}
            >
              Премахни
            </button>
          )}
        </div>
      ))}
    </section>
  );
}
