import { useRef, useState } from "react";

export type ChatSummary = { id: string; title: string };

/** The saved chats in the sidebar. `chats` is undefined while loading and null if loading failed. */
export function ChatHistory({
  chats,
  active,
  opening,
  answering,
  german,
  open,
  remove,
}: {
  chats: ChatSummary[] | null | undefined;
  active: string | null;
  opening: string | null;
  answering: boolean;
  german: boolean;
  open: (id: string) => void;
  remove: (chat: ChatSummary) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [candidate, setCandidate] = useState<ChatSummary | null>(null);
  return (
    <nav className="chat-history" aria-labelledby="history-title">
      <h2 id="history-title">{german ? "Verlauf" : "History"}</h2>
      {chats === undefined && <p role="status">{german ? "Wird geladen …" : "Loading…"}</p>}
      {chats === null && (
        <p role="alert">
          {german ? "Der Verlauf konnte nicht geladen werden." : "Couldn’t load your history."}
        </p>
      )}
      {chats?.length === 0 && <p>{german ? "Noch keine Chats" : "No chats yet"}</p>}
      {chats && chats.length > 0 && (
        <ul>
          {chats.map((chat) => (
            <li key={chat.id} className={chat.id === active ? "active" : ""}>
              <button
                className="open-chat"
                title={chat.title}
                aria-current={chat.id === active ? "true" : undefined}
                aria-busy={chat.id === opening}
                onClick={() => open(chat.id)}
              >
                {chat.title}
              </button>
              <button
                className="delete-chat"
                aria-label={(german ? "Chat löschen: " : "Delete chat: ") + chat.title}
                // The answer being written would bring the deleted chat back.
                disabled={answering && chat.id === active}
                onClick={() => {
                  setCandidate(chat);
                  dialog.current?.showModal();
                }}
              >
                ×
              </button>
            </li>
          ))}
        </ul>
      )}
      <dialog
        ref={dialog}
        className="delete-dialog"
        aria-labelledby="delete-title"
        aria-describedby="delete-text"
        // Escape should only close the dialog, not the panels behind it.
        onKeyDown={(event) => event.stopPropagation()}
        onClick={(event) => {
          if (event.target === event.currentTarget) event.currentTarget.close();
        }}
      >
        <div>
          <h2 id="delete-title">{german ? "Chat löschen?" : "Delete chat?"}</h2>
          <p id="delete-text">
            {german
              ? "Dieser Chat wird endgültig gelöscht und kann nicht wiederhergestellt werden."
              : "This chat will be permanently deleted and cannot be restored."}
          </p>
          <p className="delete-name">{candidate?.title}</p>
          <div className="delete-actions">
            <button onClick={() => dialog.current?.close()}>{german ? "Abbrechen" : "Cancel"}</button>
            <button
              className="confirm-delete"
              onClick={() => {
                dialog.current?.close();
                if (candidate) remove(candidate);
              }}
            >
              {german ? "Löschen" : "Delete"}
            </button>
          </div>
        </div>
      </dialog>
    </nav>
  );
}
