/** Plain names for the internal model ids shown in the model list. Unknown ids fall back to the id with underscores removed. */
const NAMES: Record<string, string> = {
  ad_encoder: "Safety-notice matcher", cert_ocr: "Certificate reader", commodity_nn: "Raw-material price forecast", copilot_retriever: "Assistant fact finder",
  customs_model: "Customs delay model", demand_nn: "Rarely used parts: demand forecast", federated_reliability: "Shared supplier reliability",
  health_suite: "Engine health suite", leadtime_mdn: "Delivery-time model", link_sage: "Hidden-link finder", offline_rl: "Learned ordering rule",
  port_nn: "Port queue forecast", quote_ranker: "Quote ranker", rfq_tagger: "Quote-request reader", rotable_transfer: "Repairable parts: demand forecast",
  rul: "Life forecast (in use)", rul_cv: "Life forecast: method comparison", rul_lstm: "Life forecast: sequence model", rul_tcn: "Life forecast: convolution model",
  rul_transformer: "Life forecast: attention model", rul_dfl: "Cost-aware life forecast", sdr_classifier: "Defect-report sorter", should_cost: "What a part should cost",
  supplier_embedding: "Supplier similarity", supplier_ontime: "Supplier on-time model", suspect_detector: "Suspect-part detector", tender_win: "Price needed to win a tender",
  trigger_gap: "Order-timing model",
};
export const modelLabel = (id: string) => NAMES[id] ?? id.replace(/_/g, " ");
