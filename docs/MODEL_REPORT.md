# Model report (Phase 3). Full training run on a freshly generated world (seed 0, ~400 virtual days, 12 engines, 60 suppliers)
All models are trained from scratch locally (PyTorch / LightGBM / SentencePiece trained on the local corpus). No pretrained weights, no HF, no API.
Metrics are on held-out data (engines split by id; shipments split by time). **Numbers describe the generated world, not real aviation data.**

| Model | Held-out result | Baseline | Verdict |
|---|---|---|---|
| RUL LSTM | RMSE 12.7, C-MAPSS score 1,290 | label std 39.6 | Good |
| RUL TCN | RMSE 20.4, score 5,644 | | OK |
| RUL Transformer | RMSE 23.5, score 8,464 | | Weakest (small data) |
| RUL production alias `rul` | TCN (picked by **validation** RMSE) ; 90% conformal half-width 34 cycles | | Val-selection picked TCN although LSTM was better on test: small-sample effect, flagged. Re-run with more engines (Phase 7) or select by cross-validation |
| Lead-time mixture density net | test NLL 0.398; P10-P90 coverage 73% (target 80%); median MAE 7.8 days | Gaussian NLL 1.169 | Strong skill, slightly over-confident |
| Order-trigger quantile net | pinball 6.43 | unconditional 12.98 | Beats baseline; **upper quantiles under-calibrated** (cal@0.9 = 0.66, cal@0.5 = 0.41, cal@0.1 = 0.15; n=506) |
| Supplier on-time (per order) | Brier: LightGBM 0.175, MDN calibrated 0.192 | base rate 0.173 | **No demonstrated skill.** Do not present as predictive. Supplier 360 reliability must use supplier-level history (Phase 4) |
| Hidden sub-tier link GNN (GraphSAGE + pair features) | hidden-link AUC 0.68; precision@k 0.10 | base rate 0.029 (about 3.5x lift) | Modest, real signal; same-region alone scored 0.79 AUC on a smaller graph, so a plain baseline can beat it. Say so |
| Defect-report classifier (CNN + local SentencePiece) | accuracy 87.4%, macro-F1 0.876 (6 classes) | majority 20.7% | Good, but bounded by the synthetic 25%+25% label-noise design |

## Pipeline integrity decisions (important to explain in interviews)
- **Right-censoring guard:** shipments dispatched in the last 75 days are excluded from labels, because only fast ones appear delivered. Without it the lead-time NLL looked far better (0.107) than it really is (0.398).
- **No future leakage:** outcomes appear only on delivery; supplier history features use only receipts received on or before the dispatch day.
- **Hidden-truth use:** `engines.fail_cycle` builds RUL labels; hidden links are used ONLY to report recovery metrics; neither is ever shown by the API.
- **Decision rule:** order wait-days = quantile of the LEARNED gap distribution at critical ratio c_hold/(c_hold+c_aog) (newsvendor decision theory over learned quantiles). User-set costs drive it; verified monotone (higher AOG cost never delays ordering).
- **Registry:** SQLite `model_registry` + files in `api/models_store`; promotion only if a metric improves; manual promote/rollback via `registry.set_stage`. MLflow was dropped to keep dependencies small (documented deviation).
- Torch artifacts load with `weights_only=True` (no pickle code execution).

## Reproduce
`cd api && .venv/bin/python -m app.ml.train` (after the generator has produced history), or `--quick`.

## Supplier reliability (Phase 4, `ml/reliability.py`)
Beta-Binomial posterior per supplier (prior strength 4 centred on the global on-time rate). Chronological hold-out (first 60% of receipts -> last 40%, n=460):
Brier posterior 0.1816 vs base-rate 0.1804, skill -0.007. **No measurable skill over the global base rate on this generated world**: suppliers' on-time differences are small relative to noise. The UI shows the posterior with its credible interval and sample size, and the validation figure is exposed on /api/dashboard; it must not be presented as a predictive edge.

## Phase 5 additions (quick-trained test world: 31 engines, 4 held out; numbers are noisy, generated data)

**Supplier reliability (re-done).** Four empirical-Bayes candidates were compared (global, per-supplier, hierarchical by region, hierarchical by region x tier-band). Method chosen on a chronological validation slice (hier_region), then scored once on the later test slice (n=345 receipts): Brier 0.1741 vs base-rate 0.1718, **skill -0.013, informative = false**. Per-supplier posterior alone: 0.1680 (+2.2% skill) but it was not the validation winner, so it is not claimed. Consequence: Supplier 360 shows a "not informative" banner, and the rescorer no longer ranks suppliers by reliability.

**Supplier choice (rescorer).** Minimum expected cost = price + c_aog x P(lead > remaining life), where the probability is read from the learned lead-time quantiles (interpolated CDF through P10/P50/P90). Reliability only reweights if the validation gate passes. Weakness: P10/P50/P90 interpolation is a coarse CDF, and remaining life in cycles is treated as days.

**Regime clustering.** Diagonal GMM on operating settings, k by BIC. Found k=2 here (synthetic test with 3 separated clusters recovers 3).

**Health-index VAE** (reference = first 40 cycles, no labels): deviation vs life fraction Spearman 0.57; late-life median deviation 6.8x the reference. Moderate, not a clean monotone index.

**Anomaly autoencoder**: AUROC 0.99 late-life (last 30 cycles) vs healthy; TPR 0.99. **False-alarm rate on healthy test windows is 24% against a 5% conformal target: the guarantee does NOT hold** (155 correlated calibration windows from few engines, exchangeability violated). Treat the flag as a ranking signal.

**Survival net** (discrete-time hazard, 30 bins x 5 cycles, right-censoring: removed engines are events, active engines censored): C-index 0.93 (1767 comparable pairs, 4 test engines); Brier at 15/30/60 cycles 0.051/0.057/0.032 vs marginal baseline 0.071/0.130/0.223. Few test engines, so wide uncertainty.

**Conformal recalibration of the trigger quantile net** (offsets per tau fitted on the validation slice n=76, scored on test n=76): coverage at 0.9: 0.71 -> 0.86; at 0.5: 0.37 -> 0.41; at 0.1: 0.09 -> 0.05 (slightly worse). Helps the upper quantile that drives AOG risk; the low tail got worse; sample is small.

**Cross-validated RUL selection** (3-fold, grouped by engine, half-length epochs): LSTM 20.6, TCN 22.3, Transformer 27.9 RMSE. LSTM selected, matching test performance (the earlier validation-RMSE pick was TCN). Caveat: each fold's early stopping uses that same fold, so absolute RMSEs are slightly optimistic; the ranking is what is used.

## Phase 6, Zone 3 (pages 7-9). Quick-trained test world, generated data; small samples

**SPOF / risk propagation** (graph metrics, no training): betweenness (Brandes), articulation points with "nodes stranded if removed", and noisy-OR propagation of each supplier's late-rate risk down the known + confirmed links. The transmission weight is LEARNED: the mean clipped correlation between parent and child lateness across 14-day buckets (reported in the response meta). Own risk is the shrunk late rate from the reliability module, so while reliability is not informative the page says the risk is not a validated prediction.

**Quality index** (Poisson-Gamma empirical Bayes of SDR reports per receipt, fitted on the first 70% of days, scored on the last 30%): Poisson deviance 557 (EB) vs 713 (global rate) vs 577 (raw per-supplier rate): **skill +21.8% over the global rate across 60 suppliers, informative = true.** Unlike on-time reliability, defect rates do vary by supplier in this generated world (gen_defect_p). Class mix per supplier uses the classifier's predictions, not the hidden label.

**AD-to-inventory dual encoder** (two hashed char/word n-gram towers, in-batch InfoNCE, parts split 80/20 by part so test notices name unseen part numbers): recall@5 0.71 vs 0.125 random, recall@1 0.125, MRR 0.36, on 24 notices for 8 held-out parts out of 40. 35% of generated notices name only the family (ambiguous among about 4 same-family parts) so recall@1 has a low ceiling. The model learns the generator's phrasing and P/N formats; real notices will differ.

**Demand forecaster** (N-HiTS-style pooled MLP with Poisson head vs TSB vs trailing mean; weekly part demand from generated POs, 58 weeks, last 30% of time held out, 440 windows): Poisson deviance NN 4.77, TSB 10.09, mean 10.02; MAE 4.25 / 4.63 / 4.61. NN wins on this world. Caveat: demand is generated from engine rescoring, so the NN may be learning the generator's ordering rhythm.

**Rotable turnaround** (right-censored lognormal per shop, shrunk toward the pooled fit; newsvendor pool size at the AOG/holding critical ratio): unit-tested to recover mu=3.0, sigma=0.4 (tolerances 0.15/0.10) from censored synthetic data. No held-out forecast metric yet: repair history is generated (3 generic shops).

**Interchangeability**: candidates are nearest same-family neighbours in the learned part-embedding space; nothing is claimed interchangeable until a person confirms. No accuracy metric exists (there is no ground truth for interchangeability in the generator).

## Phase 6, pages 10-15 (quick-trained test world, generated data; small samples; BOOTSTRAP PRIOR where noted)

**Commodity forecaster** (pooled MLP, Gaussian head on 14-day log return; 4 series, 192 test windows): CRPS 0.0284 vs random walk 0.0279, **skill -1.8%, informative = false**. The page says the fan is a wide guide, not a prediction. **Port queue forecaster** (7-day; 165 test windows): CRPS 0.266 vs 0.218, **skill -22%, informative = false** (the generated queue is mean-reverting noise; a random walk is already hard to beat and the net overfits).

**Should-cost** (LightGBM on log(price/unit cost); 1241 POs, 125 test): MAE 0.0943 vs median baseline 0.0950, **skill +0.7%**: effectively no skill over "price = typical markup". 80% band coverage 0.79. Overpayment flag rate on test 2.4% vs 5% target. So "overpayment" flags mark unusual prices only, and the page says so.

**RFQ tagger** (BiLSTM-CRF, own forward algorithm + Viterbi; generated templates): entity F1 1.00 on seen templates, **0.79 on unseen templates**. Weak on new wording.

**Award price / win** (LightGBM on generated tenders, BOOTSTRAP PRIOR): AUC 0.86, Brier 0.135 vs 0.208 base; award-price 80% coverage 0.85. It learns the simulator, not real markets.

**Quote ranker** (LambdaRank trained on PAST behaviour, labelled by FUTURE realised cost, split by part; 40 groups, 12 test): NDCG@3 0.77 vs price-only 0.57 vs random 0.20, lift +0.196, informative = true. Caveat: the label is price x (1 + 2 x future late rate) so price is part of the label; 12 test groups is small.

**Customs** (Beta-shrunk P(customs delay) per mode; 345 test receipts): Brier 0.0232 vs global 0.0230, **skill -1.0%, informative = false**. Mode does not explain customs delay beyond the global rate here (events: air 9, road 3, sea 11).

**Supplier embeddings** (contrastive; positives = same supplier in two time windows; 56 suppliers, 14 test): top-1 identification 0.29 vs chance 0.07, top-3 0.57. Behaviour is partly stable per supplier; weak.

**Certificate OCR** (CRNN-CTC: 3 conv blocks + 2-layer BiGRU, 3200 CPU steps, checkpoint cached in api/app/ml/cache and re-evaluated on fresh renders): CER 0.000, line exact 100%, end-to-end certificate field exact 100% (40 certificates, through line segmentation). **This is an easy test: the same bitmap font, synthetic noise and a fixed layout.** Real scans, other fonts, stamps and skew are untested. An earlier smaller CRNN reached only CER 0.36 after 2600 steps and was discarded; a segmentation bug (ink placed 3 px higher than in training) initially made a genuine certificate read as suspect and was fixed.

**Suspect-part detector** (LightGBM on certificate-vs-record consistency; generated tampering patterns): AUC 0.99, recall 0.94 at 5% false-positive rate (450 test cases). Learns the tampering generator; not evidence about real counterfeits.

**Copilot retriever** (hashed dual tower + explicit out-of-scope class trained on 40 generic questions; scored on unseen entities): recall@1 0.17, recall@3 0.37 (low: facts about different suppliers or parts look alike to hashed n-grams), in-scope acceptance 0.89, out-of-domain refusal 1.00 on 12 evaluation questions disjoint from the 40 training ones. The first version without the out-of-scope class accepted "write me a poem about the sea" (score 0.68). Answers are extractive: every sentence is a stored fact with a citation; there is no generative decoder.

**Drift tests** (PSI > 0.25 and KS p < 0.01/n): the test world flags sensor s11 (PSI 0.31). The generated fleet ages by design, so this is degradation, not a pipeline fault; a real deployment must separate the two.

**Impact ledger** (replaced): an earlier version compared actual AOG days with "order at removal minus lead P90" and reported -26 days avoided, which was an invalid comparator (the Gap policy orders ahead of removal from RUL forecasts). It now reports actual AOG days vs a reactive baseline (order only after failure, whole lead time is AOG) and states that it does NOT test the Gap policy. The day-by-day Gap-policy backtest now exists (below).

**Explainability**: permutation importance for rul (largest: s6, s1, s14) and LightGBM gain for supplier_ontime. Other models have no explainer.

## Phase 7 (quick-trained test world, generated data; small samples)

**Fault modes** (k-means on the mean regime-normalised sensor deviation over each engine's last 10 cycles; k chosen by silhouette, refused if silhouette < 0.25): k = 2, silhouette 0.51, bootstrap stability (Rand index) 1.00 on 32 engines. **But the clusters are 8 engines with all |z| < 0.75 (healthy-looking) and 24 engines with z up to +5.4 on s8, s10 and s2 (degraded).** That separates healthy from degraded, not fault type; the API flags it (`separates_degradation_only`) and the page says so. There are no fault-mode labels in the generator, so there is no accuracy metric. Unit tests: two separated blobs give k = 2; structureless noise gives k = 1.

**Lead-time drift** (PSI > 0.25 and KS p < 0.05/n; first 2/3 vs last 1/3 of each supplier's receipts): 0 of 14 suppliers with 24+ receipts flagged. Low power at this sample size.

**Expedite success** (learned air-mode lead distribution vs the need date): the P10 to P90 range covered only **48%** of 120 recent air shipments against a nominal 80%, so the model is **overconfident on air** and its success probability is too high. The page shows this coverage beside the number.

**Monsoon/cyclone season** (Oct to Dec vs other months, two-proportion z per mode): late rate 30% vs 26% (air, p 0.45), 17% vs 15% (road, p 0.65), 27% vs 24% (sea, p 0.58). **No significant effect; no seasonal adjustment is applied.** The calendar is synthetic.

**INR/USD exposure** (bootstrap VaR of open foreign-invoiced orders from generated FX returns; daily vol 0.33%): 95% 30-day VaR about 38,000 INR on 1.6 million INR exposed. The "foreign = USD-invoiced" rule and the FX series are assumptions/generated.

**Buy / hold / hedge** (expected cost of buying now, holding 14 days, or locking price; hedge fee 1.5% is an assumption): because the commodity forecaster does not beat a random walk (-1.8% skill), no price move is assumed and holding has no edge (recommended: buy now). A test enforces that hold is never recommended when the forecaster is uninformative.

**Repair vs buy** (right-censored lognormal repair time from the part's history + lead-time distribution; repair cost = 35% of unit cost is an assumption): in the test example buying (expected cost 43k, 14% late) beat repair (73k, 24% late). Output is only as good as the assumed repair cost.

**Transfer to rotables** (demand net pre-trained on 14 consumables, fine-tuned on 26 rotable removal series, 286 test windows): Poisson deviance fine-tuned 1.65, from scratch 1.03, TSB 4.74, zero-shot 10.4. **Transfer did not help; training from scratch won.** The page says so and forecasts with the baseline.

**Offline RL reorder policy** (fitted Q-iteration with a conservative penalty on logged weekly trajectories from a simulator fitted to the database; evaluated by fresh simulator rollouts on 12 held-out parts): simulated return learned -46.1, behaviour (s,S) -48.0, **tuned base-stock -15.6**, never order -214. **The learned policy does not beat a tuned base-stock rule** (difference -30.5, 95% CI +/-0.6). Its fitted-Q evaluation estimate (-12.3) was off from the true simulated return (-37.2) by 25, so off-policy evaluation was not reliable here. The tuned base-stock multiplier sat at the edge of its search grid (4.0), which suggests the stockout cost dominates. Quick-trained on 5.8k transitions; a longer run was not tried. The page tells the user to follow the base-stock column.

**Neural survival curves**: built in Phase 5 (survival net, C-index 0.93 on 4 test engines) and shown in Prognostics Lab.

**Not built as separate models** (descriptive/decision features over existing outputs): Daily Briefing (counts and values read from the database, no generated text), Order Window Timeline (computed from RUL and lead-time quantiles in `order_recs`), Anomaly Radar (ranking of the Phase 5 anomaly score), Negotiation Brief (assembled from should-cost, delivery record and quality reports; no generated prose).

## Phase 7 follow-up: lead-time recalibration and supplier similarity
**Lead-time P10-P90 recalibration** (per transport mode, scaled conformal widening of P10 and P90 around the unchanged median). *Frozen* version fitted on the validation slice (n=148): test coverage 73.0% -> 75.7% (air 77.6 -> 79.6%, road 63.0 -> 68.5%, sea 80.0 -> 80.0%). *Rolling* version, now used by the scorer: re-fitted from the latest 150 delivered shipments whenever new receipts arrive, because the shortfall was temporal drift (recent air shipments ran later than the older pattern). Out-of-sample backtest (fit on 120 shipments, score the next 120): coverage 74.2% (frozen) -> **78.3% (rolling)** against an 80% target; air 71.4 -> 78.6%, road 76.7 -> 81.4%, sea 74.3% unchanged. Limitations: the latest receipts were partly seen in training, so the rolling widening is a lower bound; road under-coverage on the frozen slice (63%) shows the MDN itself is miscalibrated for road. On the most recent 120 *air-only* receipts coverage is 62.5% (was 48%); the expedite panel shows this figure and the backtest beside the success probability.

**Supplier similarity** (the Phase 6 contrastive embeddings, now with a Supplier 360 panel): top-1 identification 0.29 vs chance 0.07; the panel states this and calls matches hints.

## Phase 8: selected upgrades (quick-trained test world, generated data; small samples)

**1. Decision-focused RUL** (LSTM trained directly on order-timing cost: late = AOG days at c_aog/7 per day, early = c_hold per day; cost ratio 0.014): test cost 2,315 vs 4,015 for the standard MSE model with its best constant shift (tuned on validation, -50 days), difference -1,700 +/- 58 (461 windows from 5 engines, so the interval understates uncertainty). Plain MSE model: 72,124 (late 91% of the time, which signals a systematic overestimate on the test engines). The DFL model was late 0% of the time: **at this cost ratio the optimum is to order very early, so the win is partly that DFL discovers a near-"order immediately" policy.** Registered as `rul_dfl`; the production RUL model is unchanged.

**2. Conformal risk control** on the trigger (loss = AOG *caused by waiting*, i.e. waited longer than the Gap allowed; AOG that occurs even when ordering immediately is excluded because no policy can prevent it): alpha 0.05 infeasible (no safe setting); alpha 0.10 -> test rate 2.6% +/- 3.6% (target 10%), mean wait 20.3 days; alpha 0.20 -> 5.3% +/- 5.0%, mean wait 27.9 days (n_cal 76, n_test 76). The guarantee holds in expectation under exchangeability; with 76 calibration points it is **conservative** (observed rates are well inside their targets). An earlier loss definition that counted unavoidable AOG made every alpha infeasible and was replaced.

**3-5. Joint decision engine, Pareto, counterfactuals** (Monte-Carlo scenarios: 1,200 RUL draws and learned lead-time draws, widened by the conformal factor; plans = supplier x feasible mode x wait in {0,3,7,14,21,30}; objective (1 - rho) E[cost] + rho CVaR95). Assumptions, all labelled: an AOG week costs c_aog scaled by criticality/5; freight is a fraction of price by mode; part mass 25 kg; emission factors and region distances. Tests enforce: higher risk aversion never worsens CVaR; a very high carbon price never raises emissions. Pareto: 20 policy points (5 risk weights x 4 concentration penalties), 4 on the efficient frontier. Counterfactual example: an "order now" decision flips only if the engine had 31 more days of life; no plausible change of lead time or AOG cost flipped it within the searched range. RUL is treated as days (as elsewhere in the app).

**6. Model governance:** 13 rules; 4 pass (quote ranker, DFL RUL, lead-time model, supplier embedding), 9 are gated (commodity, port, customs, should-cost, offline RL, rotable transfer, federated, anomaly detector, supplier reliability). Gating withholds the commodity forecast and overpayment flags and hides the alternative quote ranking; it never deletes a model. A snapshot can be recorded (audited) so changes between runs are visible.

**8. Adaptive conformal inference** (Gibbs-Candes, alpha 0.2, gamma 0.02, per transport mode; now the scorer's default): coverage on the latest 120 shipments 81.7% (target 80%) vs 74.2% frozen and 78.3% rolling. Live per-mode coverage: air 78.5%, road 81.1%, sea 78.2% (last 40: 80.0 / 82.5 / 72.5%). The interval is fitted on receipts partly seen in training, so it is a lower bound.

**11. C-MAPSS adapter:** parser, per-condition normalisation (k-means for FD002/FD004), 30-cycle windows with the RUL capped at 125, RMSE and NASA score, plus `scripts/benchmark_cmapss.py` and a Model Ops card. **Verified only on a synthetic file in the exact C-MAPSS format (RMSE below the mean baseline; malformed files raise an error). It has NOT been run on the real NASA download (no access from the build sandbox), so there are no real benchmark numbers.**

**17. Federated reliability** (FedAvg across three SIMULATED airlines, update clipping plus Gaussian noise, zCDP accounting at delta 1e-5): AUC federated with noise 0.45, without noise 0.48, local mean 0.49, pooled 0.48 (0.50 = chance). **No method has skill: late delivery is hardly predictable from these features, which matches the on-time reliability result.** Privacy sweep: noise multiplier 0.5 / 1 / 2 / 5 gives epsilon 50 / 20 / 8.8 / 3.2. With three participants these are weak privacy budgets; the page says so. The model is gated.

**18. Pooled spares** (Monte Carlo, Poisson demand over one turnaround, three simulated stations, lateral transfer costs 25% of a backorder): to reach a 90% no-backorder target, separate stocks need 3 spares vs 2 pooled (backorders 0.043 -> 0.016, 0.2 transfers per turnaround). Stations and their demand shares are simulated (engines split by id mod 3).

**19. Carbon:** kg CO2e per mode added to the mode recommender and the joint engine, with an optional carbon price. Emission factors, distances and part mass are labelled assumptions, so the numbers show relative differences between modes, not an inventory.


## Full-config training (not --quick), real C-MAPSS files present
One run, about 165 s on CPU, one seed. Production models only; numbers are on the generated world unless noted.
- **Life forecast (rul, LSTM chosen by grouped cross-validation, CV RMSE 23.2):** test RMSE 22.5 flights, MAE 17.2 (TCN 27.8, transformer 33.4). The label spread is 41.9, so it beats guessing the average. On the real NASA files the same family scores RMSE 15.2 / 14.3 / 14.5 / 15.6 (FD001-FD004, see PHASES.md).
- **Delivery-time model (leadtime_mdn):** the 10-90% range held 74.3% of the time (target 80%): slightly overconfident, as the live adaptive range panel also shows. Test NLL 0.30 vs 1.10 for a plain Gaussian.
- **Order trigger (trigger_gap):** raw upper-quantile calibration at 0.9 is only 0.67 before re-checking; the adaptive/conformal layer exists to correct this. Do not read the raw trigger as calibrated.
- **Supplier on-time (supplier_ontime):** AUC 0.61, Brier 0.1682 vs 0.1686 for the base rate: no real skill, so the app already hides it behind the validation gate. Customs delay model: skill -0.0002, also gated off.
- **Others with clear skill:** quote ranker NDCG@3 0.75 vs 0.38 price-only; tender win AUC 0.87; suspect part detector AUC 0.99 (generated patterns, BOOTSTRAP prior); rotable transfer pdev 0.97 fine-tuned vs 8.1 zero-shot.
- **Weak or negative:** offline RL return -60.6 vs -55.2 for the tuned (s,S) behaviour rule, so RL does not beat the simple rule (the app says so); port-delay model worse than a random walk (CRPS 0.266 vs 0.218).

## Gap-policy backtest, cost-aware (scripts/backtest_gap_policy.py, result api/data_public/backtest_gap_policy.json)
Replays 501 purchase orders of the 21 engines that were really removed in the simulated world. Each order is scored every 5 flights using only the readings available that day, each policy picks its order day, and the part arrives after the lead time that really happened for that order. Cost per order = 50,000 x days the aircraft waited + 100 x days the part sat waiting (the same per-day costs the trigger uses; part prices cancel out). Seeded; repeated runs identical.

| Policy | Orders that grounded an aircraft | Grounded days | Days a part waited | Ordered ahead (avg days) | Total cost |
|---|---|---|---|---|---|
| Learned Gap trigger (raw) | 23 | 267 | 19,195 | 62 | 15.3 M |
| Risk-controlled trigger, 10% allowed | 59 | 566 | 14,479 | 52 | 29.8 M |
| Risk-controlled trigger, 20% allowed | 138 | 1,215 | 10,071 | 42 | 61.8 M |
| Risk-controlled trigger, 5% allowed | no feasible setting | | | | |
| Simple rule: forecast life <= median lead | 370 | 5,278 | 1,598 | 17 | 264 M |
| Simple rule: forecast life <= 90th-percentile lead | 261 | 2,869 | 5,948 | 30 | 144 M |
| Tuned rule: forecast life <= 4 x 90th-percentile lead (multiple picked with hindsight on these orders) | 6 | 35 | 41,078 | 106 | 5.9 M |
| What actually happened | 77 | 1,394 | 34,540 | 90 | 73 M |
| Order only after failure | 501 | 12,031 | 0 | 0 | 602 M |

**What this does and does not show.**
- The learned trigger is far better than ordering late, than untuned simple rules and than what actually happened in the simulation.
- It is NOT better than a simple rule that simply orders much earlier. At the default costs (grounded day 50,000, held day 100) the tuned rule is cheaper (5.9 M vs 15.3 M). The learned policy wins only when holding a part costs more than about 530 per day (5x the default), or when a grounded day is cheap (50,000 / 10).
- Why: the raw trigger is too optimistic in the upper tail (calibration 0.67 at the 0.9 level; life forecast RMSE 22.5 flights), so 23 orders still ground an aircraft.
- Risk-controlled trigger (now replayed): it is NOT cheaper than the raw trigger. It orders about 10 days later at the 10% setting, so 59 orders ground an aircraft (11.8% of orders) instead of 23, and costs about twice as much; at 20% it is worse still, and 5% has no feasible setting. Its job is a stated limit on groundings caused by waiting, not minimum cost, and the replay's grounded-order count also includes groundings that happen even when ordering at once, so it is not the same number as the guarantee. It does not fix the weakness above.
- Run-to-run variation: the forecast samples randomly. Seeded runs are repeatable for the same code, but changing the code changed the simple-rule numbers by about 3% (for example 269 vs 261 grounded orders for the 90th-percentile rule). The ranking of policies did not change.
- The tuned rule's best multiple (4x) sits at the edge of the grid searched (1 to 4x), and it was chosen on the same orders it is scored on, so it favours the baseline; a larger grid could only make it look better.
- Limits: simulated data, only 21 removed engines (orders of one engine are not independent), the real lead time of each order is reused, one seed. Do not quote these costs as expected real savings.
- Wording to review: landing and app copy that says the app finds "the best day" to order should not be read as proven better than a tuned simple rule on this evidence.


## Governance on the full-config models (12 gated models, same world as the full-config run)
6 passed their checks (quote ranker, repairable-part transfer, cost-aware life forecast, engine health suite, delivery-time model, supplier similarity) and 6 were set aside (raw-material price forecast: +1.5% but too small to be sure it is real; port queue forecast -22.1%; customs delay model about 0%; should-cost 1.9% against the 2% needed; offline RL -48.4 against the tuned simple stock rule; shared supplier reliability 0.44 vs 0.54 for each airline alone). The quick-trained world passed 4 of 13. Reason texts now say when a small positive gain is still not trusted.

## Cost-aware life forecast (DFL) re-tested at higher holding costs (scripts/retest_dfl_cost_ratios.py, api/data_public/dfl_cost_ratio_test.json)
Earlier check was at a holding cost of 100 per day against 7,143 per grounded day, where ordering early is nearly free. Same data and split, only the holding cost changes (719 test windows):

| Holding cost per day | Standard forecast with tuned shift | Cost-aware forecast | Difference (95% range) | Too late (standard / cost-aware) |
|---|---|---|---|---|
| 100 | 4,667 | 3,656 | -1,011 (±297), better | 67% / 3% |
| 530 | 18,870 | 14,409 | -4,461 (±585), better | 67% / 5% |
| 1,000 | 31,137 | 24,140 | -6,997 (±898), better | 67% / 19% |
| 5,000 | 92,676 | 94,779 | +2,102 (±5,355), no gain | 67% / 61% |

The untuned standard forecast overestimates remaining life (too late 67% of the time), so a tuned shift is the fair comparison. The cost-aware forecast keeps a gain of about 22-24% up to 1,000 per day and loses it only when holding a part costs 70% as much as a grounded day (5,000 vs 7,143). Limits: one world, one seed, test windows from the same engines overlap, the cost model is an assumption.
