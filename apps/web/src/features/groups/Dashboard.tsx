import { useFallback } from "../../shared/api/live";
import { groups as activeGroups, archives as archivedGroups } from "./api";
import { TableActions } from "./TableActions";
import { useData } from "../../shared/api/client";
import { Feedback } from "../../shared/components/ui";
import { GroupSummary } from "./GroupSummary";
import { DeleteTable } from "./DeleteTable";
import { date } from "../../shared/time";

export function Dashboard() {
  const groups = useData(activeGroups, useFallback(10000));
  const archives = useData(archivedGroups);
  return (
    <>
      {(groups.data?.length ?? 0) > 1 && (
        <a className="sr-only focus:not-sr-only" href="#my-tables">
          Към моите трапези
        </a>
      )}
      <TableActions />
      <Feedback busy={groups.isPending} error={groups.error} />
      {!!groups.data?.length && (
        <section className="stack">
          <h2 id="my-tables" tabIndex={-1}>
            Моите трапези
          </h2>
          <div className="group-grid">
            {groups.data.map((g) => (
              <GroupSummary key={g.id} group={g} />
            ))}
          </div>
        </section>
      )}
      <Feedback error={archives.error} />
      {!!archives.data?.length && (
        <details className="card">
          <summary className="cursor-pointer font-bold">
            Стари трапези ({archives.data.length})
          </summary>
          {archives.data.map((group) => (
            <div className="entry row spread" key={group.id}>
              <span>
                {group.name} · {date(group.archived_at)}
              </span>
              <DeleteTable group={group} />
            </div>
          ))}
        </details>
      )}
    </>
  );
}
