export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <main className="mx-auto flex min-h-dvh max-w-sm flex-col justify-center gap-6 p-5">
      <header>
        <p className="text-sm font-medium text-teal-800">Vijay Choudhary &amp; Associates</p>
        <h1 className="text-2xl font-bold">CA Compliance Desk</h1>
      </header>
      {children}
    </main>
  );
}
