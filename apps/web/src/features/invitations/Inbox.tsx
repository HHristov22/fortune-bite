import { useChange } from "../changes";
import { incoming, answerInvitation } from "./api";
import { useNavigate } from "react-router-dom";
import { useData } from "../../shared/api/client";
import { Back, Feedback } from "../../shared/components/ui";
import { date } from "../../shared/time";

export function Inbox() {
  const inbox = useData(incoming);
  const nav = useNavigate();
  const answer = useChange(answerInvitation, (r) => {
    if (r) nav("/groups/" + r.group_id);
  });
  return (
    <>
      <Back to="/groups">Моите трапези</Back>
      <h1>Получени покани</h1>
      <Feedback busy={inbox.isPending} error={inbox.error || answer.error} />
      {!inbox.data?.length && inbox.data && <p>Нямаш нови покани.</p>}
      {inbox.data?.map((i) => (
        <article key={i.id} className="card stack">
          <h2>{i.group_name}</h2>
          <p>
            {i.invited_by} те кани на трапезата. Поканата важи до{" "}
            {date(i.expires_at)}
          </p>
          <div className="intake-actions">
            <button
              disabled={answer.isPending}
              onClick={() => answer.mutate({ id: i.id, accept: true })}
            >
              Седни на трапезата
            </button>
            <button
              className="secondary"
              disabled={answer.isPending}
              onClick={() => answer.mutate({ id: i.id, accept: false })}
            >
              Откажи
            </button>
          </div>
        </article>
      ))}
    </>
  );
}
