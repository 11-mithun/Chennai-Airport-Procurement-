"use client";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import Link from "next/link";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { z } from "zod";
import { api } from "@/lib/api";
import { DashboardSchema, OverviewSchema, TasksSchema } from "@/lib/schemas";
import { useMe } from "@/lib/providers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { GlassCard } from "@/components/ui/glass-card";
import { Input, Select } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { StatTile } from "@/components/ui/stat-tile";
import { useToasts } from "@/components/ui/toast";
import { RoleGate } from "./role-gate";
import { Panel, PRIORITY_TONE, j, useErr } from "./shared";

const z0 = z.object({}).passthrough();
const KIND_DOT: Record<string, string> = { order: "bg-amber-400", arrival: "bg-sky-400", request: "bg-violet-400", decision: "bg-emerald-400", task: "bg-emerald-400", delivery: "bg-sky-400" };
const inDays = (n: number) => (n === 0 ? "today" : n === 1 ? "tomorrow" : `in ${n} days`);

/** Dashboard overview: who this is for, what is done today, what needs the most focus, the team's task list and what is coming up. */
export function TodayOverview() {
  const me = useMe(); const reduce = useReducedMotion();
  const ov = useQuery({ queryKey: ["overview"], queryFn: () => api("/api/dashboard/overview", OverviewSchema), refetchInterval: 30_000 });
  const dash = useQuery({ queryKey: ["dashboard"], queryFn: () => api("/api/dashboard", DashboardSchema) });
  const d = ov.data; const stagger = (i: number) => (reduce ? {} : { initial: { opacity: 0, y: 10 }, animate: { opacity: 1, y: 0 }, transition: { delay: 0.05 * i, duration: 0.3 } });
  if (!d) return <div className="grid gap-4"><Skeleton className="h-28" /><div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-28" />)}</div></div>;
  const types = Object.entries(d.fleet.types).map(([t, n]) => `${n} × ${t}`).join(" · ");
  return (
    <div className="grid gap-5">
      <motion.section aria-label="Welcome" {...stagger(0)} className="relative overflow-hidden rounded-3xl border border-[var(--line)] bg-gradient-to-br from-amber-100 via-white to-sky-100 p-5 shadow-sm sm:p-7">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div><p className="text-xs font-semibold tracking-wider text-amber-800 uppercase">Day {d.day} · {d.operator.base}</p>
            <h2 className="font-display mt-1 text-3xl font-bold">Welcome back, {me.data?.username}</h2>
            <p className="mt-1 max-w-xl text-[var(--muted)]">Here is what {d.operator.airline} needs from you today. The data in this demo is simulated.</p></div>
          <div className="grid gap-1 text-sm sm:text-right"><span className="font-semibold">{d.operator.airline} ({d.operator.iata}/{d.operator.icao})</span><span className="text-[var(--muted)]">{d.fleet.aircraft} aircraft · {d.fleet.engines} engines in service</span>
            <span className="text-xs text-[var(--muted)]">{types}</span>{d.fleet.engines_flagged > 0 && <Badge tone="warn" className="justify-self-start sm:justify-self-end">{d.fleet.engines_flagged} engine(s) with unusual readings</Badge>}</div>
        </div>
      </motion.section>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <motion.div {...stagger(1)}><StatTile tone="amber" label="To order today" value={dash.data?.order_now ?? null} note="parts whose order window is closing" /></motion.div>
        <motion.div {...stagger(2)}><StatTile tone="emerald" label="Done today" value={d.done_today.length} note="decisions, deliveries and tasks" /></motion.div>
        <motion.div {...stagger(3)}><StatTile tone="sky" label="Open tasks" value={d.tasks.length} note="on your team's list" /></motion.div>
        <motion.div {...stagger(4)}><StatTile tone="rose" label="Overall risk" value={dash.data?.risk_index != null ? `${dash.data.risk_index.toFixed(1)}%` : null} note="average chance a part arrives too late if you wait" /></motion.div>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Panel title="Needs the most focus" tone="rose" help="The orders with the highest chance of grounding an aircraft if you wait.">
          {d.focus.length === 0 ? <p>Nothing urgent. When the simulation runs, the riskiest orders appear here.</p> : <ul className="grid gap-2">{d.focus.map((f, i) => (
            <motion.li key={f.id} {...stagger(i + 5)} className="card-lift rounded-2xl border border-rose-200 bg-rose-50/70 p-3">
              <div className="flex flex-wrap items-center justify-between gap-2"><span className="font-semibold">{f.part_no} <span className="font-normal opacity-70">· {f.family}</span></span>
                <Badge tone={f.wait_days === 0 ? "bad" : "warn"}>{f.wait_days === 0 ? "order now" : `${f.wait_days} day(s) left`}</Badge></div>
              <p className="mt-1 text-xs">For {f.tail ? `${f.tail} (${f.aircraft_type}) · ` : ""}engine {f.engine} · supplier {f.supplier}</p><p className="mt-1">{f.why}</p></motion.li>))}</ul>}
          <Link href="/app/trigger-engine" className="justify-self-start text-sm font-semibold underline underline-offset-4">See all order timing</Link>
        </Panel>
        <TaskPanel />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Panel title="Coming up (next 7 days)" tone="sky" help="Order deadlines, deliveries due and parts your team asked for.">
          {d.upcoming.length === 0 ? <p>Nothing due in the next week.</p> : <ul className="grid gap-1.5">{d.upcoming.map((u, i) => (
            <li key={i} className="flex items-start gap-2.5 rounded-xl px-2 py-1.5 transition-colors hover:bg-sky-50"><span aria-hidden className={`mt-1.5 size-2.5 shrink-0 rounded-full ${KIND_DOT[u.kind] ?? "bg-slate-400"}`} /><span className="grow">{u.text}</span><span className="shrink-0 text-xs font-semibold text-[var(--muted)]">{inDays(u.in_days)}</span></li>))}</ul>}
        </Panel>
        <Panel title="Done today" tone="emerald" help="Everything your team finished on this simulated day.">
          {d.done_today.length === 0 ? <p>Nothing finished yet today. Decide an order or tick off a task to see it here.</p> : <ul className="grid gap-1.5"><AnimatePresence initial={false}>{d.done_today.map((x, i) => (
            <motion.li key={`${x.kind}-${i}-${x.text}`} layout={!reduce} initial={reduce ? false : { opacity: 0, x: -8 }} animate={{ opacity: 1, x: 0 }} className="flex items-start gap-2.5 rounded-xl px-2 py-1.5 transition-colors hover:bg-emerald-50"><span aria-hidden className="mt-0.5 grid size-5 shrink-0 place-items-center rounded-full bg-emerald-500 text-[0.7rem] text-white">✓</span>{x.text}</motion.li>))}</AnimatePresence></ul>}
        </Panel>
      </div>

      {d.attention.length > 0 && <section aria-label="What to look at"><h2 className="font-display mb-2 text-xl font-bold">What to look at next</h2>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{d.attention.map((a, i) => (
          <motion.div key={a.label} {...stagger(i + 8)}><Link href={a.href} className="block rounded-3xl focus-visible:outline-2"><GlassCard interactive className="scrim card-lift flex items-center gap-4">
            <span className="font-display grid size-12 shrink-0 place-items-center rounded-2xl bg-amber-100 text-2xl font-bold text-amber-900 tabular-nums">{a.count}</span><span><span className="block font-semibold">{a.label}</span><span className="block text-xs text-[var(--muted)]">{a.why}</span></span></GlassCard></Link></motion.div>))}</div></section>}
    </div>
  );
}

function TaskPanel() {
  const qc = useQueryClient(); const push = useToasts((s) => s.push); const err = useErr(); const reduce = useReducedMotion();
  const [title, setTitle] = useState(""); const [prio, setPrio] = useState("normal"); const [due, setDue] = useState("");
  const q = useQuery({ queryKey: ["tasks"], queryFn: () => api("/api/tasks", TasksSchema) });
  const refresh = () => { void qc.invalidateQueries({ queryKey: ["tasks"] }); void qc.invalidateQueries({ queryKey: ["overview"] }); };
  const add = useMutation({ mutationFn: () => api("/api/tasks", z0, j({ title, priority: prio, due_in_days: due === "" ? null : Number(due) })), onSuccess: () => { setTitle(""); setDue(""); push("Task added"); refresh(); }, onError: err });
  const toggle = useMutation({ mutationFn: (v: { id: number; done: boolean }) => api(`/api/tasks/${v.id}`, z0, j({ done: v.done }, "PATCH")), onSuccess: refresh, onError: err });
  const del = useMutation({ mutationFn: (id: number) => api(`/api/tasks/${id}`, z0, { method: "DELETE" }), onSuccess: refresh, onError: err });
  const day = q.data?.day ?? 0; const open = (q.data?.tasks ?? []).filter((t) => !t.done); const done = (q.data?.tasks ?? []).filter((t) => t.done).slice(0, 3);
  return (
    <Panel title="Task list" tone="violet" help="Your team's own to-do list. Add what needs doing and tick it off.">
      <RoleGate perm="tasks:write"><form className="grid gap-2 sm:grid-cols-[1fr_7rem_6rem_auto] sm:items-end" onSubmit={(e) => { e.preventDefault(); if (title.trim().length > 1) add.mutate(); }}>
        <Input label="New task" value={title} maxLength={120} onChange={(e) => setTitle(e.target.value)} placeholder="e.g. Call supplier about delayed brake discs" />
        <Select label="Priority" value={prio} onChange={(e) => setPrio(e.target.value)} options={[{ value: "high", label: "High" }, { value: "normal", label: "Normal" }, { value: "low", label: "Low" }]} />
        <Input label="Due in (days)" type="number" min={0} max={365} value={due} onChange={(e) => setDue(e.target.value)} />
        <Button type="submit" disabled={add.isPending || title.trim().length < 2}>Add</Button></form></RoleGate>
      {q.isLoading ? <Skeleton className="h-20" /> : <ul className="grid gap-1.5" aria-label="Open tasks"><AnimatePresence initial={false}>{[...open, ...done].map((t) => (
        <motion.li key={t.id} layout={!reduce} initial={reduce ? false : { opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={reduce ? undefined : { opacity: 0, x: 16 }} className="group flex items-center gap-2.5 rounded-xl px-2 py-1.5 transition-colors hover:bg-violet-50">
          <RoleGate perm="tasks:write" fallback={<span aria-hidden className="size-5" />}><motion.button type="button" aria-label={t.done ? `Mark "${t.title}" as not done` : `Mark "${t.title}" as done`} aria-pressed={!!t.done} whileTap={reduce ? undefined : { scale: 0.8 }} onClick={() => toggle.mutate({ id: t.id, done: !t.done })}
            className={`grid size-5 shrink-0 place-items-center rounded-md border text-[0.7rem] transition-colors ${t.done ? "border-emerald-500 bg-emerald-500 text-white" : "border-slate-400 bg-white hover:border-violet-500"}`}>{t.done ? "✓" : ""}</motion.button></RoleGate>
          <span className={`grow ${t.done ? "line-through opacity-60" : ""}`}>{t.title}</span>
          {!t.done && t.due_day != null && <span className={`shrink-0 text-xs font-semibold ${t.due_day < day ? "text-rose-700" : "text-[var(--muted)]"}`}>{t.due_day < day ? "overdue" : inDays(t.due_day - day)}</span>}
          {!t.done && <Badge tone={PRIORITY_TONE[t.priority]}>{t.priority}</Badge>}
          <RoleGate perm="tasks:write"><button type="button" aria-label={`Delete "${t.title}"`} onClick={() => del.mutate(t.id)} className="shrink-0 rounded-md px-1.5 text-slate-500 opacity-0 transition-opacity group-hover:opacity-100 hover:text-rose-700 focus-visible:opacity-100">✕</button></RoleGate></motion.li>))}</AnimatePresence>
        {q.data && open.length + done.length === 0 && <li>No tasks yet. Add the first one above.</li>}</ul>}
    </Panel>
  );
}
