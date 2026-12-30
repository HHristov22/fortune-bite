import { useChange } from "../changes";
import { deleteGroup, type Group } from "./api";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Trash2 } from "lucide-react";
import { Feedback, Modal } from "../../shared/components/ui";

export function DeleteTable({ group }: { group: Pick<Group, "id" | "name"> }) {
  const nav = useNavigate();
  const [open, setOpen] = useState(false);
  const remove = useChange(
    (_, refresh) => deleteGroup(group.id, refresh),
    () => {
      setOpen(false);
      nav("/groups", { replace: true });
    },
  );
  return (
    <>
      <button
        className="delete-table"
        onClick={() => {
          remove.reset();
          setOpen(true);
        }}
      >
        <Trash2 />
        Изтрий трапезата
      </button>
      {open && (
        <Modal
          title="Да изтрия ли трапезата?"
          onClose={() => {
            if (!remove.isPending) setOpen(false);
          }}
        >
          <div className="stack">
            <p>
              „{group.name}“ ще бъде изтрита за всички заедно с баницата и
              поканите. Това действие е необратимо.
            </p>
            <p>Всеки ще запази получените текстове в „Моите късмети“.</p>
            <Feedback error={remove.error} />
            <button
              className="delete-table"
              disabled={remove.isPending}
              onClick={() => remove.mutate(undefined)}
            >
              <Trash2 />
              Изтрий завинаги
            </button>
            <button
              className="secondary"
              disabled={remove.isPending}
              onClick={() => setOpen(false)}
            >
              Отказ
            </button>
          </div>
        </Modal>
      )}
    </>
  );
}
