import { useChange } from "../changes";
import { groupMembers, leaveGroup } from "./api";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { LogOut } from "lucide-react";
import { useData } from "../../shared/api/client";
import { Feedback, Modal } from "../../shared/components/ui";

export function LeaveTable({
  groupId,
  name,
  host,
}: {
  groupId: string;
  name: string;
  host: boolean;
}) {
  const nav = useNavigate();
  const [open, setOpen] = useState(false);
  const members = useData(groupMembers(groupId), undefined, host && open);
  const alone = host && members.data?.length === 1;
  const leave = useChange(
    (_, refresh) => leaveGroup(groupId, refresh),
    () => nav("/groups", { replace: true }),
  );
  const close = () => {
    if (!leave.isPending) setOpen(false);
  };
  return (
    <>
      <button
        className="quiet self-start"
        onClick={() => {
          leave.reset();
          setOpen(true);
        }}
      >
        <LogOut /> Стани от трапезата
      </button>
      {open && (
        <Modal title="Да станеш ли от трапезата?" onClose={close}>
          <div className="stack">
            {host && (
              <Feedback busy={members.isPending} error={members.error} />
            )}
            {alone ? (
              <>
                <p>
                  На „{name}“ няма друг човек, който да поеме трапезата. Можеш
                  да поканиш гост или да я изтриеш.
                </p>
                <Link className="btn" to={"/groups/" + groupId + "/manage"}>
                  Към настройките
                </Link>
              </>
            ) : (
              (!host || members.isSuccess) && (
                <>
                  {host && (
                    <p>
                      Случайно избран гост ще поеме „{name}“. Ако се върнеш, ще
                      си гост.
                    </p>
                  )}
                  <p>
                    Поканите и кодовете ти за „{name}“ ще спрат да важат. За да
                    се върнеш, ще ти трябва нов код или нова покана.
                  </p>
                  <Feedback error={leave.error} />
                  <button
                    disabled={leave.isPending}
                    onClick={() => leave.mutate(undefined)}
                  >
                    Стани от трапезата
                  </button>
                </>
              )
            )}
            <button
              className="secondary"
              disabled={leave.isPending}
              onClick={close}
            >
              Оставам
            </button>
          </div>
        </Modal>
      )}
    </>
  );
}
