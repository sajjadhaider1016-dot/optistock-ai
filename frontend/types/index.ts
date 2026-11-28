export interface User {
  id: number;
  email: string;
  full_name: string;
  role: "owner" | "analyst" | "viewer" | "demo";
  organization: { id: number; name: string; is_demo: boolean; currency?: string; active_dataset_currency?: string; active_dataset_id: number | null; purchasing_budget: number | null; storage_capacity: number | null };
}

export interface Product {
  id: number; sku: string; description: string; dataset_id: number;
  unit_cost: number; ordering_cost: number; holding_rate_annual: number; holding_cost_annual: number;
  shortage_cost: number; lead_time_days: number; lead_time_std_days: number; moq: number; pack_size: number;
  unit_volume: number; service_level: number; demand_class: string; total_units: number; mean_daily: number;
  std_daily: number; zero_share: number; params_assumed: boolean;
}

export interface Plan {
  product_id: number; sku: string; description: string; method: string; model: string | null;
  service_level: number; z: number; lead_time_days: number; lead_time_std_days: number;
  on_hand: number; on_order: number; backorders: number; inventory_position: number; as_of: string;
  mean_daily_demand: number; historical_mean_daily: number; sigma_daily: number; sigma_basis: string;
  forecast_mae: number | null; safety_stock_method?: "empirical" | "normal"; lead_time_demand: number; safety_stock: number; reorder_point: number; eoq: number;
  recommended_qty: number; unconstrained_qty: number; reorder_triggered: boolean; status: "reorder" | "watch" | "ok" | "error";
  expected_arrival: string | null; order_cost_estimate: number;
  expected_annual_cost: { ordering: number; holding: number; shortage: number; purchase: number; total_excl_purchase: number; total: number };
  expected_fill_rate: number | null; days_of_cover: number | null; inventory_value: number;
  explanation: string[]; binding_constraints: string[]; warnings: string[];
  assumed_parameters: boolean; assumed_inventory: boolean;
  costs: { unit_cost: number; ordering_cost: number; holding_cost_annual: number; shortage_cost: number };
}

export interface Metrics { mae: number | null; rmse: number | null; wape: number | null; bias: number | null; mase: number | null; n_folds?: number; n_points?: number }

export interface ForecastResult {
  run_id: number; product: { id: number; sku: string; description: string };
  history: { date: string; quantity: number }[];
  model: string; model_label: string; model_description: string; horizon: number; interval_level: number; interval_method: string;
  training_period: { start: string; end: string; days: number };
  evaluation: null | { scheme: string; start: string; end: string; metrics: Metrics; baselines: Record<string, Metrics>;
    calibration: { nominal: number; empirical: number | null; n_eval_points?: number; method?: string; note?: string } | null; error_distribution: number[] };
  backtest: { date: string; actual: number; forecast: number; fold_origin: number }[];
  forecast: { date: string; point: number; lower: number | null; upper: number | null }[];
  comparison: CompareRow[] | null; warnings: string[];
}

export interface CompareRow { model: string; label: string; status: string; reason?: string; mae?: number; rmse?: number; wape?: number | null; bias?: number | null; mase?: number | null }

export interface SimMetrics {
  total_cost: number; ordering_cost: number; holding_cost: number; shortage_cost: number; purchase_cost_reported_separately: number;
  average_inventory: number; initial_inventory: number; ending_inventory: number; total_demand: number; fulfilled_demand: number;
  unmet_demand: number; fill_rate: number; cycle_service_level: number; replenishment_cycles: number; stockout_days: number;
  stockout_events: number; number_of_orders: number; ordered_units: number; days: number;
}

export interface TrajPoint { day: number; date: string; demand: number; on_hand_start: number; on_hand_end: number; fulfilled: number; unmet: number; backlog: number; inventory_position: number; reorder_point: number | null; order_qty: number; arrived: number }

export interface PolicyResult { policy: string; label: string; metrics: SimMetrics; params: Record<string, unknown>; trajectory: TrajPoint[] }

export interface SimResult {
  run_id: number; label: string; config: Record<string, unknown>; train_period: { start: string; end: string };
  test_period: { start: string; end: string; days: number }; lead_time_draws: number[]; policies: PolicyResult[]; fairness: string; demand_source: string;
}

export interface Dataset { id: number; name: string; source: string; source_detail: string; filename: string | null; status: string; n_products: number; start_date: string | null; end_date: string | null; version: string; currency?: string; created_at: string; is_active: boolean; quality_report?: QualityReport; column_mapping?: Record<string, string | null> }

export interface QualityReport {
  rows_total: number; rows_used: number; flag_counts: Record<string, number>; column_mapping: Record<string, string | null>;
  missing_values: Record<string, number>; cancelled_units: number; date_range: { start: string; end: string; days: number } | null;
  products: number; products_imported?: number; product_limit?: number; demand_classes?: Record<string, number>; warnings?: string[];
  calendar_days_without_any_sales?: number; assumptions?: Record<string, string>; decisions?: string; source?: string; license?: string; doi?: string;
}
