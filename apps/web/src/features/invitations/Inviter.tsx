import { useChange } from "../changes";
import { outgoing, invite, revoke as revokeInvitation } from "./api";
import { useState } from "react";
import { UserPlus } from "lucide-react";
import { useData } from "../../shared/api/client";
import { Feedback, Modal } from "../../shared/components/ui";
import { Codes } from "./InvitationCode";

export function Inviter({ groupId }: { groupId: string }) {
  const [visible, set] = useState(false);
  return (
    <>
      <button onClick={() => set(true)}>
        <UserPlus />
        Покани гости
      </button>
      {visible && (
        <Modal title="Покани гости" onClose={() => set(false)}>
          <div className="stack">
            <InviteByName groupId={groupId} />
            <Codes groupId={groupId} />
          </div>
        </Modal>
      )}
    </>
  );
}

function InviteByName({ groupId }: { groupId: string }) {
  const list = useData(outgoing(groupId));
  const [name, setName] = useState("");
  const send = useChange(
    (username: string, refresh) => invite(groupId, username, refresh),
    () => setName(""),
  );
  const revoke = useChange(
    (id: string, refresh) => revokeInvitation(groupId, id, refresh),
    () => send.reset(),
  );
  return (
    <form
      className="stack"
      onSubmit={(e) => {
        e.preventDefault();
        send.mutate(name.trim());
      }}
    >
      <label>
        Потребителско име
        <input
          name="username"
          required
          value={name}
          disabled={send.isPending}
          onChange={(ev) => {
            setName(ev.target.value);
            send.reset();
          }}
          pattern="@?[a-zA-Z]{3}[0-9]{4}"
          placeholder="@......"
          autoComplete="off"
          autoCapitalize="none"
          spellCheck={false}
        />
      </label>
      <Feedback
        error={send.error || list.error || revoke.error}
        success={send.isSuccess ? "Поканата е изпратена." : ""}
      />
      <button disabled={send.isPending}>Изпрати покана</button>
      {!!list.data?.length && (
        <details>
          <summary className="cursor-pointer font-bold">
            Изпратени покани ({list.data.length})
          </summary>
          {list.data.map((i) => (
            <div className="row spread" key={i.id}>
              @{i.username}
              <button
                type="button"
                className="quiet"
                disabled={revoke.isPending}
                onClick={() => revoke.mutate(i.id)}
              >
                Оттегли
              </button>
            </div>
          ))}
        </details>
      )}
    </form>
  );
}
