import { Bell, BellOff, LogOut, Radio, RefreshCw, ShieldCheck, User as UserIcon, WifiOff } from "lucide-react";
import type { User, WsStatus } from "../types";

interface HeaderProps {
  wsStatus: WsStatus;
  lastSeq: number;
  user: User | null;
  notifEnabled: boolean;
  notifSupported: boolean;
  onToggleNotif: () => void;
  onOpenAuth: () => void;
  onLogout: () => void;
}

export function Header({
  wsStatus,
  lastSeq,
  user,
  notifEnabled,
  notifSupported,
  onToggleNotif,
  onOpenAuth,
  onLogout,
}: HeaderProps) {
  return (
    <header className="sticky top-0 z-30 border-b border-emerald-950/10 bg-pitch-900 text-white backdrop-blur">
      <div className="mx-auto flex max-w-4xl items-center justify-between gap-2 px-3 py-2.5 sm:px-5">
        {/* Brand */}
        <div className="flex items-center gap-2.5 min-w-0">
          <img
            src="/icon.svg"
            alt=""
            className="h-8 w-8 shrink-0 rounded-lg shadow-sm"
            aria-hidden="true"
          />
          <div className="min-w-0">
            <div className="flex items-center gap-1.5">
              <span className="truncate text-sm font-extrabold tracking-tight sm:text-base">
                Krikbuzz Live
              </span>
              <span className="hidden rounded bg-emerald-500/20 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-emerald-200 sm:inline">
                AI
              </span>
            </div>
            <p className="truncate text-[11px] text-emerald-200/80">
              Real-time Match Centre
            </p>
          </div>
        </div>

        {/* Status + Actions */}
        <div className="flex items-center gap-1.5 sm:gap-2">
          <div
            role="status"
            aria-live="polite"
            className="flex items-center gap-1.5 rounded-full bg-white/10 px-2.5 py-1 text-[11px] font-medium"
            title={`WebSocket status: ${wsStatus} (synced to seq #${lastSeq})`}
          >
            {wsStatus === "connected" && (
              <>
                <Radio className="h-3.5 w-3.5 text-emerald-400" aria-hidden="true" />
                <span className="text-emerald-100">Live</span>
              </>
            )}
            {(wsStatus === "connecting" || wsStatus === "reconnecting") && (
              <>
                <RefreshCw className="h-3.5 w-3.5 animate-spin text-amber-300" aria-hidden="true" />
                <span className="text-amber-100">
                  {wsStatus === "reconnecting" ? "Syncing" : "Connecting"}
                </span>
              </>
            )}
            {wsStatus === "offline" && (
              <>
                <WifiOff className="h-3.5 w-3.5 text-rose-300" aria-hidden="true" />
                <span className="text-rose-100">Offline</span>
              </>
            )}
            <span className="hidden font-mono text-[10px] text-emerald-200/75 tabular-nums sm:inline">
              #{lastSeq}
            </span>
          </div>

          {notifSupported && (
            <button
              type="button"
              onClick={onToggleNotif}
              aria-label={notifEnabled ? "Disable wicket alerts" : "Enable wicket alerts"}
              aria-pressed={notifEnabled}
              title={notifEnabled ? "Wicket notifications ON" : "Enable wicket alerts"}
              className={`inline-flex h-8 w-8 items-center justify-center rounded-full transition focus:outline-none focus:ring-2 focus:ring-emerald-400 ${
                notifEnabled
                  ? "bg-amber-400 text-slate-950"
                  : "bg-white/10 text-emerald-100 hover:bg-white/20"
              }`}
            >
              {notifEnabled ? <Bell className="h-4 w-4" /> : <BellOff className="h-4 w-4" />}
            </button>
          )}

          {user ? (
            <div className="flex items-center gap-1.5">
              <span className="hidden items-center gap-1 rounded-full bg-white/10 px-2.5 py-1 text-xs font-medium text-white sm:inline-flex">
                {user.role === "admin" ? (
                  <ShieldCheck className="h-3.5 w-3.5 text-amber-300" aria-hidden="true" />
                ) : (
                  <UserIcon className="h-3.5 w-3.5 text-emerald-300" aria-hidden="true" />
                )}
                <span className="max-w-[96px] truncate">{user.name}</span>
              </span>
              <button
                type="button"
                onClick={onLogout}
                aria-label="Log out"
                title={`Sign out (${user.name})`}
                className="inline-flex h-8 items-center gap-1 rounded-full bg-white/10 px-2.5 text-xs font-medium text-white transition hover:bg-white/20 focus:outline-none focus:ring-2 focus:ring-emerald-400"
              >
                <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
                <span className="hidden sm:inline">Exit</span>
              </button>
            </div>
          ) : (
            <button
              type="button"
              onClick={onOpenAuth}
              className="inline-flex h-8 items-center rounded-full bg-emerald-500 px-3 text-xs font-semibold text-pitch-950 transition hover:bg-emerald-400 focus:outline-none focus:ring-2 focus:ring-emerald-300"
            >
              Sign in
            </button>
          )}
        </div>
      </div>
    </header>
  );
}
