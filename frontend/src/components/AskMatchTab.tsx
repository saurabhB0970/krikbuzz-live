import React, { useRef, useState } from "react";
import { CheckCircle2, Mic, MicOff, Send, ShieldAlert, Sparkles } from "lucide-react";
import { ApiError, api } from "../api";
import type { AskMessage } from "../types";

interface AskMatchTabProps {
  matchId: string;
}

const SUGGESTIONS = [
  "Who is the top scorer?",
  "Current run rate and score?",
  "Best bowler economy?",
  "How many dots and boundaries?",
  "What is the weather tomorrow?",
];

interface SpeechRecognitionInstance {
  lang: string;
  interimResults: boolean;
  maxAlternatives: number;
  start: () => void;
  stop: () => void;
  onresult: ((ev: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onerror: (() => void) | null;
  onend: (() => void) | null;
}

function getSpeechRecognitionCtor(): (new () => SpeechRecognitionInstance) | null {
  const w = window as unknown as {
    SpeechRecognition?: new () => SpeechRecognitionInstance;
    webkitSpeechRecognition?: new () => SpeechRecognitionInstance;
  };
  return w.SpeechRecognition || w.webkitSpeechRecognition || null;
}

export function AskMatchTab({ matchId }: AskMatchTabProps) {
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [listening, setListening] = useState(false);
  const [messages, setMessages] = useState<AskMessage[]>([
    {
      id: "welcome",
      role: "assistant",
      text: "Ask me anything backed by live database stats — top scorer, bowler economy, wickets, run rate, dot balls, boundaries, or extras. I will refuse unanswerable questions without guessing.",
      grounded: true,
    },
  ]);
  const recognitionRef = useRef<SpeechRecognitionInstance | null>(null);
  const voiceSupported = typeof window !== "undefined" && getSpeechRecognitionCtor() !== null;

  const submitQuestion = async (q: string) => {
    const trimmed = q.trim();
    if (!trimmed || loading) return;

    const userMsg: AskMessage = { id: `u-${Date.now()}`, role: "user", text: trimmed };
    setMessages((prev) => [...prev, userMsg]);
    setQuestion("");
    setLoading(true);
    try {
      const res = await api.askMatch(matchId, trimmed);
      setMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: "assistant",
          text: res.answer,
          grounded: res.grounded,
        },
      ]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          id: `e-${Date.now()}`,
          role: "assistant",
          text: err instanceof ApiError ? err.message : "Could not reach the match AI service.",
          grounded: false,
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    void submitQuestion(question);
  };

  const toggleVoice = () => {
    const Ctor = getSpeechRecognitionCtor();
    if (!Ctor) return;
    if (listening && recognitionRef.current) {
      recognitionRef.current.stop();
      setListening(false);
      return;
    }
    const rec = new Ctor();
    rec.lang = "en-IN";
    rec.interimResults = false;
    rec.maxAlternatives = 1;
    rec.onresult = (event) => {
      const transcript = event.results[0]?.[0]?.transcript || "";
      if (transcript) {
        setQuestion(transcript);
        void submitQuestion(transcript);
      }
    };
    rec.onerror = () => setListening(false);
    rec.onend = () => setListening(false);
    recognitionRef.current = rec;
    setListening(true);
    rec.start();
  };

  return (
    <section className="flex flex-col overflow-hidden rounded-2xl bg-white shadow-card" aria-label="Ask the match AI">
      <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3">
        <div className="flex items-center gap-2">
          <Sparkles className="h-4 w-4 text-pitch-600" aria-hidden="true" />
          <h3 className="text-sm font-bold text-slate-900">Ask the Match</h3>
        </div>
        <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-700">
          DB-Grounded AI
        </span>
      </div>

      {/* Suggestion Chips */}
      <div className="no-scrollbar flex gap-1.5 overflow-x-auto border-b border-slate-100 bg-slate-50/70 px-3 py-2">
        {SUGGESTIONS.map((s) => (
          <button
            key={s}
            type="button"
            onClick={() => void submitQuestion(s)}
            className="shrink-0 rounded-full border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-700 transition hover:border-pitch-500 hover:bg-pitch-50 hover:text-pitch-800"
          >
            {s}
          </button>
        ))}
      </div>

      {/* Conversation */}
      <div className="h-72 overflow-y-auto px-4 py-3 space-y-3 sm:h-80" role="log" aria-live="polite">
        {messages.map((m) => (
          <div
            key={m.id}
            className={`flex flex-col ${m.role === "user" ? "items-end" : "items-start"}`}
          >
            <div
              className={`max-w-[90%] rounded-2xl px-3.5 py-2.5 text-xs leading-relaxed sm:text-sm ${
                m.role === "user"
                  ? "bg-slate-900 text-white rounded-tr-sm"
                  : m.grounded
                    ? "border border-emerald-200 bg-emerald-50/70 text-slate-800 rounded-tl-sm"
                    : "border border-amber-200 bg-amber-50/80 text-amber-950 rounded-tl-sm"
              }`}
            >
              {m.role === "assistant" && m.id !== "welcome" && (
                <div className="mb-1 flex items-center gap-1 text-[10px] font-bold uppercase tracking-wide">
                  {m.grounded ? (
                    <span className="inline-flex items-center gap-1 text-emerald-700">
                      <CheckCircle2 className="h-3 w-3" aria-hidden="true" /> Grounded in DB stats
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 text-amber-700">
                      <ShieldAlert className="h-3 w-3" aria-hidden="true" /> Refused · Not in match data
                    </span>
                  )}
                </div>
              )}
              <p>{m.text}</p>
            </div>
          </div>
        ))}
        {loading && (
          <div className="text-xs italic text-slate-400">Checking live match database...</div>
        )}
      </div>

      {/* Input Bar with Voice Button */}
      <form onSubmit={handleSubmit} className="flex items-center gap-2 border-t border-slate-100 p-3">
        {voiceSupported && (
          <button
            type="button"
            onClick={toggleVoice}
            aria-label={listening ? "Stop voice input" : "Ask with voice"}
            aria-pressed={listening}
            title={listening ? "Listening..." : "Voice input (Web Speech API)"}
            className={`inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-xl transition focus:outline-none focus:ring-2 focus:ring-pitch-500 ${
              listening
                ? "bg-rose-600 text-white animate-pulse"
                : "border border-slate-200 bg-slate-50 text-slate-600 hover:bg-slate-100"
            }`}
          >
            {listening ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
          </button>
        )}
        <label htmlFor="ask-match-input" className="sr-only">
          Ask a question about the match
        </label>
        <input
          id="ask-match-input"
          type="text"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder={listening ? "Listening..." : "Ask about score, top scorer, economy..."}
          className="flex-1 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs outline-none transition focus:border-pitch-600 focus:bg-white focus:ring-2 focus:ring-pitch-100 sm:text-sm"
        />
        <button
          type="submit"
          disabled={loading || !question.trim()}
          aria-label="Ask question"
          className="inline-flex h-9 items-center gap-1.5 rounded-xl bg-pitch-600 px-3.5 text-xs font-semibold text-white transition hover:bg-pitch-700 disabled:opacity-50"
        >
          <Send className="h-3.5 w-3.5" aria-hidden="true" />
          <span className="hidden sm:inline">Ask</span>
        </button>
      </form>
    </section>
  );
}
