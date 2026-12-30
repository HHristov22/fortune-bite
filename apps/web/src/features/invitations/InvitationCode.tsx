import { INVITATION_HOURS } from "../../api/generated/limits";
import { issueCode } from "./api";
import { lazy, Suspense, useState } from "react";
import { Share2, QrCode } from "lucide-react";
import { useAction } from "../../shared/api/client";
import { Clipboard, Feedback, Modal } from "../../shared/components/ui";

const QRCodeSVG = lazy(() =>
  import("qrcode.react").then((m) => ({ default: m.QRCodeSVG })),
);
function Issued({ code, close }: { code: string; close: () => void }) {
  const url = location.origin + "/groups/join#" + code;
  const [error, setError] = useState<Error>();
  async function share() {
    setError(undefined);
    try {
      await navigator.share({
        title: "FortuneBite",
        text: "Запазих ти място на трапезата във FortuneBite!",
        url,
      });
    } catch (e) {
      if (!(e instanceof DOMException && e.name === "AbortError"))
        setError(new Error("Не успяхме да споделим поканата. Копирай кода."));
    }
  }
  return (
    <Modal title="Код за трапезата" onClose={close}>
      <div className="stack">
        <p>Поканата е активна {INVITATION_HOURS} часа.</p>
        <div className="row">
          <strong className="text-xl">{code}</strong>
          <Clipboard value={code} />
        </div>
        <Suspense
          fallback={
            <p
              role="status"
              className="self-center grid place-items-center w-40 h-40"
            >
              Подготвяме кода…
            </p>
          }
        >
          <QRCodeSVG
            className="self-center"
            value={url}
            size={160}
            marginSize={4}
            fgColor="#123b32"
            level="M"
            role="img"
            aria-label="QR код за трапезата"
          />
        </Suspense>
        {"share" in navigator && (
          <button className="secondary" onClick={share}>
            <Share2 />
            Сподели покана
          </button>
        )}
        <Feedback error={error} />
        <button onClick={close}>Готово</button>
      </div>
    </Modal>
  );
}
export function Codes({ groupId }: { groupId: string }) {
  const create = useAction(() => issueCode(groupId));
  return (
    <section className="entry stack">
      <button
        className="secondary"
        disabled={create.isPending}
        onClick={() => create.mutate(undefined)}
      >
        <QrCode />
        Генерирай код
      </button>
      {create.data && (
        <Issued code={create.data.code} close={() => create.reset()} />
      )}
      <Feedback error={create.error} />
    </section>
  );
}
