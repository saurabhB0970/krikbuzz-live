import React, { useEffect, useRef, useState } from "react";
import { AlertTriangle, MessageSquare, Send, ShieldCheck } from "lucide-react";
import { ApiError, api } from "../api";
import type { ChatMsg, User } from "../types";

interface FanChatTabProps {
  matchId: string;
  messages: ChatMsg[];
  user: User | null;
  token: string | null;
  onMessageSent: (msg: ChatMsg) => void;
  onOpenAuth: () => void;
}

export function FanChatTab({
  matchId,
  messages,
  user,
  token,
  onMessageSent,
  onOpenAuth,
}: FanChatTabProps) {
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<{ message: string; kind: "rate" | "mod" | "other" } | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length]);

  const handleSend = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!user || !token) {
      onOpenAuth();
      return;
    }
    const trimmed = text.trim();
    if (!trimmed) return;

    setSending(true);
    setError(null);
    try {
      const res = await api.sendChat(matchId, trimmed, token);
      onMessageSent(res.message);
      setText("");
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.status === 429) {
          setError({ message: err.message, kind: "rate" });
        } else if (err.status === 422 || err.data.moderated) {
          setError({ message: err.message, kind: "mod" });
        } else {
          setError({ message: err.message, kind: "other" });
        }
      } else {
        setError({ message: "Failed to send message.", kind: "other" });
      }
    } finally {
      setSending(false);
    }
  };

  return (
    <section className="flex flex-col overflow-hidden rounded-2xl bg-white shadow-card" aria-label="Live fan chat">
      <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3">
        <div className="flex items-center gap-2">
          <MessageSquare className="h-4 w-4 text-pitch-600" aria-hidden="true" />
          <h3 className="text-sm font-bold text-slate-900">Live Fan Chat</h3>
        </div>
        <span className="text-[11px] text-slate-500">AI moderated · 5 msg / 10s</span>
      </div>

      {/* Messages List */}
      <div className="h-80 overflow-y-auto px-4 py-3 space-y-2.5 sm:h-96" role="log" aria-live="polite">
        {messages.length === 0 ? (
          <div className="flex h-full flex-col items-center justify-center text-center">
            <MessageSquare className="h-8 w-8 text-slate-200" aria-hidden="true" />
            <p className="mt-2 text-xs font-semibold text-slate-500">Start the stadium buzz!</p>
            <p className="mt-0.5 text-[11px] text-slate-400">
              Share your reactions — keep it respectful.
            </p>
          </div>
        ) : (
          messages.map((m) => {
            const isMine = user?.id === m.user_id;
            return (
              <div
                key={m.id}
                className={`flex flex-col ${isMine ? "items-end" : "items-start"}`}
              >
                <div className="mb-0.5 flex items-center gap-1.5 text-[11px] text-slate-500">
                  <span className="font-semibold text-slate-700">{m.user_name}</span>
                  {m.user_role === "admin" && (
                    <span className="inline-flex items-center gap-0.5 rounded bg-amber-100 px-1 py-0.2 text-[9px] font-bold uppercase text-amber-800">
                      <ShieldCheck className="h-2.5 w-2.5" aria-hidden="true" /> Admin
                    </span>
                  )}
                  <span className="font-mono text-[10px] text-slate-400">
                    {new Date(m.created_at).toLocaleTimeString([], {
                      hour: "2-digit",
                      minute: "2-digit",
                    })}
                  </span>
                </div>
                <div
                  className={`max-w-[85%] rounded-2xl px-3 py-2 text-xs leading-relaxed sm:text-sm ${
                    isMine
                      ? "bg-pitch-600 text-white rounded-tr-sm"
                      : "bg-slate-100 text-slate-800 rounded-tl-sm"
                  }`}
                >
                  {m.text}
                </div>
              </div>
            );
          })
        )}
        <div ref={bottomRef} />
      </div>

      {/* Moderation / Rate-Limit Error Banner */}
      {error && (
        <div
          role="alert"
          className={`mx-3 mb-2 flex items-start gap-2 rounded-xl px-3 py-2 text-xs font-medium ${
            error.kind === "rate"
              ? "border border-amber-200 bg-amber-50 text-amber-900"
              : "border border-rose-200 bg-rose-50 text-rose-800"
          }`}
        >
          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>{error.message}</span>
        </div>
      )}

      {/* Composer */}
      <form onSubmit={handleSend} className="flex items-center gap-2 border-t border-slate-100 p-3">
        <label htmlFor="fan-chat-input" className="sr-only">
          Chat message
        </label>
        <input
          id="fan-chat-input"
          type="text"
          maxLength={300}
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder={user ? "Say something about the match..." : "Sign in to chat with fans..."}
          className="flex-1 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs outline-none transition focus:border-pitch-600 focus:bg-white focus:ring-2 focus:ring-pitch-100 sm:text-sm"
        />
        <button
          type="submit"
          disabled={sending || (Boolean(user) && !text.trim())}
          aria-label="Send message"
          className="inline-flex h-9 items-center gap-1.5 rounded-xl bg-pitch-600 px-3.5 text-xs font-semibold text-white transition hover:bg-pitch-700 disabled:opacity-50"
        >
          <Send className="h-3.5 w-3.5" aria-hidden="true" />
          <span className="hidden sm:inline">{user ? "Send" : "Sign in"}</span>
        </button>
      </form>
    </section>
  );
}
