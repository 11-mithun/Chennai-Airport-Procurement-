import { z } from "zod";

export const RulSchema = z.object({ mean: z.number(), std: z.number(), lo: z.number(), hi: z.number(), cycle: z.number(), day: z.number() }).nullable();
export const DashboardSchema = z.object({
  day: z.number(), risk_index: z.number().nullable(), expected_aog_orders: z.number(), order_now: z.number(), rec_status: z.record(z.string(), z.number()),
  engines: z.number(), open_pos: z.number(), suppliers: z.number(),
  reliability_validation: z.object({ n_test: z.number(), brier_posterior: z.number().optional(), brier_base_rate: z.number().optional(), skill: z.number().optional() }),
});
export const OrderSchema = z.object({
  id: z.number(), engine_id: z.number(), serial: z.string(), part_id: z.number(), part_no: z.string(), family: z.string(), criticality: z.number(),
  supplier_id: z.number(), supplier: z.string(), qty: z.number(), day: z.number(), rul_mean: z.number(), rul_lo: z.number(), rul_hi: z.number(),
  lead_p10: z.number(), lead_p50: z.number(), lead_p90: z.number(), reliability: z.number(), wait_days: z.number(), gap_quantile_days: z.number(),
  p_aog_now: z.number(), tau: z.number(), status: z.enum(["pending", "approved", "deferred", "rejected", "split"]), decided_by: z.string().nullable(), po_ids: z.array(z.number()),
});
export type Order = z.infer<typeof OrderSchema>;
export const OrdersSchema = z.array(OrderSchema);
export const HealthSchema = z.object({
  regime: z.number(), deviation: z.number(), health_pct: z.number(), anomaly_score: z.number(), anomaly_threshold: z.number(), anomaly: z.boolean(),
  survival: z.object({ bin_cycles: z.number(), S: z.array(z.number()) }), surv_median_cycles: z.number().nullable(), day: z.number().optional(), cycle: z.number().optional(),
}).nullable().optional();
export type Health = NonNullable<z.infer<typeof HealthSchema>>;
export const FleetSchema = z.array(z.object({ health: HealthSchema,  id: z.number(), serial: z.string(), family: z.string(), cycle: z.number(), status: z.string(), rul: RulSchema, tags: z.array(z.object({ tag: z.string(), day: z.number(), actor: z.string() })) }));
export const SearchSchema = z.array(z.object({ kind: z.enum(["part", "supplier", "engine"]), id: z.number(), label: z.string(), sub: z.string() }));
export type SearchHit = z.infer<typeof SearchSchema>[number];
export const PassportSchema = z.object({
  part: z.object({ id: z.number(), part_no: z.string(), family: z.string(), criticality: z.number(), unit_cost: z.number(), is_rotable: z.number(), shelf_life_days: z.number().nullable(), source: z.string() }),
  on_hand: z.number(),
  offers: z.array(z.object({ supplier_id: z.number(), code: z.string(), region: z.string(), unit_price: z.number(), reliability: z.object({ n: z.number(), mean: z.number(), lo: z.number(), hi: z.number() }) })),
  pos: z.array(z.object({ id: z.number(), supplier_id: z.number(), qty: z.number(), unit_price: z.number(), created_day: z.number(), status: z.string(), origin: z.string() })),
  recs: z.array(z.object({ id: z.number(), engine_id: z.number(), status: z.string(), wait_days: z.number().nullable(), p_aog_now: z.number().nullable() })),
  sdr_count: z.number(),
});
export const ReplaySchema = z.object({ event_id: z.number(), day: z.number(), pos_created: z.number(), delivered: z.number(), decisions: z.number(), rescores: z.number(), risk_index: z.number().nullable(), max_event_id: z.number() });
export const LiveEventSchema = z.object({ id: z.number(), type: z.string(), actor: z.string(), entity: z.string(), source: z.string(), payload: z.record(z.string(), z.unknown()) });
export type LiveEvent = z.infer<typeof LiveEventSchema>;

export const EngineDetailSchema = z.object({
  engine: z.object({ id: z.number(), serial: z.string(), family: z.string(), cycle: z.number(), status: z.string() }),
  sensors: z.array(z.object({ cycle: z.number(), day: z.number(), s2: z.number(), s3: z.number(), s4: z.number(), s7: z.number(), s11: z.number(), s12: z.number() })),
  rul_history: z.array(z.object({ day: z.number(), mean: z.number(), lo: z.number(), hi: z.number() })),
  health: HealthSchema,
  health_history: z.array(z.object({ day: z.number(), health_pct: z.number(), deviation: z.number(), anomaly_score: z.number(), anomaly: z.boolean() })).default([]),
  tags: z.array(z.object({ tag: z.string(), day: z.number(), actor: z.string() })),
});
export const CostPrefSchema = z.object({ c_aog: z.number(), c_hold: z.number(), tau: z.number() });
export const LeadSchema = z.object({
  by_region: z.array(z.object({ region: z.string(), n: z.number(), mean_days: z.number(), ratio: z.number(), delay_rate: z.number() })),
  causes: z.array(z.object({ cause: z.string(), n: z.number() })),
  in_transit: z.array(z.object({ po_id: z.number(), supplier: z.string(), mode: z.string(), dispatch_day: z.number(), promised_day: z.number() })),
  day: z.number(),
});
const Rel = z.object({ informative: z.boolean().default(false), n: z.number(), ontime: z.number().optional(), mean: z.number(), lo: z.number(), hi: z.number() });
export const SuppliersSchema = z.array(z.object({ id: z.number(), code: z.string(), region: z.string(), tier: z.number(), base_lead_days: z.number(), reliability: Rel }));
export const SupplierDetailSchema = z.object({
  supplier: z.object({ id: z.number(), code: z.string(), region: z.string(), tier: z.number(), base_lead_days: z.number() }), reliability: Rel,
  parts: z.array(z.object({ id: z.number(), part_no: z.string(), family: z.string(), unit_price: z.number(), shortlisted: z.number() })),
  receipts: z.array(z.object({ received_day: z.number(), lead_days: z.number(), delay_cause: z.string(), promised: z.number() })), sdr_count: z.number(),
});

export const ModelsSchema = z.array(z.object({ id: z.number(), name: z.string(), version: z.number(), stage: z.string(), created_at: z.string(), metrics: z.record(z.string(), z.unknown()) }));

// ---- Phase 6, Zone 3
export const NetworkSchema = z.object({ nodes: z.array(z.object({ id: z.number(), code: z.string(), region: z.string(), tier: z.number() })), edges: z.array(z.object({ parent_id: z.number(), child_id: z.number(), kind: z.string() })) });
export const HiddenSchema = z.array(z.object({ parent_id: z.number(), child_id: z.number(), parent: z.string(), child: z.string(), score: z.number() }));
export const SpofSchema = z.object({
  suppliers: z.array(z.object({ id: z.number(), code: z.string(), own_risk: z.number(), propagated_risk: z.number(), betweenness: z.number(), cut_vertex: z.boolean(), stranded: z.number(), degree: z.number() })),
  meta: z.object({ transmission: z.number(), edges_used: z.number(), n_edges: z.number(), reliability_informative: z.boolean(), note: z.string() }),
});
export const QualityIndexSchema = z.object({
  suppliers: z.array(z.object({ id: z.number(), code: z.string(), reports: z.number(), receipts: z.number(), rate: z.number(), lo: z.number(), hi: z.number(), top_class: z.string().nullable() })),
  meta: z.object({ informative: z.boolean(), skill_vs_global: z.number().optional(), n_suppliers: z.number().optional() }).passthrough(),
});
export const AdMatchSchema = z.object({ matches: z.array(z.object({ part_id: z.number(), part_no: z.string(), family: z.string(), score: z.number(), on_hand: z.number() })) });
export const RotablesSchema = z.object({
  parts: z.array(z.object({ part_id: z.number(), part_no: z.string(), family: z.string(), removals: z.number(), open: z.number(), mean_turnaround_days: z.number(), recommended_pool: z.number(), on_hand: z.number(), shortfall: z.number(),
    shops: z.record(z.string(), z.object({ n: z.number(), n_open: z.number(), median: z.number(), p90: z.number() })) })),
  meta: z.object({ service_level: z.number(), note: z.string() }),
});
export const DemandSchema = z.object({
  parts: z.array(z.object({ part_id: z.number(), part_no: z.string(), recent_4w: z.number(), forecast_4w: z.number(), p10: z.number(), p90: z.number(), model: z.string(), weekly: z.array(z.number()) })),
  meta: z.record(z.string(), z.unknown()),
});
export const InterchangeSchema = z.object({ part_id: z.number(), own_on_hand: z.number(), cover_with_confirmed: z.number(), candidates: z.array(z.object({ part_id: z.number(), part_no: z.string(), similarity: z.number(), on_hand: z.number(), label: z.string().nullable() })) });

// ---- Phase 6, pages 10-15
const Fan = z.object({ p10: z.number(), p50: z.number(), p90: z.number(), sd_log: z.number() }).nullable();
const Meta = z.record(z.string(), z.unknown());
export const CommoditiesSchema = z.object({ commodities: z.array(z.object({ commodity: z.string(), last: z.number(), change_30d: z.number(), history: z.array(z.number()), forecast_14d: Fan })), meta: Meta });
export const ShouldCostSchema = z.object({ part_no: z.string(), should_cost: z.object({ p10: z.number(), p50: z.number(), p90: z.number() }), model: Meta,
  offer: z.object({ unit_price: z.number(), ratio_to_should_cost: z.number(), overpaying: z.boolean(), flag_threshold_ratio: z.number() }).optional() });
export const OverpaySchema = z.object({ pos: z.array(z.object({ po_id: z.number(), supplier: z.string(), part_no: z.string(), unit_price: z.number(), should_cost: z.number(), excess_pct: z.number(), day: z.number() })),
  meta: z.object({ n_checked: z.number().optional(), n_flagged: z.number().optional(), note: z.string().optional() }).passthrough() });
export const RfqParseSchema = z.object({ entities: z.array(z.object({ type: z.string(), text: z.string(), part_id: z.number().nullable() })), meta: Meta });
export const WinSchema = z.object({ win_probability: z.number(), ratio_to_should_cost: z.number(), award_price: z.object({ p10: z.number(), p50: z.number(), p90: z.number() }), meta: Meta });
export const RankSchema = z.object({ ranking: z.array(z.object({ supplier_id: z.number(), code: z.string(), price: z.number(), lead_days_quoted: z.number(), p50_lead: z.number(), p90_lead: z.number(), expected_cost: z.number(), rank: z.number(), alt_rank: z.number().nullable() })),
  meta: z.object({ alt_informative: z.boolean().nullable().optional(), alt_lift_vs_price_only: z.number().nullable().optional() }).passthrough() });
export const PortsSchema = z.object({ ports: z.array(z.object({ port: z.string(), now: z.number(), avg_30d: z.number(), history: z.array(z.number()), forecast_7d: Fan })), meta: Meta });
export const CustomsSchema = z.object({ modes: z.record(z.string(), z.object({ p_customs_delay: z.number(), n: z.number(), events: z.number(), median_extra_days: z.number(), p90_extra_days: z.number() })), meta: Meta });
export const ModeSchema = z.object({ modes: z.array(z.object({ mode: z.string(), p10: z.number(), p50: z.number(), p90: z.number(), p_late: z.number(), freight: z.number(), carbon_kg: z.number().default(0), carbon_cost: z.number().default(0), expected_cost: z.number() })), recommended: z.string(), meta: Meta });
export const CertSchema = z.object({ lines: z.array(z.string()), fields: z.record(z.string(), z.string()), expected: z.object({ pn: z.string(), mfr: z.string() }), suspect_score: z.number(), verdict: z.string() });
export const TraceSchema = z.object({ po_id: z.number(), chain: z.array(z.object({ step: z.string(), detail: z.string() })), certificates: z.array(z.object({ id: z.number(), day: z.number(), verdict: z.string(), suspect_score: z.number() })) });
export const DriftSchema = z.object({ features: z.array(z.object({ feature: z.string(), psi: z.number().nullable(), ks_p: z.number().nullable(), drift: z.boolean() })), retrain_recommended: z.boolean(), flagged: z.array(z.string()), meta: Meta });
export const ExplainSchema = z.object({ features: z.array(z.object({ feature: z.string(), importance: z.number() })), note: z.string().optional(), base_rmse: z.number().optional() });
export const AskSchema = z.object({ in_scope: z.boolean(), answer: z.string(), citations: z.array(z.object({ n: z.number(), kind: z.string(), key: z.string(), text: z.string() })), top_score: z.number() });
export const BriefSchema = z.object({ supplier: z.object({ code: z.string() }).passthrough(), lines: z.array(z.string()), text: z.string() });
export const LedgerSchema = z.object({ rows: z.array(z.object({ po_id: z.number(), serial: z.string(), part_no: z.string(), actual_aog_days: z.number(), reactive_aog_days: z.number() })), meta: z.object({ n: z.number().optional(), actual_aog_days: z.number().optional(), reactive_aog_days: z.number().optional(), avoided: z.number().optional(), caveat: z.string().optional() }).passthrough() });

// ---- Phase 7
const M7 = z.record(z.string(), z.unknown());
export const FaultModesSchema = z.object({ engines: z.array(z.object({ id: z.number(), serial: z.string(), status: z.string(), mode: z.number(), distance: z.number() })), modes: z.array(z.object({ mode: z.number(), size: z.number(), near_baseline: z.boolean().optional(), top_channels: z.array(z.object({ channel: z.string(), z: z.number() })) })), meta: M7 });
export const BriefingSchema = z.object({ day: z.number(), lines: z.array(z.object({ kind: z.string(), text: z.string() })), meta: M7 });
export const LeadDriftSchema = z.object({ suppliers: z.array(z.object({ feature: z.string(), psi: z.number().nullable(), ks_p: z.number().nullable(), drift: z.boolean(), mean_before: z.number(), mean_after: z.number() })), meta: M7 });
const Dist = z.object({ p10: z.number(), p50: z.number(), p90: z.number(), p_on_time: z.number() });
export const ExpediteSchema = z.object({ usual_mode: z.string(), usual: Dist, air: Dist, expedite_gain_days: z.number(), success_probability: z.number(), need_in_days: z.number(), meta: z.object({ air_p10_p90_coverage_recent: z.number().nullable(), n_air_checked: z.number() }).passthrough() });
export const SeasonSchema = z.object({ modes: z.record(z.string(), z.object({ n_monsoon: z.number(), n_other: z.number(), late_monsoon: z.number().optional(), late_other: z.number().optional(), diff: z.number().optional(), p_value: z.number().nullable(), significant: z.boolean() })), meta: M7 });
export const FxSchema = z.object({ rate: z.number(), history: z.array(z.number()), open_foreign_inr: z.number(), open_foreign_usd: z.number(), var: z.object({ var_inr: z.number(), p05: z.number(), p95: z.number(), horizon_days: z.number(), level: z.number() }).nullable(), by_supplier: z.array(z.object({ code: z.string(), region: z.string(), inr: z.number() })), meta: M7 });
export const DecisionSchema = z.object({ part_no: z.string(), options: z.array(z.object({ option: z.string(), expected_cost: z.number() })), recommended: z.string(), forecast_used: z.boolean(), meta: z.object({ note: z.string() }).passthrough() });
export const RepairSchema = z.object({ options: z.array(z.object({ option: z.string(), price: z.number(), p_late: z.number(), median_days: z.number(), expected_cost: z.number() })), recommended: z.string(), meta: z.object({ note: z.string() }).passthrough() });
export const TransferSchema = z.object({ parts: z.array(z.object({ part_id: z.number(), part_no: z.string(), removals_recent_4w: z.number(), forecast_removals_4w: z.number(), model: z.string() })), meta: M7 });
export const RlSchema = z.object({ parts: z.array(z.object({ part_id: z.number(), part_no: z.string(), on_hand: z.number(), on_order: z.number(), weekly_demand: z.number(), rl_order: z.number(), base_stock_order: z.number() })), meta: M7 });
export const NegoSchema = z.object({ supplier: z.string(), part_no: z.string(), lines: z.array(z.string()), leverage: z.array(z.string()), meta: z.object({ note: z.string() }).passthrough() });
export const SimilarSchema = z.object({ supplier: z.string(), similar: z.array(z.object({ id: z.number(), code: z.string(), region: z.string(), tier: z.number(), similarity: z.number() })), meta: z.object({ id_top1: z.number().nullable().optional(), chance_top1: z.number().nullable().optional(), note: z.string() }).passthrough() });

// ---- Phase 8
const Plan = z.object({ supplier_id: z.number(), code: z.string(), mode: z.string(), wait_days: z.number(), carbon_kg: z.number(), freight: z.number(), expected_cost: z.number(), cvar95: z.number(), p_aog: z.number(), mean_aog_days: z.number(), mean_early_days: z.number() });
export const JointSchema = z.object({ rec_id: z.number(), part_no: z.string(), engine: z.string(), best: Plan, current_rec_plan: Plan.nullable(), saving_vs_current: z.number().nullable(), alternatives: z.array(Plan), assumptions: z.record(z.string(), z.unknown()) });
export const ParetoSchema = z.object({ points: z.array(z.object({ rho: z.number(), concentration_penalty: z.number(), total_cost: z.number(), mean_p_aog: z.number(), hhi: z.number(), suppliers: z.number(), carbon_kg: z.number() })), frontier: z.array(z.object({ rho: z.number(), concentration_penalty: z.number(), total_cost: z.number(), mean_p_aog: z.number(), hhi: z.number() })).optional(), n_recs: z.number().optional(), meta: z.record(z.string(), z.unknown()) });
export const CfSchema = z.object({ current: z.string(), sentences: z.array(z.string()), flip_at: z.record(z.string(), z.number().nullable()) });
export const CrcSchema = z.object({ alpha: z.string(), table: z.record(z.string(), z.object({ lambda: z.number().nullable(), test_aog_rate: z.number().optional(), test_mean_wait: z.number().optional(), test_ci95: z.number().optional(), n_cal: z.number(), n_test: z.number().optional() })), recs: z.array(z.object({ rec_id: z.number(), part_no: z.string(), engine: z.string(), current_wait: z.number().nullable(), controlled_wait: z.number() })), meta: z.object({ guarantee: z.string(), caveat: z.string() }) });
export const GovSchema = z.object({ models: z.array(z.object({ model: z.string(), status: z.string(), reason: z.string(), fallback: z.string().nullable(), changed: z.boolean().optional() })), summary: z.object({ pass: z.number(), gated: z.number(), untrained: z.number() }), meta: z.object({ rule: z.string() }) });
const Cov = z.object({ n: z.number(), coverage_all: z.number(), coverage_last_40: z.number(), running: z.array(z.number()), alpha_t: z.array(z.number()) });
export const AciSchema = z.object({ live: z.record(z.string(), Cov), backtest: z.object({ coverage_frozen: z.number(), coverage_rolling: z.number(), coverage_aci: z.number().nullable(), n_test: z.number(), target: z.number() }).nullable(), meta: z.object({ method: z.string(), target: z.number() }) });
export const FedSchema = z.object({ metrics: z.record(z.string(), z.unknown()), suppliers: z.array(z.object({ code: z.string(), federated_late_prob: z.number(), n: z.number() })), meta: z.record(z.string(), z.unknown()) });
const Alloc = z.object({ allocation: z.array(z.number()), expected_backorders: z.number(), expected_transfers: z.number(), p_no_backorder: z.number(), spares: z.number().nullable().optional() });
export const PoolSchema = z.object({ part_no: z.string(), stations: z.array(z.string()), demand_during_turnaround: z.array(z.number()), turnaround_days: z.number(), target: z.number(), independent: Alloc, pooled: Alloc, spares_saved: z.number().nullable(), table: z.array(z.object({ spares: z.number(), independent: Alloc, pooled: Alloc })), meta: z.record(z.string(), z.unknown()) });
export const BenchSchema = z.object({ available: z.boolean(), results: z.object({ subsets: z.record(z.string(), z.object({ rmse: z.number(), nasa_score: z.number(), n_test_engines: z.number() })) }).optional(), how_to: z.string().optional(), note: z.string().optional() });

// ---- Workspace: airline profile, fleet, tasks, parts catalog, purchase requests, dropdown options, dashboard overview ----
const Prio = z.enum(["low", "normal", "high"]);
export const OperatorSchema = z.object({
  operator: z.object({ airline: z.string(), iata: z.string(), icao: z.string(), base: z.string(), reg_prefix: z.string() }),
  fleet_types: z.record(z.string(), z.number()),
  aircraft_types: z.array(z.object({ code: z.string(), maker: z.string(), engine: z.string(), role: z.string() })),
  airline_suggestions: z.array(z.string()), note: z.string(),
});
export const AirlineFleetSchema = z.object({
  aircraft: z.array(z.object({ id: z.number(), tail: z.string(), type_code: z.string(), status: z.string(), engines: z.array(z.object({ engine_id: z.number(), serial: z.string(), position: z.number() })) })),
  types: z.record(z.string(), z.number()),
});
export const TasksSchema = z.object({ day: z.number(), tasks: z.array(z.object({ id: z.number(), title: z.string(), note: z.string().nullable(), priority: Prio, due_day: z.number().nullable(), done: z.number(), done_day: z.number().nullable(), created_by: z.string(), created_day: z.number() })) });
export const CatalogSchema = z.object({
  items: z.array(z.object({ id: z.number(), category: z.string(), name: z.string(), part_no: z.string(), aircraft_types: z.string(), supplier: z.string(), unit_price: z.number(), lead_days: z.number(), stock_qty: z.number(), min_qty: z.number(), source: z.enum(["demo", "user"]), low_stock: z.boolean() })),
  categories: z.array(z.object({ name: z.string(), items: z.number(), low: z.number().nullable() })), suppliers: z.array(z.string()),
});
export const RequestStatus = z.enum(["open", "approved", "ordered", "received", "rejected", "cancelled"]);
export const RequestsSchema = z.object({ day: z.number(), requests: z.array(z.object({ id: z.number(), item_id: z.number(), part_no: z.string(), name: z.string(), category: z.string(), supplier: z.string(), unit_price: z.number(), lead_days: z.number(), qty: z.number(), needed_by_day: z.number().nullable(), priority: Prio, status: RequestStatus, note: z.string().nullable(), requested_by: z.string(), created_day: z.number(), decided_by: z.string().nullable(), decided_day: z.number().nullable() })) });
export const PartOptionsSchema = z.array(z.object({ id: z.number(), part_no: z.string(), family: z.string(), criticality: z.number(), is_rotable: z.boolean() }));
export const SupplierOptionsSchema = z.array(z.object({ id: z.number(), code: z.string(), region: z.string(), tier: z.number() }));
export const DemoInfoSchema = z.object({ enabled: z.boolean(), username: z.string().optional(), password: z.string().optional() });
export const UsersSchema = z.array(z.object({ id: z.number(), username: z.string(), role: z.string(), active: z.number(), created_at: z.string() }));
export const OverviewSchema = z.object({
  day: z.number(), operator: z.object({ airline: z.string(), iata: z.string(), icao: z.string(), base: z.string(), reg_prefix: z.string() }),
  fleet: z.object({ aircraft: z.number(), types: z.record(z.string(), z.number()), engines: z.number(), engines_flagged: z.number() }),
  done_today: z.array(z.object({ kind: z.string(), text: z.string() })),
  focus: z.array(z.object({ id: z.number(), part_no: z.string(), family: z.string(), engine: z.string(), tail: z.string().nullable().optional(), aircraft_type: z.string().nullable().optional(), supplier: z.string(), wait_days: z.number().nullable(), p_aog_now: z.number().nullable(), why: z.string() })),
  upcoming: z.array(z.object({ kind: z.string(), text: z.string(), in_days: z.number() })),
  tasks: z.array(z.object({ id: z.number(), title: z.string(), priority: Prio, due_day: z.number().nullable() })),
  attention: z.array(z.object({ label: z.string(), count: z.number(), href: z.string(), why: z.string() })), pending_orders: z.number(),
});
