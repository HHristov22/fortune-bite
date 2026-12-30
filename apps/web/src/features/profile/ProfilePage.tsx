import { useAccountCache } from "../authentication/queries";
import { changeAvatar, type Profile } from "./api";
import { useState } from "react";
import { Avatar, AvatarPicker } from "../../shared/components/Avatar";
import { useAction } from "../../shared/api/client";
import { Clipboard, Feedback, Modal } from "../../shared/components/ui";
import { Security } from "./Security";
import { Details } from "./Details";
import { VerifyEmail } from "./VerifyEmail";
import "./profile.css";

export function ProfilePage({ me }: { me: Profile }) {
  const account = useAccountCache();
  const [editing, setEditing] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const incomplete = !me.gender || !me.email;
  const [choice, choose] = useState<number>();
  const save = useAction(
    async (avatar: number) => {
      account.avatar(me.id, avatar, me.avatar_id);
      try {
        const saved = await changeAvatar(avatar);
        account.avatar(me.id, saved.avatar_id, avatar);
      } catch (error) {
        account.avatar(me.id, me.avatar_id, avatar);
        throw error;
      }
    },
    () => choose(undefined),
  );

  return (
    <>
      <h1>Моят профил</h1>
      <section className="card stack profile-card">
        <Avatar id={me.avatar_id} />
        <button
          type="button"
          className="secondary self-start"
          onClick={() => {
            save.reset();
            choose(me.avatar_id);
          }}
        >
          Смени героя
        </button>
        {choice !== undefined && (
          <Modal title="Смени героя" onClose={() => choose(undefined)}>
            <div className="stack">
              <AvatarPicker value={choice} onChange={choose} />
              <Feedback error={save.error} />
              <button
                disabled={save.isPending || choice === me.avatar_id}
                onClick={() => save.mutate(choice)}
              >
                Запази героя
              </button>
            </div>
          </Modal>
        )}
        <h2>
          {me.first_name} {me.middle_name} {me.last_name}
        </h2>
        {incomplete || editing ? (
          <Details
            me={me}
            required={incomplete}
            done={() => setEditing(false)}
          />
        ) : (
          <>
            <div className="profile-details">
              <p>{me.email}</p>
              <p>{me.gender === "female" ? "Жена" : "Мъж"}</p>
            </div>
            <div className="row">
              <button
                type="button"
                className="secondary"
                onClick={() => setEditing(true)}
              >
                Редактирай профила
              </button>
              {!me.email_verified && (
                <button
                  type="button"
                  className="secondary"
                  onClick={() => setConfirming(true)}
                >
                  Потвърди имейла
                </button>
              )}
            </div>
          </>
        )}
        {confirming && (
          <VerifyEmail me={me} close={() => setConfirming(false)} />
        )}
        <div className="entry profile-handle">
          <p>Потребителско име</p>
          <div className="row spread">
            <strong>@{me.username}</strong>
            <Clipboard value={"@" + me.username} />
          </div>
          <p>
            Сподели това потребителско име, за да получиш покана за трапеза.
          </p>
        </div>
      </section>
      <Security me={me} />
    </>
  );
}
