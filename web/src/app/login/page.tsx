"use client";
import { motion, useReducedMotion } from "framer-motion";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type SyntheticEvent } from "react";
import { z } from "zod";
import { api } from "@/lib/api";
import { DemoInfoSchema } from "@/lib/schemas";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ZoneShell } from "@/components/zone-shell";
import { Icon } from "@/components/landing/reveal";

export default function Login() {
  const r = useRouter(); const calm = useReducedMotion();
  const [err, setErr] = useState(""); const [busy, setBusy] = useState(false); const [u, setU] = useState(""); const [p, setP] = useState("");
  const [demo, setDemo] = useState<{ username: string; password: string } | null>(null);
  useEffect(() => { api("/api/auth/demo-info", DemoInfoSchema).then((d) => { if (d.enabled && d.username && d.password) setDemo({ username: d.username, password: d.password }); }).catch(() => undefined); }, []);
  async function go(user: string, pass: string) {
    setErr(""); setBusy(true);
    try { await api("/api/auth/login", z.object({}).passthrough(), { method: "POST", body: JSON.stringify({ username: user, password: pass }) }); r.push("/app/command-center"); }
    catch { setErr("That username and password don’t match. Please try again."); setBusy(false); }
  }
  function submit(e: SyntheticEvent<HTMLFormElement>) { e.preventDefault(); void go(u, p); }
  return (
    <ZoneShell zone="landing">
      <main className="grid min-h-dvh grid-rows-[auto_1fr_auto] px-5 py-6 sm:px-8">
        <header><Link href="/" className="inline-flex items-center gap-2 rounded-lg font-semibold tracking-tight">
          <span aria-hidden className="grid size-8 place-items-center rounded-lg bg-[var(--primary)] text-white"><Icon name="arrow" className="size-4 -rotate-45" /></span>MAA-Procure</Link></header>
        <div className="grid place-items-center py-10">
          <motion.section aria-labelledby="login-h" className="glass scrim w-full max-w-md rounded-3xl p-7 sm:p-9" initial={calm ? false : { opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.35, ease: "easeOut" }}>
            <h1 id="login-h" className="text-3xl font-semibold">Welcome back</h1>
            <p className="mt-2 text-[var(--muted)]">Sign in to see which parts to order, and when.</p>
            {demo && <div className="mt-5 rounded-2xl border border-amber-200 bg-amber-50 p-4 text-sm"><p className="font-semibold text-amber-950">Local demo account</p>
              <p className="mt-1 text-amber-950">Username <b className="font-mono">{demo.username}</b> · Password <b className="font-mono">{demo.password}</b></p>
              <Button size="sm" className="mt-3" disabled={busy} onClick={() => void go(demo.username, demo.password)}>Sign in as demo</Button>
              <p className="mt-2 text-xs text-amber-900">Shown only on this computer. Change this password or add real accounts under Airline & team after you sign in.</p></div>}
            <form onSubmit={submit} className="mt-6 grid gap-4">
              <Input label="Username" name="u" autoComplete="username" required value={u} onChange={(e) => setU(e.target.value)} />
              <Input label="Password" name="p" type="password" autoComplete="current-password" required value={p} onChange={(e) => setP(e.target.value)} error={err} />
              <Button type="submit" size="lg" disabled={busy} className="mt-1 w-full">{busy ? "Signing in…" : "Sign in"}</Button>
            </form>
            <p className="mt-6 text-sm text-[var(--muted)]">This is a demonstration with simulated data. Ask your administrator for an account.</p>
          </motion.section>
        </div>
        <footer className="text-center text-sm text-[var(--muted)]"><Link href="/" className="underline underline-offset-4 hover:text-[var(--ink)]">Back to the home page</Link></footer>
      </main>
    </ZoneShell>
  );
}
