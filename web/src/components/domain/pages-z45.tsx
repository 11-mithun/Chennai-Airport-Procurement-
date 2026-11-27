"use client";
import { PartSelect, PoSelect, SupplierSelect } from "./selects";
import { modelLabel } from "./model-names";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { z } from "zod";
import { api, ApiError } from "@/lib/api";
import { AskSchema, BriefSchema, CertSchema, CommoditiesSchema, CustomsSchema, DriftSchema, ExplainSchema, LedgerSchema, ModelsSchema, ModeSchema, OverpaySchema, PortsSchema, RankSchema, RfqParseSchema, ShouldCostSchema, TraceSchema, WinSchema } from "@/lib/schemas";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { DataTable } from "@/components/ui/data-table";
import { GlassCard } from "@/components/ui/glass-card";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs } from "@/components/ui/tabs";
import { useToasts } from "@/components/ui/toast";
import { RoleGate } from "./role-gate";
import { Sparkline } from "./sparkline";

const pct = (x: number, d = 0) => `${(x * 100).toFixed(d)}%`;
const money = (x: number) => x.toLocaleString("en-IN", { maximumFractionDigits: 0 });
const j = (body: unknown) => ({ method: "POST", body: JSON.stringify(body) });
const useErr = () => { const push = useToasts((s) => s.push); return (e: unknown) => push(e instanceof ApiError ? e.message : "request failed", "bad"); };
const Note = ({ children }: { children: React.ReactNode }) => <GlassCard className="scrim text-sm" role="status">{children}</GlassCard>;
const Field = ({ label, value, onChange, type = "text" }: { label: string; value: string; onChange: (v: string) => void; type?: string }) =>
  <label className="grid gap-1 text-sm font-semibold">{label}<input className="glass scrim rounded-xl p-2 font-normal w-full min-w-0" type={type} value={value} onChange={(e) => onChange(e.target.value)} /></label>;
const Fan = ({ f, unit = "" }: { f: { p10: number; p50: number; p90: number } | null; unit?: string }) => f ? <span>{f.p50.toFixed(1)}{unit} <span className="opacity-70">({f.p10.toFixed(1)} to {f.p90.toFixed(1)})</span></span> : <span className="opacity-60">no forecast</span>;
const skill = (m: Record<string, unknown>) => typeof m.skill_vs_rw === "number" ? (m.informative ? `beats simply assuming prices stay put by ${pct(m.skill_vs_rw)}` : `does NOT beat simply assuming prices stay put (${pct(m.skill_vs_rw, 1)}): the range below is a wide guide, not a prediction`) : "no held-out score";

export function PricePage() {
  const err = useErr(); const [part, setPart] = useState("1"); const [qty, setQty] = useState("1"); const [price, setPrice] = useState("");
  const com = useQuery({ queryKey: ["commodities"], queryFn: () => api("/api/price/commodities", CommoditiesSchema) });
  const ov = useQuery({ queryKey: ["overpay"], queryFn: () => api("/api/price/overpay", OverpaySchema) });
  const sc = useMutation({ mutationFn: () => api("/api/price/should-cost", ShouldCostSchema, j({ part_id: Number(part), qty: Number(qty), unit_price: price ? Number(price) : undefined })), onError: err });
  const forecast = !com.data ? <Skeleton className="h-48" /> : <div className="grid gap-3"><Note>The commodity forecaster {skill(com.data.meta)}.</Note>
    <DataTable rows={com.data.commodities} rowKey={(c) => c.commodity} cols={[{ key: "n", header: "Commodity", cell: (c) => c.commodity }, { key: "h", header: "Last 90 days", cell: (c) => <Sparkline values={c.history} label={`${c.commodity} price`} w={120} h={28} /> },
      { key: "l", header: "Last", cell: (c) => c.last.toFixed(1), sort: (c) => c.last }, { key: "c", header: "30-day change", cell: (c) => pct(c.change_30d, 1), sort: (c) => c.change_30d }, { key: "f", header: "In 14 days (low to high)", cell: (c) => <Fan f={c.forecast_14d} /> }]} /></div>;
  const should = <div className="grid gap-3 sm:max-w-md"><PartSelect label="Part" value={part} onChange={setPart} /><Field label="Quantity" value={qty} onChange={setQty} type="number" /><Field label="Offered unit price (optional)" value={price} onChange={setPrice} type="number" />
    <Button className="justify-self-start" disabled={sc.isPending} onClick={() => sc.mutate()}>Estimate should-cost</Button>
    {sc.data && <GlassCard className="scrim grid gap-1 text-sm"><p>{sc.data.part_no}: should-cost {money(sc.data.should_cost.p50)} (80% band {money(sc.data.should_cost.p10)} to {money(sc.data.should_cost.p90)}).</p>
      {sc.data.offer && <p>Offer is {sc.data.offer.ratio_to_should_cost.toFixed(2)}x the estimate: {sc.data.offer.overpaying ? <Badge tone="bad">above the {sc.data.offer.flag_threshold_ratio.toFixed(2)}x flag line</Badge> : <Badge tone="ok">within normal range</Badge>}</p>}</GlassCard>}</div>;
  const over = !ov.data ? <Skeleton className="h-48" /> : <div className="grid gap-3"><Note>{ov.data.meta.note} Checked {ov.data.meta.n_checked} POs, flagged {ov.data.meta.n_flagged}.</Note>
    <DataTable rows={ov.data.pos} rowKey={(p) => p.po_id} empty="Nothing flagged" cols={[{ key: "p", header: "PO", cell: (p) => p.po_id }, { key: "s", header: "Supplier", cell: (p) => p.supplier }, { key: "n", header: "Part", cell: (p) => p.part_no },
      { key: "u", header: "Paid", cell: (p) => money(p.unit_price) }, { key: "c", header: "Should-cost", cell: (p) => money(p.should_cost) }, { key: "e", header: "Excess", cell: (p) => <Badge tone="warn">{pct(p.excess_pct)}</Badge>, sort: (p) => p.excess_pct }]} /></div>;
  return <Tabs tabs={[{ id: "f", label: "Raw-material prices", content: forecast }, { id: "s", label: "What it should cost", content: should }, { id: "o", label: "Overpayment check", content: over }]} />;
}

export function TenderPage() {
  const err = useErr(); const [text, setText] = useState(""); const [part, setPart] = useState("1"); const [offer, setOffer] = useState("1000"); const [nb, setNb] = useState("4"); const [need, setNeed] = useState("30");
  const [quotes, setQuotes] = useState([{ s: "1", p: "1000", l: "20" }, { s: "2", p: "1050", l: "15" }]);
  const parse = useMutation({ mutationFn: () => api("/api/rfq/parse", RfqParseSchema, j({ text })), onError: err });
  const win = useMutation({ mutationFn: () => api("/api/rfq/win", WinSchema, j({ part_id: Number(part), offer_price: Number(offer), n_bidders: Number(nb) })), onError: err });
  const rank = useMutation({ mutationFn: () => api("/api/rfq/rank", RankSchema, j({ part_id: Number(part), need_in_days: Number(need), quotes: quotes.map((q) => ({ supplier_id: Number(q.s), price: Number(q.p), lead_days: Number(q.l) })) })), onError: err });
  const parser = <div className="grid gap-3"><label className="grid gap-1 text-sm font-semibold">Paste a quote-request email or line<textarea className="glass scrim min-h-24 rounded-xl p-3 font-normal" value={text} maxLength={1500} onChange={(e) => setText(e.target.value)} /></label>
    <Button className="justify-self-start" disabled={text.trim().length < 8 || parse.isPending} onClick={() => parse.mutate()}>Extract fields</Button>
    {parse.data && <DataTable rows={parse.data.entities} rowKey={(e) => `${e.type}-${e.text}`} empty="Nothing recognised" cols={[{ key: "t", header: "Field", cell: (e) => <Badge tone="info">{e.type}</Badge> }, { key: "x", header: "Text", cell: (e) => e.text }, { key: "p", header: "Matched part", cell: (e) => e.part_id ?? "—" }]} />}
    <p className="text-xs opacity-75">Tagger trained on generated quote-request templates; it is weaker on wording it has not seen.</p></div>;
  const winTab = <div className="grid gap-3 sm:max-w-md"><PartSelect label="Part" value={part} onChange={setPart} /><Field label="Our offer price" value={offer} onChange={setOffer} type="number" /><Field label="Number of bidders" value={nb} onChange={setNb} type="number" />
    <Button className="justify-self-start" disabled={win.isPending} onClick={() => win.mutate()}>Estimate win chance</Button>
    {win.data && <GlassCard className="scrim text-sm"><p>Win probability <b>{pct(win.data.win_probability)}</b> at {win.data.ratio_to_should_cost.toFixed(2)}x should-cost. Likely clearing price {money(win.data.award_price.p50)} (80% band {money(win.data.award_price.p10)} to {money(win.data.award_price.p90)}).</p><p className="mt-1 text-xs opacity-75">Trained on generated tenders: it reflects the simulator, not real markets.</p></GlassCard>}</div>;
  const ranker = <div className="grid gap-3"><div className="grid gap-2 sm:grid-cols-3"><PartSelect label="Part" value={part} onChange={setPart} /><Field label="Needed within (days)" value={need} onChange={setNeed} type="number" /></div>
    {quotes.map((q, i) => <div key={i} className="grid grid-cols-3 gap-2"><Field label={`Quote ${i + 1}: supplier id`} value={q.s} onChange={(v) => setQuotes(quotes.map((x, k) => k === i ? { ...x, s: v } : x))} type="number" /><Field label="Price" value={q.p} onChange={(v) => setQuotes(quotes.map((x, k) => k === i ? { ...x, p: v } : x))} type="number" /><Field label="Lead days" value={q.l} onChange={(v) => setQuotes(quotes.map((x, k) => k === i ? { ...x, l: v } : x))} type="number" /></div>)}
    <div className="flex flex-wrap gap-2"><Button disabled={quotes.length >= 8} onClick={() => setQuotes([...quotes, { s: "3", p: "1000", l: "20" }])}>Add quote</Button><Button disabled={rank.isPending} onClick={() => rank.mutate()}>Rank quotes</Button></div>
    {rank.data && <><Note>Primary rank = expected cost under the learned lead-time distribution. The second ranking column is an alternative learned from past buying behaviour: {rank.data.meta.alt_informative ? `it picked better suppliers than ranking by price alone, by ${(rank.data.meta.alt_lift_vs_price_only ?? 0).toFixed(2)} points on a ranking-quality score (top 3 picks).` : "it did NOT beat price-only ranking on held-out parts, so treat it as a second opinion only."}</Note>
      <DataTable rows={rank.data.ranking} rowKey={(r) => r.supplier_id} cols={[{ key: "r", header: "Rank", cell: (r) => r.rank }, { key: "c", header: "Supplier", cell: (r) => r.code }, { key: "p", header: "Price", cell: (r) => money(r.price) }, { key: "q", header: "Quoted lead", cell: (r) => `${r.lead_days_quoted}d` },
        { key: "l", header: "Learned P50 / P90", cell: (r) => `${r.p50_lead.toFixed(0)} / ${r.p90_lead.toFixed(0)}d` }, { key: "e", header: "Expected cost", cell: (r) => money(r.expected_cost) }, { key: "a", header: "Alt rank", cell: (r) => r.alt_rank ?? "—" }]} /></>}</div>;
  return <RoleGate perm="rfq:write" fallback={<Note>Tender tools are for buyers and procurement managers.</Note>}><Tabs tabs={[{ id: "p", label: "Read a quote request", content: parser }, { id: "w", label: "Price to win", content: winTab }, { id: "r", label: "Compare quotes", content: ranker }]} /></RoleGate>;
}

export function LogisticsPage() {
  const err = useErr(); const [sid, setSid] = useState("1"); const [pid, setPid] = useState("1"); const [need, setNeed] = useState("25"); const [carbon, setCarbon] = useState("0");
  const ports = useQuery({ queryKey: ["ports"], queryFn: () => api("/api/logistics/ports", PortsSchema) }); const cu = useQuery({ queryKey: ["customs"], queryFn: () => api("/api/logistics/customs", CustomsSchema) });
  const mode = useMutation({ mutationFn: () => api("/api/logistics/mode", ModeSchema, j({ supplier_id: Number(sid), part_id: Number(pid), need_in_days: Number(need), carbon_price: Number(carbon) })), onError: err });
  const portTab = !ports.data ? <Skeleton className="h-48" /> : <div className="grid gap-3"><Note>Queue forecast {skill(ports.data.meta)}.</Note><DataTable rows={ports.data.ports} rowKey={(p) => p.port} cols={[{ key: "n", header: "Gateway", cell: (p) => p.port }, { key: "h", header: "Last 60 days", cell: (p) => <Sparkline values={p.history} label={`${p.port} queue`} w={120} h={28} /> },
    { key: "a", header: "Now / 30-day avg (days)", cell: (p) => `${p.now.toFixed(1)} / ${p.avg_30d.toFixed(1)}` }, { key: "f", header: "In 7 days (low to high)", cell: (p) => <Fan f={p.forecast_7d} unit="d" /> }]} /></div>;
  const customs = !cu.data ? <Skeleton className="h-32" /> : <div className="grid gap-3"><Note>{cu.data.meta.informative ? `Mode explains customs delays better than the global rate (better than the average rate by ${pct(Number(cu.data.meta.skill), 1)}).` : "Mode does NOT explain customs delays better than the global rate on later receipts."}</Note>
    <DataTable rows={Object.entries(cu.data.modes).map(([m, v]) => ({ m, ...v }))} rowKey={(r) => r.m} empty="No customs data" cols={[{ key: "m", header: "Mode", cell: (r) => r.m }, { key: "p", header: "Chance of customs delay", cell: (r) => pct(r.p_customs_delay, 1), sort: (r) => r.p_customs_delay }, { key: "e", header: "Events", cell: (r) => r.events }, { key: "x", header: "Extra days: typical / bad case (1 in 10)", cell: (r) => `${r.median_extra_days.toFixed(1)} / ${r.p90_extra_days.toFixed(1)}` }]} /></div>;
  const reco = <div className="grid gap-3 sm:max-w-md"><SupplierSelect label="Supplier" value={sid} onChange={setSid} /><PartSelect label="Part" value={pid} onChange={setPid} /><Field label="Needed within (days)" value={need} onChange={setNeed} type="number" /><Field label="Carbon price per kg CO2e (0 = ignore)" value={carbon} onChange={setCarbon} type="number" />
    <RoleGate perm="shipments:write" fallback={<p className="text-sm">Mode advice needs the shipments permission.</p>}><Button className="justify-self-start" disabled={mode.isPending} onClick={() => mode.mutate()}>Recommend mode</Button></RoleGate>
    {mode.data && <><Note>Recommended: <b>{mode.data.recommended}</b>. Lead times are learned; freight uses an editable rate card assumption, not learned data.</Note><DataTable rows={mode.data.modes} rowKey={(m) => m.mode} cols={[{ key: "m", header: "Mode", cell: (m) => m.mode }, { key: "l", header: "Lead P10 / P50 / P90", cell: (m) => `${m.p10.toFixed(0)} / ${m.p50.toFixed(0)} / ${m.p90.toFixed(0)}d` }, { key: "p", header: "P(late)", cell: (m) => pct(m.p_late), sort: (m) => m.p_late }, { key: "f", header: "Freight", cell: (m) => money(m.freight) }, { key: "k", header: "kg CO2e", cell: (m) => m.carbon_kg.toFixed(1), sort: (m) => m.carbon_kg }, { key: "e", header: "Expected cost", cell: (m) => money(m.expected_cost), sort: (m) => m.expected_cost }]} /></>}</div>;
  return <Tabs tabs={[{ id: "p", label: "Port Congestion", content: portTab }, { id: "c", label: "Customs Time", content: customs }, { id: "m", label: "Best shipping method", content: reco }]} />;
}

export function CompliancePage() {
  const err = useErr(); const qc = useQueryClient(); const [po, setPo] = useState("1"); const [file, setFile] = useState<File | null>(null); const [tr, setTr] = useState("1");
  const chk = useMutation({ mutationFn: () => { const f = new FormData(); f.append("po_id", po); f.append("file", file as File); return api("/api/compliance/check", CertSchema, { method: "POST", body: f }); }, onSuccess: () => qc.invalidateQueries({ queryKey: ["certs"] }), onError: err });
  const hist = useQuery({ queryKey: ["certs"], queryFn: () => api("/api/compliance/checks", z.array(z.object({ id: z.number(), day: z.number(), actor: z.string(), po_id: z.number(), suspect_score: z.number(), verdict: z.string() }))) });
  const trace = useQuery({ queryKey: ["trace", tr], queryFn: () => api(`/api/compliance/trace/${tr}`, TraceSchema), enabled: Number(tr) > 0, retry: false });
  const tone = (v: string) => (v === "ok" ? "ok" : v === "review" ? "warn" : "bad") as "ok" | "warn" | "bad";
  const ocr = <div className="grid gap-3 sm:max-w-lg"><PoSelect label="Purchase order" value={po} onChange={setPo} />
    <label className="grid gap-1 text-sm font-semibold">Certificate image (PNG or JPEG, max 2 MB)<input type="file" accept="image/png,image/jpeg" onChange={(e) => setFile(e.target.files?.[0] ?? null)} /></label>
    <RoleGate perm="compliance:write" fallback={<p className="text-sm">Certificate checks are for quality leads.</p>}><Button className="justify-self-start" disabled={!file || chk.isPending} onClick={() => chk.mutate()}>Read and check</Button></RoleGate>
    {chk.data && <GlassCard className="scrim grid gap-1 text-sm"><p>Verdict <Badge tone={tone(chk.data.verdict)}>{chk.data.verdict}</Badge> (suspect score {chk.data.suspect_score.toFixed(2)}). Expected P/N {chk.data.expected.pn}, supplier {chk.data.expected.mfr}.</p><pre className="overflow-x-auto text-xs" aria-label="Text read from the certificate">{chk.data.lines.join("\n")}</pre>
      <p className="text-xs opacity-75">OCR is trained on rendered synthetic certificates; real scans may read poorly, so a person must confirm every verdict.</p></GlassCard>}</div>;
  const suspect = <DataTable rows={hist.data ?? []} rowKey={(h) => h.id} empty="No certificates checked yet" cols={[{ key: "i", header: "PO", cell: (h) => h.po_id }, { key: "d", header: "Day", cell: (h) => h.day }, { key: "a", header: "By", cell: (h) => h.actor }, { key: "s", header: "Suspect score", cell: (h) => h.suspect_score.toFixed(2), sort: (h) => h.suspect_score }, { key: "v", header: "Verdict", cell: (h) => <Badge tone={tone(h.verdict)}>{h.verdict}</Badge> }]} />;
  const trace_ = <div className="grid gap-3"><div className="sm:max-w-xs"><PoSelect label="Purchase order" value={tr} onChange={setTr} /></div>
    {trace.data && <ol className="grid gap-2 border-l-2 border-current/30 pl-4">{trace.data.chain.map((c, i) => <li key={i}><span className="font-mono text-xs uppercase">{c.step}</span><p>{c.detail}</p></li>)}</ol>}{trace.isError && <p className="text-sm">No such purchase order.</p>}</div>;
  return <Tabs tabs={[{ id: "o", label: "Read certificates", content: ocr }, { id: "s", label: "Suspect part check", content: suspect }, { id: "t", label: "Where a part came from", content: trace_ }]} />;
}

export function ModelOpsPage() {
  const err = useErr(); const qc = useQueryClient(); const push = useToasts((s) => s.push); const [ex, setEx] = useState("rul");
  const models = useQuery({ queryKey: ["models"], queryFn: () => api("/api/models", ModelsSchema) });
  const drift = useQuery({ queryKey: ["drift"], queryFn: () => api("/api/models/drift", DriftSchema) });
  const expl = useQuery({ queryKey: ["explain", ex], queryFn: () => api(`/api/models/${ex}/explain`, ExplainSchema) });
  const stage = useMutation({ mutationFn: (v: { name: string; version: number; stage: string }) => api(`/api/models/${v.name}/${v.version}/stage`, z.object({}).passthrough(), j({ stage: v.stage })), onSuccess: () => { push("Stage changed"); void qc.invalidateQueries({ queryKey: ["models"] }); }, onError: err });
  const train = useMutation({ mutationFn: () => api("/api/models/train", z.object({}).passthrough(), j({})), onSuccess: () => push("Retraining started"), onError: err });
  const registry = <DataTable rows={models.data ?? []} rowKey={(m) => m.id} empty="No models" cols={[{ key: "n", header: "Model", cell: (m) => <span className="grid"><span>{modelLabel(m.name)}</span><span className="font-mono text-xs opacity-60">{m.name}</span></span>, sort: (m) => modelLabel(m.name) }, { key: "v", header: "Version", cell: (m) => `v${m.version}` }, { key: "s", header: "Stage", cell: (m) => <Badge tone={m.stage === "production" ? "ok" : "neutral"}>{m.stage}</Badge> },
    { key: "m", header: "Accuracy on unseen data", cell: (m) => <details className="text-xs"><summary className="cursor-pointer underline decoration-dotted underline-offset-4">Show scores</summary><span className="mt-1 block font-mono opacity-80">{Object.entries(m.metrics).filter(([, v]) => typeof v === "number").slice(0, 3).map(([k, v]) => `${k.replace(/_/g, " ")} ${Number(v).toPrecision(3)}`).join(" · ")}</span></details> },
    { key: "a", header: "Action", cell: (m) => <RoleGate perm="models:promote"><span className="flex gap-1">{m.stage !== "production" && <Button disabled={stage.isPending} onClick={() => stage.mutate({ name: m.name, version: m.version, stage: "production" })}>Promote</Button>}{m.stage === "production" && <Button disabled={stage.isPending} onClick={() => stage.mutate({ name: m.name, version: m.version, stage: "archived" })}>Archive</Button>}</span></RoleGate> }]} />;
  const exp = <div className="grid gap-3"><label className="grid gap-1 text-sm font-semibold">Model<select className="glass scrim rounded-xl p-2 font-normal w-full min-w-0" value={ex} onChange={(e) => setEx(e.target.value)}><option value="rul">Remaining life (rul)</option><option value="supplier_ontime">Supplier on-time</option></select></label>
    {expl.data ? <><Note>{expl.data.note}</Note><DataTable rows={expl.data.features} rowKey={(f) => f.feature} cols={[{ key: "f", header: "Data field", cell: (f) => f.feature }, { key: "i", header: "Importance", cell: (f) => f.importance.toFixed(3), sort: (f) => f.importance }]} /></> : <Skeleton className="h-32" />}
    <p className="text-xs opacity-75">Explanations exist for these two models only; the other models do not have an explainer yet.</p></div>;
  const dr = !drift.data ? <Skeleton className="h-32" /> : <div className="grid gap-3"><Note>{drift.data.retrain_recommended ? `Drift flagged on ${drift.data.flagged.join(", ")}: retraining is recommended.` : "No feature passed the drift rule."} {String(drift.data.meta.rule)}</Note>
    <DataTable rows={drift.data.features} rowKey={(f) => f.feature} cols={[{ key: "f", header: "Data field", cell: (f) => f.feature }, { key: "p", header: "Shift score (above 0.2 = notable)", cell: (f) => f.psi === null ? "n/a" : f.psi.toFixed(3), sort: (f) => f.psi ?? 0 }, { key: "k", header: "Statistical check (smaller = clearer shift)", cell: (f) => f.ks_p === null ? "n/a" : f.ks_p.toExponential(1) }, { key: "d", header: "Drift", cell: (f) => f.drift ? <Badge tone="bad">yes</Badge> : <Badge>no</Badge> }]} />
    <RoleGate perm="models:train"><Button className="justify-self-start" disabled={train.isPending} onClick={() => train.mutate()}>Retrain all models</Button></RoleGate></div>;
  return <Tabs tabs={[{ id: "r", label: "Model list", content: registry }, { id: "e", label: "Why predictions were made", content: exp }, { id: "d", label: "Data changes & retraining", content: dr }]} />;
}

export function CopilotPage() {
  const err = useErr(); const [q, setQ] = useState(""); const [sid, setSid] = useState("1");
  const ask = useMutation({ mutationFn: () => api("/api/copilot/ask", AskSchema, j({ question: q })), onError: err });
  const brief = useQuery({ queryKey: ["brief", sid], queryFn: () => api(`/api/brief/${sid}`, BriefSchema), enabled: Number(sid) > 0, retry: false });
  const led = useQuery({ queryKey: ["ledger"], queryFn: () => api("/api/ledger", LedgerSchema) });
  const copilot = <div className="grid gap-3"><Field label="Ask about suppliers, parts, engines, models, or when to order" value={q} onChange={setQ} />
    <RoleGate perm="copilot:use" fallback={<p className="text-sm">The copilot is for buyers, planners, quality leads and managers.</p>}><Button className="justify-self-start" disabled={q.trim().length < 3 || ask.isPending} onClick={() => ask.mutate()}>Ask</Button></RoleGate>
    {ask.data && <GlassCard className="scrim grid gap-2 text-sm" role="status"><p>{ask.data.answer}</p>{ask.data.citations.length > 0 && <ol className="grid gap-1 text-xs opacity-80">{ask.data.citations.map((c) => <li key={c.n}>[{c.n}] {c.kind}: {c.key}</li>)}</ol>}</GlassCard>}
    <p className="text-xs opacity-75">Every sentence is a stored fact, quoted with its source. The copilot cannot invent numbers and declines off-topic questions.</p></div>;
  const buyer = <div className="grid gap-3"><div className="sm:max-w-xs"><SupplierSelect label="Supplier" value={sid} onChange={setSid} /></div>{brief.data ? <GlassCard className="scrim grid gap-1 text-sm"><h2 className="font-display text-lg font-bold">Brief: {brief.data.supplier.code}</h2>{brief.data.lines.map((l, i) => <p key={i}>{l}</p>)}</GlassCard> : brief.isError ? <p className="text-sm">No such supplier, or you lack the copilot permission.</p> : <Skeleton className="h-32" />}</div>;
  const ledger = !led.data ? <Skeleton className="h-32" /> : <div className="grid gap-3"><Note>{led.data.meta.caveat}</Note>
    {led.data.meta.n ? <p className="text-sm">{led.data.meta.n} removed engines: {led.data.meta.actual_aog_days} days grounded in reality, versus {led.data.meta.reactive_aog_days?.toFixed(0)} if each part had been ordered only after the failure (avoided {led.data.meta.avoided?.toFixed(0)}).</p> : null}
    <DataTable rows={led.data.rows} rowKey={(r) => r.po_id} empty="No removed engines with receipts yet" cols={[{ key: "s", header: "Engine", cell: (r) => r.serial }, { key: "p", header: "Part", cell: (r) => r.part_no }, { key: "a", header: "Days grounded (actual)", cell: (r) => r.actual_aog_days, sort: (r) => r.actual_aog_days }, { key: "o", header: "Days grounded (if ordered late)", cell: (r) => r.reactive_aog_days.toFixed(0), sort: (r) => r.reactive_aog_days }]} /></div>;
  return <Tabs tabs={[{ id: "c", label: "Ask the assistant", content: copilot }, { id: "b", label: "Negotiation brief", content: buyer }, { id: "l", label: "Savings record", content: ledger }]} />;
}
