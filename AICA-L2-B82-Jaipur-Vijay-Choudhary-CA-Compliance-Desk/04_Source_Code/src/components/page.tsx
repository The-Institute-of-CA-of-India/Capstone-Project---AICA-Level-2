export function Page({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <>
      <h1 className="mb-4 text-2xl font-bold">{title}</h1>
      <div className="space-y-4">{children}</div>
    </>
  );
}

export function ComingSoon({ phase, what }: { phase: number; what: string }) {
  return (
    <div className="card text-slate-600">
      <p>{what}</p>
      <p className="mt-1 text-sm">Arrives in Phase {phase}.</p>
    </div>
  );
}
