# Data and ML (Phases 2-3)
## Principles
No Hugging Face, no pretrained weights, no external APIs. Everything trained from scratch locally; every row carries `source` (`generated`/`user`/`model`). No rule-based or hard-coded decisions: thresholds are learned or user-tuned costs fed to learned models.
## Data layers
1. Public (user downloads once with `scripts/fetch_public.*`): NASA C-MAPSS, FAA SDR/ADs, UN Comtrade, FRED/LME-style price series. The builder cannot assume sandbox internet access.
2. Chennai context: DGCA CAR-145 AMO list, AS9100 holders, Tamil Nadu defence corridor nodes, Chennai air/sea cargo, Open-Meteo weather. Verify before naming.
3. Generated ledger: conditional VAE/diffusion for tabular POs/GRNs/quotes/shipments; sequence generator for sensor cycles (C-MAPSS dynamics); small LM for SDR/RFQ text. Runs from the one-time start control.
## Models (all from scratch)
RUL (LSTM/TCN/Transformer + MC-dropout + conformal), health-index VAE, regime clustering, lead-time mixture density net, delay-cause classifier, change-point detector, trigger (quantile net + cost-sensitive GBM, SHAP), supplier survival net, contrastive supplier embeddings, LambdaRank alternates, GraphSAGE/GAT link prediction, SDR text classifier (local SentencePiece), dual-encoder matcher, DeepAR-style demand, N-HiTS-style commodity forecast, should-cost MLP/GBM, BiLSTM-CRF RFQ tagger, CRNN-CTC certificate OCR (synthetic layouts), drift tests, retrieval copilot with small decoder.
## Honest limits
Copilot is narrow (strong retrieval with citations, weak open chat). OCR works on the synthetic layout family. Models learn their generator; calibrate generators to real distributions and say so in interviews.
## Pipeline contract
raw -> features -> train (seeded, logged to MLflow file store) -> evaluate (holdout + backtest) -> register (`model_registry`) -> score (event-driven) -> monitor (drift) -> retrain (admin/planner action). Each stage has a test.

## Phase 2 as built (what is learned vs what is a prior)
**Learned by fitting (numpy, from scratch):** lifetime distribution (lognormal MLE), mean degradation curve per sensor vs normalised life, engine-to-engine offset covariance, within-engine VAR(1) residual dynamics with learned innovation covariance, operating-regime GMM (EM), supplier population as class-conditional GMMs per region, commodity mean-reversion (OU) parameters from AR(1) regression.
**Prior (not learned):** if `api/data_public/train_FD00x.txt` (NASA C-MAPSS) is absent, the fitting corpus is a documented *bootstrap prior* (Wiener-style degradation, region lead-time priors, OU price priors) and `runtime_state.corpus` says `bootstrap`. Drop real C-MAPSS files in and the sensor generator fits to them automatically. Supplier and price corpora stay bootstrap until real CSV loaders are added (Phase 3+).
**Ground truth hiding:** `engines.fail_cycle`, `suppliers.gen_*` and `shipments.gen_actual_day/gen_cause` are generator-private. Receipts and outcomes appear only on delivery (tested: no receipt for in-transit shipments). The API must never expose `gen_*`/`fail_cycle`; models use `fail_cycle` only to build RUL training labels offline.
**Honest limit:** the lead-time and delay process is itself a parametric generator whose supplier parameters are sampled from learned mixtures; Phase 3 models will learn *that* world. Say so in interviews.
Virtual clock: 1 tick = 1 day = 1 flight cycle per active engine; failed engines are replaced automatically.

## Phase 3 as built
See `docs/MODEL_REPORT.md` for results and caveats. Added to the world in Phase 3: hidden multi-tier `supplier_links` (70% observed), `sdr_reports` text (bootstrap lexicon generator with 25%+25% label noise), `suppliers.gen_defect_p`. Not built: survival net, offline RL, transfer to rotables, CRNN-CTC OCR, BiLSTM-CRF RFQ tagger, DeepAR/N-HiTS forecasters, drift tests (scheduled for Phases 4-7; stretch where marked).
