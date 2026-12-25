export function ScoreboardSkeleton() {
  return (
    <div className="space-y-4 animate-pulse" aria-label="Loading match scorecard" role="status">
      <div className="rounded-2xl bg-pitch-900/90 p-5 h-44" />
      <div className="grid grid-cols-3 gap-2">
        <div className="h-10 rounded-xl bg-slate-200/80" />
        <div className="h-10 rounded-xl bg-slate-200/80" />
        <div className="h-10 rounded-xl bg-slate-200/80" />
      </div>
      <div className="rounded-2xl bg-white p-5 space-y-3 shadow-card">
        <div className="h-5 w-36 bg-slate-200 rounded" />
        <div className="h-9 bg-slate-100 rounded-lg" />
        <div className="h-9 bg-slate-100 rounded-lg" />
        <div className="h-9 bg-slate-100 rounded-lg" />
      </div>
    </div>
  );
}

export function ListSkeleton({ rows = 4 }: { rows?: number }) {
  return (
    <div className="space-y-2.5 animate-pulse" aria-label="Loading content" role="status">
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="h-16 rounded-xl bg-slate-200/70" />
      ))}
    </div>
  );
}
