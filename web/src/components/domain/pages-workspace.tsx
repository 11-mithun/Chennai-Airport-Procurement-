"use client";
import { motion, useReducedMotion } from "framer-motion";
import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { z } from "zod";
import { api } from "@/lib/api";
import { AirlineFleetSchema, CatalogSchema, OperatorSchema, RequestsSchema, UsersSchema } from "@/lib/schemas";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { DataTable } from "@/components/ui/data-table";
import { Input, Select } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs } from "@/components/ui/tabs";
import { useToasts } from "@/components/ui/toast";
import { RoleGate } from "./role-gate";
import { Panel, PRIORITY_TONE, j, money, useErr } from "./shared";

const ok = z.object({}).passthrough();
const CAT_COLOUR: Record<string, string> = { "Tyres & wheels": "bg-slate-200 text-slate-900", Brakes: "bg-rose-200 text-rose-950", "Turbine & blades": "bg-amber-200 text-amber-950", "Engine sensors": "bg-sky-200 text-sky-950",
  "Flight sensors & probes": "bg-cyan-200 text-cyan-950", Hydraulics: "bg-indigo-200 text-indigo-950", Avionics: "bg-violet-200 text-violet-950", "Landing gear": "bg-stone-300 text-stone-900", "Fuel system": "bg-orange-200 text-orange-950",
  "Electrical & lighting": "bg-yellow-200 text-yellow-950", "APU & air systems": "bg-teal-200 text-teal-950", "Cabin & safety": "bg-emerald-200 text-emerald-950" };
const STATUS_TONE = { open: "info", approved: "warn", ordered: "warn", received: "ok", rejected: "bad", cancelled: "neutral" } as const;
const ROLE_LABEL: Record<string, string> = { admin: "Administrator", procurement_manager: "Procurement manager", buyer: "Buyer", planner: "Planner", quality_lead: "Quality lead", auditor: "Auditor" };

/** Parts catalog: browse by category, edit stock, add your own parts and raise purchase requests. */
export function CatalogPage() {
  const qc = useQueryClient(); const push = useToasts((s) => s.push); const err = useErr(); const reduce = useReducedMotion();
  const [cat, setCat] = useState(""); const [q, setQ] = useState(""); const [reqItem, setReqItem] = useState(""); const formRef = useRef<HTMLDivElement>(null);
  const cq = useQuery({ queryKey: ["catalog"], queryFn: () => api("/api/catalog", CatalogSchema) });
  const all = cq.data?.items ?? []; const needle = q.trim().toLowerCase();
  const rows = all.filter((i) => (!cat || i.category === cat) && (!needle || `${i.name} ${i.part_no} ${i.supplier} ${i.aircraft_types}`.toLowerCase().includes(needle)));
  const refresh = () => { void qc.invalidateQueries({ queryKey: ["catalog"] }); void qc.invalidateQueries({ queryKey: ["requests"] }); void qc.invalidateQueries({ queryKey: ["overview"] }); };
  const patch = useMutation({ mutationFn: (v: { id: number; stock_qty?: number; min_qty?: number }) => api(`/api/catalog/${v.id}`, ok, j(v, "PATCH")), onSuccess: () => { push("Saved"); refresh(); }, onError: err });
  const del = useMutation({ mutationFn: (id: number) => api(`/api/catalog/${id}`, ok, { method: "DELETE" }), onSuccess: () => { push("Part removed"); refresh(); }, onError: err });
  const browse = (
    <div className="grid gap-4">
      <div className="flex flex-wrap gap-2" role="group" aria-label="Categories">
        <button type="button" aria-pressed={!cat} onClick={() => setCat("")} className={`rounded-full border px-3 py-1.5 text-sm font-medium transition-[background-color,transform] active:scale-95 ${!cat ? "border-[var(--ink)] bg-[var(--ink)] text-white" : "border-[var(--line)] bg-white hover:bg-black/5"}`}>All ({all.length})</button>
        {(cq.data?.categories ?? []).map((c) => (
          <motion.button key={c.name} type="button" aria-pressed={cat === c.name} whileHover={reduce ? undefined : { y: -2 }} whileTap={reduce ? undefined : { scale: 0.95 }} onClick={() => setCat(cat === c.name ? "" : c.name)}
            className={`rounded-full px-3 py-1.5 text-sm font-medium ring-1 ring-black/10 transition-shadow ${CAT_COLOUR[c.name] ?? "bg-slate-200"} ${cat === c.name ? "shadow-md ring-2 ring-[var(--ink)]" : ""}`}>{c.name} ({c.items}){c.low ? <span className="ml-1 font-semibold text-rose-800" title="Items below their minimum stock"> · {c.low} low</span> : null}</motion.button>))}
      </div>
      <Input label="Search by name, part number, supplier or aircraft" value={q} onChange={(e) => setQ(e.target.value)} placeholder="e.g. tyre, A320neo, Sahyadri" />
      {cq.isLoading ? <Skeleton className="h-40" /> : <DataTable rows={rows} rowKey={(i) => i.id} empty="No parts match. Clear the search or pick another category." cols={[
        { key: "n", header: "Part", cell: (i) => <span className="grid"><span className="font-medium">{i.name}</span><span className="font-mono text-xs opacity-60">{i.part_no}{i.source === "user" ? " · added by your team" : ""}</span></span>, sort: (i) => i.name },
        { key: "c", header: "Category", cell: (i) => <span className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold ${CAT_COLOUR[i.category] ?? "bg-slate-200"}`}>{i.category}</span>, sort: (i) => i.category },
        { key: "a", header: "Fits aircraft", cell: (i) => <span className="text-xs">{i.aircraft_types || "any"}</span> },
        { key: "s", header: "Supplier", cell: (i) => i.supplier, sort: (i) => i.supplier },
        { key: "p", header: "Price (USD)", cell: (i) => money(i.unit_price), sort: (i) => i.unit_price }, { key: "l", header: "Lead (days)", cell: (i) => i.lead_days, sort: (i) => i.lead_days },
        { key: "k", header: "In stock / minimum", cell: (i) => <span className="flex items-center gap-2 whitespace-nowrap"><StockBox value={i.stock_qty} disabled={patch.isPending} onSave={(n) => patch.mutate({ id: i.id, stock_qty: n })} label={`Stock of ${i.name}`} /><span className="opacity-60">/ {i.min_qty}</span>{i.low_stock ? <Badge tone="bad">low</Badge> : <Badge tone="ok">ok</Badge>}</span>, sort: (i) => i.stock_qty - i.min_qty },
        { key: "x", header: "Actions", cell: (i) => <span className="flex flex-wrap gap-1.5"><RoleGate perm="requests:write"><Button size="sm" variant="glass" onClick={() => { setReqItem(String(i.id)); formRef.current?.scrollIntoView?.({ behavior: reduce ? "auto" : "smooth", block: "center" }); }}>Request</Button></RoleGate>
          {i.source === "user" && <RoleGate perm="catalog:write"><Button size="sm" variant="ghost" aria-label={`Remove ${i.name}`} onClick={() => del.mutate(i.id)}>Remove</Button></RoleGate>}</span> }]} />}
      <div ref={formRef}><RequestForm items={all} initial={reqItem} onDone={refresh} /></div>
    </div>
  );
  return <Tabs tabs={[{ id: "browse", label: "Browse parts", content: browse }, { id: "requests", label: "Purchase requests", content: <RequestsPanel /> }, { id: "add", label: "Add your own part", content: <AddPartForm suppliers={cq.data?.suppliers ?? []} onDone={refresh} /> }]} />;
}

function StockBox({ value, onSave, disabled, label }: { value: number; onSave: (n: number) => void; disabled?: boolean; label: string }) {
  const [v, setV] = useState(String(value)); const [seen, setSeen] = useState(value);
  if (seen !== value) { setSeen(value); setV(String(value)); }
  const commit = () => { const n = Number(v); if (Number.isInteger(n) && n >= 0 && n !== value) onSave(n); else setV(String(value)); };
  return <RoleGate perm="catalog:write" fallback={<span className="font-semibold tabular-nums">{value}</span>}><input aria-label={label} type="number" min={0} disabled={disabled} value={v} onChange={(e) => setV(e.target.value)} onBlur={commit} onKeyDown={(e) => { if (e.key === "Enter") (e.target as HTMLInputElement).blur(); }}
    className="h-8 w-16 rounded-lg border border-black/15 bg-white/80 px-2 text-sm tabular-nums transition-shadow outline-none focus-visible:ring-2 focus-visible:ring-[var(--a2)]" /></RoleGate>;
}

function RequestForm({ items, initial, onDone }: { items: { id: number; name: string; part_no: string }[]; initial: string; onDone: () => void }) {
  const push = useToasts((s) => s.push); const err = useErr();
  const [item, setItem] = useState(""); const [qty, setQty] = useState("1"); const [need, setNeed] = useState("14"); const [prio, setPrio] = useState("normal"); const [note, setNote] = useState(""); const [seen, setSeen] = useState("");
  if (initial && initial !== seen) { setSeen(initial); setItem(initial); }
  const cur = items.some((i) => String(i.id) === item) ? item : String(items[0]?.id ?? "");
  const m = useMutation({ mutationFn: () => api("/api/requests", ok, j({ item_id: Number(cur), qty: Number(qty), needed_in_days: need === "" ? null : Number(need), priority: prio, note })), onSuccess: () => { push("Request sent for approval"); setNote(""); onDone(); }, onError: err });
  return (
    <RoleGate perm="requests:write"><Panel title="Request a part" tone="amber" help="Tell your manager what you need. They can approve it, mark it ordered, and mark it received, which adds it to stock.">
      <form className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4" onSubmit={(e) => { e.preventDefault(); m.mutate(); }}>
        <div className="sm:col-span-2"><Select label="Part" value={cur} onChange={(e) => setItem(e.target.value)} options={items.map((i) => ({ value: String(i.id), label: `${i.name} (${i.part_no})` }))} /></div>
        <Input label="Quantity" type="number" min={1} value={qty} onChange={(e) => setQty(e.target.value)} /><Input label="Needed within (days)" type="number" min={0} max={730} value={need} onChange={(e) => setNeed(e.target.value)} />
        <Select label="Priority" value={prio} onChange={(e) => setPrio(e.target.value)} options={[{ value: "high", label: "High" }, { value: "normal", label: "Normal" }, { value: "low", label: "Low" }]} />
        <div className="sm:col-span-2"><Input label="Note (optional)" value={note} maxLength={300} onChange={(e) => setNote(e.target.value)} placeholder="Why is it needed? Which aircraft?" /></div>
        <div className="flex items-end"><Button type="submit" disabled={m.isPending || !items.length}>Send request</Button></div>
      </form></Panel></RoleGate>
  );
}

function RequestsPanel() {
  const qc = useQueryClient(); const push = useToasts((s) => s.push); const err = useErr();
  const q = useQuery({ queryKey: ["requests"], queryFn: () => api("/api/requests", RequestsSchema) }); const day = q.data?.day ?? 0;
  const act = useMutation({ mutationFn: (v: { id: number; action: string }) => api(`/api/requests/${v.id}`, ok, j({ action: v.action }, "PATCH")), onSuccess: () => { push("Request updated"); void qc.invalidateQueries({ queryKey: ["requests"] }); void qc.invalidateQueries({ queryKey: ["catalog"] }); void qc.invalidateQueries({ queryKey: ["overview"] }); }, onError: err });
  const btn = (id: number, action: string, label: string, variant: "solid" | "glass" | "ghost" = "glass") => <Button key={action} size="sm" variant={variant} disabled={act.isPending} onClick={() => act.mutate({ id, action })}>{label}</Button>;
  return (
    <Panel title="Purchase requests" tone="violet" help="Everything your team has asked for. Managers approve, order and receive; the person who asked can cancel.">
      {q.isLoading ? <Skeleton className="h-24" /> : <DataTable rows={q.data?.requests ?? []} rowKey={(r) => r.id} empty="No requests yet. Use Request on a part to start one." cols={[
        { key: "n", header: "Part", cell: (r) => <span className="grid"><span className="font-medium">{r.name}</span><span className="font-mono text-xs opacity-60">{r.part_no} · {r.supplier}</span></span> },
        { key: "q", header: "Qty", cell: (r) => r.qty, sort: (r) => r.qty }, { key: "d", header: "Needed", cell: (r) => (r.needed_by_day == null ? "any time" : r.needed_by_day < day ? "overdue" : r.needed_by_day === day ? "today" : `in ${r.needed_by_day - day} days`) },
        { key: "p", header: "Priority", cell: (r) => <Badge tone={PRIORITY_TONE[r.priority]}>{r.priority}</Badge> }, { key: "s", header: "Status", cell: (r) => <Badge tone={STATUS_TONE[r.status]}>{r.status}</Badge>, sort: (r) => r.status },
        { key: "u", header: "Asked by", cell: (r) => r.requested_by },
        { key: "a", header: "Next step", cell: (r) => <span className="flex flex-wrap gap-1.5">
          {r.status === "open" && <RoleGate perm="orders:decide"><>{btn(r.id, "approve", "Approve", "solid")}{btn(r.id, "reject", "Reject")}</></RoleGate>}
          {r.status === "approved" && <RoleGate perm="orders:decide">{btn(r.id, "ordered", "Mark ordered", "solid")}</RoleGate>}
          {r.status === "ordered" && <RoleGate perm="orders:decide">{btn(r.id, "received", "Mark received", "solid")}</RoleGate>}
          {(r.status === "open" || r.status === "approved") && <RoleGate perm="requests:write">{btn(r.id, "cancel", "Cancel", "ghost")}</RoleGate>}</span> }]} />}
    </Panel>
  );
}

function AddPartForm({ suppliers, onDone }: { suppliers: string[]; onDone: () => void }) {
  const push = useToasts((s) => s.push); const err = useErr();
  const blank = { name: "", part_no: "", category: "Cabin & safety", aircraft_types: "", supplier: "", unit_price: "", lead_days: "14", stock_qty: "0", min_qty: "0" }; const [f, setF] = useState(blank);
  const set = (k: keyof typeof blank) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  const m = useMutation({ mutationFn: () => api("/api/catalog", ok, j({ ...f, unit_price: Number(f.unit_price), lead_days: Number(f.lead_days), stock_qty: Number(f.stock_qty), min_qty: Number(f.min_qty) })), onSuccess: () => { push("Part added to the catalog"); setF(blank); onDone(); }, onError: err });
  const cats = Object.keys(CAT_COLOUR);
  return (
    <RoleGate perm="catalog:write" fallback={<p className="glass scrim rounded-2xl p-4">Your role can browse the catalog but not add parts. Ask a buyer, planner or manager.</p>}>
      <Panel title="Add your own part" tone="emerald" help="Add a part your airline uses that is not in the list. It appears in the catalog straight away and can be requested like any other.">
        <form className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3" onSubmit={(e) => { e.preventDefault(); m.mutate(); }}>
          <Input label="Part name" required value={f.name} maxLength={80} onChange={set("name")} placeholder="e.g. Main wheel tyre" /><Input label="Part number" required value={f.part_no} maxLength={30} onChange={set("part_no")} placeholder="e.g. TW-2040" />
          <Select label="Category" value={f.category} onChange={set("category")} options={cats.map((c) => ({ value: c, label: c }))} />
          <Input label="Fits aircraft (comma separated)" value={f.aircraft_types} maxLength={160} onChange={set("aircraft_types")} placeholder="A320neo, ATR 72-600" />
          <div className="grid gap-1"><Input label="Supplier" required list="supplier-list" value={f.supplier} maxLength={80} onChange={set("supplier")} /><datalist id="supplier-list">{suppliers.map((s) => <option key={s} value={s} />)}</datalist></div>
          <Input label="Price (USD)" required type="number" min={0} step="0.01" value={f.unit_price} onChange={set("unit_price")} /><Input label="Lead time (days)" type="number" min={0} max={730} value={f.lead_days} onChange={set("lead_days")} />
          <Input label="In stock now" type="number" min={0} value={f.stock_qty} onChange={set("stock_qty")} /><Input label="Minimum to keep" type="number" min={0} value={f.min_qty} onChange={set("min_qty")} />
          <div className="flex items-end"><Button type="submit" disabled={m.isPending || !f.name || !f.part_no || !f.supplier || f.unit_price === ""}>Add part</Button></div>
        </form></Panel>
    </RoleGate>
  );
}

/** Airline & team: who the app is for (airline, aircraft types, tails) and who can sign in. */
export function SettingsPage() {
  const airline = <AirlineTab />; const team = <TeamTab />;
  return <Tabs tabs={[{ id: "airline", label: "Airline & fleet", content: airline }, { id: "team", label: "Team accounts", content: team }]} />;
}

function AirlineTab() {
  const qc = useQueryClient(); const push = useToasts((s) => s.push); const err = useErr();
  const op = useQuery({ queryKey: ["operator"], queryFn: () => api("/api/operator", OperatorSchema) }); const fl = useQuery({ queryKey: ["airline-fleet"], queryFn: () => api("/api/airline/fleet", AirlineFleetSchema) });
  const [draft, setDraft] = useState<Record<string, string> | null>(null); const [counts, setCounts] = useState<Record<string, string> | null>(null);
  const prof = draft ?? op.data?.operator ?? { airline: "", iata: "", icao: "", base: "", reg_prefix: "" };
  const cnt = counts ?? Object.fromEntries((op.data?.aircraft_types ?? []).map((t) => [t.code, String(op.data?.fleet_types[t.code] ?? 0)]));
  const done = () => { setDraft(null); setCounts(null); void qc.invalidateQueries({ queryKey: ["operator"] }); void qc.invalidateQueries({ queryKey: ["airline-fleet"] }); void qc.invalidateQueries({ queryKey: ["overview"] }); };
  const saveProfile = useMutation({ mutationFn: () => api("/api/operator", ok, j(prof, "PUT")), onSuccess: () => { push("Airline saved"); done(); }, onError: err });
  const saveFleet = useMutation({ mutationFn: () => api("/api/airline/fleet-types", ok, j({ fleet_types: Object.fromEntries(Object.entries(cnt).map(([k, v]) => [k, Number(v) || 0])) }, "PUT")), onSuccess: () => { push("Fleet saved"); done(); }, onError: err });
  if (!op.data) return <Skeleton className="h-48" />;
  const tot = Object.values(cnt).reduce((a, v) => a + (Number(v) || 0), 0);
  return (
    <div className="grid gap-4">
      <Panel title="Your airline" tone="sky" help={op.data.note}>
        <form className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5" onSubmit={(e) => { e.preventDefault(); saveProfile.mutate(); }}>
          <div className="lg:col-span-2"><Input label="Airline name" list="airlines" value={prof.airline} maxLength={60} onChange={(e) => setDraft({ ...prof, airline: e.target.value })} /><datalist id="airlines">{op.data.airline_suggestions.map((a) => <option key={a} value={a} />)}</datalist></div>
          <Input label="IATA code" value={prof.iata} maxLength={3} onChange={(e) => setDraft({ ...prof, iata: e.target.value })} /><Input label="ICAO code" value={prof.icao} maxLength={4} onChange={(e) => setDraft({ ...prof, icao: e.target.value })} />
          <Input label="Base airport" value={prof.base} maxLength={4} onChange={(e) => setDraft({ ...prof, base: e.target.value })} />
          <Input label="Registration prefix (new aircraft)" value={prof.reg_prefix} maxLength={4} onChange={(e) => setDraft({ ...prof, reg_prefix: e.target.value })} />
          <RoleGate perm="settings:write" fallback={<p className="text-xs sm:col-span-2">Only a manager or planner can change the airline.</p>}><div className="flex items-end"><Button type="submit" disabled={saveProfile.isPending}>Save airline</Button></div></RoleGate>
        </form></Panel>
      <Panel title="Fleet by aircraft type" tone="amber" help="How many aircraft of each type you fly. Engines in the data are fitted to these aircraft, two per aircraft.">
        <DataTable rows={op.data.aircraft_types} rowKey={(t) => t.code} cols={[{ key: "c", header: "Aircraft type", cell: (t) => <span className="font-medium">{t.maker} {t.code}</span>, sort: (t) => t.code }, { key: "e", header: "Typical engines", cell: (t) => t.engine }, { key: "r", header: "Role", cell: (t) => t.role },
          { key: "n", header: "How many you fly", cell: (t) => <RoleGate perm="settings:write" fallback={cnt[t.code]}><input aria-label={`Number of ${t.code}`} type="number" min={0} max={200} value={cnt[t.code]} onChange={(e) => setCounts({ ...cnt, [t.code]: e.target.value })} className="h-8 w-20 rounded-lg border border-black/15 bg-white/80 px-2 text-sm tabular-nums outline-none focus-visible:ring-2 focus-visible:ring-[var(--a2)]" /></RoleGate> }]} />
        <RoleGate perm="settings:write"><div className="flex items-center gap-3"><Button disabled={saveFleet.isPending || tot === 0} onClick={() => saveFleet.mutate()}>Save fleet</Button><span className="text-xs opacity-75">{tot} aircraft in total</span></div></RoleGate></Panel>
      <Panel title="Aircraft and the engines fitted" tone="emerald" help="Registration, type and the engine serial numbers the app is tracking.">
        {!fl.data ? <Skeleton className="h-24" /> : <DataTable rows={fl.data.aircraft} rowKey={(a) => a.id} empty="No aircraft yet." cols={[{ key: "t", header: "Registration", cell: (a) => <span className="font-mono">{a.tail}</span>, sort: (a) => a.tail }, { key: "y", header: "Type", cell: (a) => a.type_code, sort: (a) => a.type_code }, { key: "e", header: "Engines tracked", cell: (a) => (a.engines.length ? a.engines.map((e) => `${e.serial} (position ${e.position})`).join(", ") : "none yet") }]} />}
      </Panel>
    </div>
  );
}

function TeamTab() {
  const qc = useQueryClient(); const push = useToasts((s) => s.push); const err = useErr();
  const [nu, setNu] = useState({ username: "", role: "buyer", password: "" }); const [pw, setPw] = useState<Record<number, string>>({});
  const q = useQuery({ queryKey: ["users"], queryFn: () => api("/api/users", UsersSchema) });
  const refresh = () => void qc.invalidateQueries({ queryKey: ["users"] });
  const create = useMutation({ mutationFn: () => api("/api/users", ok, j(nu)), onSuccess: () => { push("Account created"); setNu({ username: "", role: "buyer", password: "" }); refresh(); }, onError: err });
  const upd = useMutation({ mutationFn: (v: { id: number; body: Record<string, unknown> }) => api(`/api/users/${v.id}`, ok, j(v.body, "PATCH")), onSuccess: () => { push("Account updated"); refresh(); }, onError: err });
  const roles = Object.entries(ROLE_LABEL).map(([value, label]) => ({ value, label }));
  return (
    <RoleGate perm="users:write" fallback={<p className="glass scrim rounded-2xl p-4">Only an administrator can manage accounts.</p>}>
      <div className="grid gap-4">
        <Panel title="Add a team member" tone="emerald" help="Passwords need 12 or more characters. Pick the role that matches the job: it decides what that person can change.">
          <form className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4" onSubmit={(e) => { e.preventDefault(); create.mutate(); }}>
            <Input label="Username" required minLength={3} autoComplete="off" value={nu.username} onChange={(e) => setNu({ ...nu, username: e.target.value })} /><Select label="Role" value={nu.role} onChange={(e) => setNu({ ...nu, role: e.target.value })} options={roles} />
            <Input label="Password (12+ characters)" type="password" required minLength={12} autoComplete="new-password" value={nu.password} onChange={(e) => setNu({ ...nu, password: e.target.value })} />
            <div className="flex items-end"><Button type="submit" disabled={create.isPending || nu.username.length < 3 || nu.password.length < 12}>Create account</Button></div></form></Panel>
        <Panel title="Accounts" tone="violet" help="Turn an account off to stop it signing in, change its role, or set a new password. You cannot turn off your own account.">
          {!q.data ? <Skeleton className="h-24" /> : <DataTable rows={q.data} rowKey={(u) => u.id} cols={[{ key: "u", header: "Username", cell: (u) => <span className="font-medium">{u.username}</span>, sort: (u) => u.username },
            { key: "r", header: "Role", cell: (u) => <select aria-label={`Role of ${u.username}`} value={u.role} onChange={(e) => upd.mutate({ id: u.id, body: { role: e.target.value } })} className="h-8 rounded-lg border border-black/15 bg-white/80 px-2 text-sm">{roles.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}</select> },
            { key: "a", header: "Status", cell: (u) => <Button size="sm" variant={u.active ? "glass" : "solid"} onClick={() => upd.mutate({ id: u.id, body: { active: !u.active } })}>{u.active ? "Active · turn off" : "Off · turn on"}</Button> },
            { key: "p", header: "New password", cell: (u) => <span className="flex gap-1.5"><input aria-label={`New password for ${u.username}`} type="password" autoComplete="new-password" value={pw[u.id] ?? ""} onChange={(e) => setPw({ ...pw, [u.id]: e.target.value })} className="h-8 w-40 rounded-lg border border-black/15 bg-white/80 px-2 text-sm" placeholder="12+ characters" />
              <Button size="sm" variant="glass" disabled={(pw[u.id] ?? "").length < 12 || upd.isPending} onClick={() => { upd.mutate({ id: u.id, body: { password: pw[u.id] } }); setPw({ ...pw, [u.id]: "" }); }}>Set</Button></span> }]} />}
        </Panel>
      </div>
    </RoleGate>
  );
}
