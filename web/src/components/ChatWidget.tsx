import { useEffect, useRef, useState } from "react";
import { getAccessToken } from "../api";

interface Message {
  role: "user" | "assistant";
  content: string;
}

export default function ChatWidget() {
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [sessionId] = useState<string>(() => crypto.randomUUID());
  const [error, setError] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  async function sendMessage() {
    const trimmedInput = input.trim();
    if (!trimmedInput || loading) return;

    setInput("");
    setLoading(true);
    setError(null);
    setMessages((prev) => [...prev, { role: "user", content: trimmedInput }]);

    try {
      const token = getAccessToken() ?? "";
      const res = await fetch("/api/chat/", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ session_id: sessionId, message: trimmedInput }),
      });

      if (!res.ok) {
        let errMsg = "Erreur lors de la communication avec l'assistant.";
        try {
          const errData = await res.json();
          // Le backend renvoie des messages fixes et neutres dans « error »
          // (refus d'injection, blocage, service indisponible).
          if (typeof errData.error === "string") errMsg = errData.error;
          else if (errData.detail) errMsg = errData.detail;
          else if (errData.message) errMsg = errData.message;
        } catch {
          // ignore parse error
        }
        setError(errMsg);
      } else {
        const data = await res.json();
        setMessages((prev) => [
          ...prev,
          { role: "assistant", content: data.response },
        ]);
      }
    } catch {
      setError("Impossible de contacter le serveur. Vérifiez votre connexion.");
    } finally {
      setLoading(false);
    }
  }

  function handleKeyDown(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  }

  return (
    <div style={{ position: "fixed", bottom: 24, right: 24, zIndex: 9999 }}>
      {open && (
        <div
          style={{
            width: 360,
            height: 500,
            background: "#fff",
            borderRadius: 12,
            boxShadow: "0 8px 32px rgba(0,0,0,0.18)",
            display: "flex",
            flexDirection: "column",
            marginBottom: 12,
            overflow: "hidden",
          }}
        >
          {/* Header */}
          <div
            style={{
              background: "#2563eb",
              color: "#fff",
              padding: "12px 16px",
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              flexShrink: 0,
            }}
          >
            <span style={{ fontWeight: 600, fontSize: 15 }}>
              Assistant SecOnDemand
            </span>
            <button
              onClick={() => setOpen(false)}
              style={{
                background: "none",
                border: "none",
                color: "#fff",
                fontSize: 20,
                cursor: "pointer",
                lineHeight: 1,
                padding: "0 4px",
              }}
              aria-label="Fermer"
            >
              ×
            </button>
          </div>

          {/* Messages */}
          <div
            style={{
              flexGrow: 1,
              overflowY: "auto",
              padding: 12,
              display: "flex",
              flexDirection: "column",
            }}
          >
            {messages.length === 0 && (
              <p
                style={{
                  color: "#9ca3af",
                  fontSize: 13,
                  textAlign: "center",
                  marginTop: 16,
                }}
              >
                Posez une question à l&apos;assistant.
              </p>
            )}
            {messages.map((msg, i) => (
              <div
                key={i}
                style={{
                  display: "flex",
                  justifyContent: msg.role === "user" ? "flex-end" : "flex-start",
                  marginBottom: 8,
                }}
              >
                <div
                  style={{
                    background:
                      msg.role === "user" ? "#2563eb" : "#f3f4f6",
                    color: msg.role === "user" ? "#fff" : "#111827",
                    borderRadius: 8,
                    padding: "8px 12px",
                    maxWidth: "80%",
                    fontSize: 14,
                    whiteSpace: "pre-wrap",
                    wordBreak: "break-word",
                  }}
                >
                  {msg.content}
                </div>
              </div>
            ))}
            {loading && (
              <div style={{ display: "flex", justifyContent: "flex-start", marginBottom: 8 }}>
                <div
                  style={{
                    background: "#f3f4f6",
                    color: "#6b7280",
                    borderRadius: 8,
                    padding: "8px 12px",
                    fontSize: 14,
                    fontStyle: "italic",
                  }}
                >
                  …
                </div>
              </div>
            )}
            <div ref={bottomRef} />
          </div>

          {/* Error */}
          {error && (
            <div
              style={{
                color: "#dc2626",
                fontSize: 12,
                padding: "4px 12px",
                flexShrink: 0,
              }}
            >
              {error}
            </div>
          )}

          {/* Input area */}
          <div
            style={{
              display: "flex",
              gap: 8,
              padding: "10px 12px",
              borderTop: "1px solid #e5e7eb",
              flexShrink: 0,
            }}
          >
            <textarea
              rows={2}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Votre message…"
              style={{
                flexGrow: 1,
                border: "1px solid #d1d5db",
                borderRadius: 6,
                padding: 8,
                resize: "none",
                fontSize: 14,
                fontFamily: "inherit",
                outline: "none",
              }}
            />
            <button
              onClick={sendMessage}
              disabled={loading || input.trim() === ""}
              style={{
                background:
                  loading || input.trim() === "" ? "#93c5fd" : "#2563eb",
                color: "#fff",
                border: "none",
                borderRadius: 6,
                padding: "0 14px",
                cursor:
                  loading || input.trim() === "" ? "not-allowed" : "pointer",
                fontSize: 14,
                fontWeight: 600,
                alignSelf: "stretch",
              }}
            >
              Envoyer
            </button>
          </div>
        </div>
      )}

      {/* Floating toggle button */}
      <button
        onClick={() => setOpen((prev) => !prev)}
        aria-label={open ? "Fermer le chat" : "Ouvrir le chat"}
        style={{
          width: 56,
          height: 56,
          borderRadius: "50%",
          background: "#2563eb",
          color: "#fff",
          border: "none",
          cursor: "pointer",
          fontSize: 26,
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          boxShadow: "0 4px 16px rgba(37,99,235,0.4)",
          marginLeft: "auto",
        }}
      >
        💬
      </button>
    </div>
  );
}
