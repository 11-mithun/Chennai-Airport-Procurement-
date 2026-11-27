# Features (60) and the user action behind each
**Core 45 (3/page).** Each writes to SQLite and updates live.
1 Command Center: Risk Index, AOG Forecast, Order-Now Queue (approve/defer/reject/split)
2 Fleet Health: RUL Board, Health Index, Regime Clustering (tag shop visit)
3 Prognostics Lab: Model Arena, Uncertainty, Attention Explorer (pick model/window, train)
4 Trigger Engine: Optimal Order Date, Cost-Sensitive Trigger, SHAP Reasons (set cost preference, place PO)
5 Lead-Time: Distribution, Delay Cause, Chennai Dwell Time (log receipt)
6 Supplier 360: Reliability, Embeddings, Alternate Ranker (shortlist/switch)
7 Network: Dependency Explorer, Hidden Links, SPOF Finder (confirm/reject links = labels)
8 Quality: SDR Classifier, Quality Index, AD-to-Inventory Matcher (paste report)
9 Inventory: Rotable Turnaround, Intermittent Demand, Interchangeability (issue/receive)
10 Price: Commodity Forecast, Should-Cost, Overpayment Detector (enter attributes)
11 Tender/RFQ: RFQ Parser, Award Price/Win, Quote Ranker (paste RFQ, add quotes)
12 Logistics: Port Congestion, Customs Time, Mode Recommender (enter shipment)
13 Compliance: Certificate OCR, Suspect Part Detector, Traceability Graph (upload cert)
14 Model Ops: Registry, Explainability Hub, Drift Retraining (promote/rollback/retrain)
15 Copilot: RAG Copilot, Buyer Brief, Backtested Impact Ledger (ask/generate/replay)
**Standard 10:** Anomaly Radar, Daily Briefing, Fault-Mode Classifier, Order Window Timeline, Lead-Time Drift, Expedite Success, Risk Propagation, Repair-vs-Buy, Buy/Hold/Hedge, INR/USD Exposure.
**Stretch 5:** Neural Survival Curves, Offline RL Reorder Policy, Transfer to Rotables, Monsoon/Cyclone Delay, Negotiation Brief.
Cross-cutting: Part Passport, Horizon Ribbon, Time Scrubber, Cmd+K, role-aware UI.

## Where the Standard and Stretch features live (Phase 7)
| Feature | Page | Notes |
|---|---|---|
| Anomaly Radar | Fleet Health | ranks the Phase 5 anomaly score; false-alarm rate above target |
| Daily Briefing | Command Center | stored counts/values only |
| Fault-Mode Classifier | Fleet Health | unsupervised discovery; separates healthy vs degraded here |
| Order Window Timeline | Trigger Engine | from RUL and lead quantiles |
| Lead-Time Drift | Lead Time | PSI + KS per supplier |
| Expedite Success | Lead Time | air model overconfident (48% coverage vs 80%) |
| Risk Propagation | Network Graph (SPOF Finder) | built in Phase 6 |
| Repair-vs-Buy | Inventory | repair cost is an assumption |
| Buy/Hold/Hedge | Price | hold has no edge while the forecaster is uninformative |
| INR/USD Exposure | Price | generated FX series; USD-invoiced assumption |
| Neural Survival Curves | Prognostics Lab | built in Phase 5 |
| Offline RL Reorder Policy | Trigger Engine | does not beat tuned base-stock |
| Transfer to Rotables | Inventory | did not help |
| Monsoon/Cyclone Delay | Lead Time | no significant effect found |
| Negotiation Brief | Tender/RFQ | assembled facts, no generated prose |

## Phase 8 additions (selected upgrades)
| Upgrade | Where |
|---|---|
| Decision-focused RUL | Trigger Engine (risk-control panel) and Model Ops registry |
| Conformal risk control | Trigger Engine |
| Joint decision engine, Pareto slider, counterfactuals | Trigger Engine |
| Self-governing registry (gating) | Model Ops |
| Adaptive conformal coverage | Lead Time |
| Real C-MAPSS benchmark | Model Ops (needs the real files) |
| Federated supplier reliability | Supplier 360 |
| Pooled spares with lateral transfers | Inventory |
| Carbon in mode choice | Logistics and the joint engine |


## Workspace features (airline, dashboard, catalog, requests, accounts)
- **Airline & fleet:** airline name, IATA/ICAO, base and registration prefix; how many aircraft of each of 11 types; every tracked engine is fitted to an aircraft (two per aircraft) and the registration shows on engine cards and the dashboard.
- **Dashboard overview:** welcome band, colour-coded tiles, top-3 focus orders with the reason, task list (add, tick, delete), coming up in 7 days, done today, what to look at next.
- **Parts catalog:** 40 demo parts in 12 categories (tyres & wheels, brakes, turbine & blades, engine sensors, flight sensors & probes, hydraulics, avionics, landing gear, fuel system, electrical & lighting, APU & air systems, cabin & safety); search, category filter, editable stock with low-stock flags, add your own parts.
- **Purchase requests:** raise a request from the catalog; open -> approved -> ordered -> received (received adds to stock); rejected and cancelled end it.
- **Dropdowns instead of id boxes:** part, repairable part, supplier and purchase order pickers (repairable-parts features list only repairable parts).
- **Accounts without the terminal:** local demo account on first run, login hint and one-click sign in, in-app team management, production mode with environment-variable admin.
