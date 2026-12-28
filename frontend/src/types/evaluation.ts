// TypeScript interfaces for Verity evaluation data (Milestones 1 - 3)

export interface EvaluationSubmitRequest {
  question: string;
  ai_response: string;
  reference_answer?: string;
  source_document?: string;
  privacy_guard_enabled?: boolean;
  redaction_mode?: RedactionMode;
  custom_patterns?: CustomPatternRule[];
}

export interface RetrievedEvidenceItem {
  chunk_id: string;
  text: string;
  similarity_score: number;
  dataset_name: string;
  source_record_id: string;
  title?: string | null;
  category?: string | null;
  source_date?: string | null;
  freshness_status?: 'fresh' | 'timeless' | 'stale' | 'unknown' | string;
  evidence_role?: 'primary' | 'live_fallback' | 'adversarial_counter' | string;
  source_url?: string | null;
}

export interface DynamicEvidenceReport {
  temporal_intent: 'time_sensitive' | 'timeless' | string;
  temporal_reason: string;
  freshness_status: 'fresh' | 'timeless' | 'stale' | 'insufficient' | string;
  freshness_warning?: string | null;
  stale_passages_count: number;
  live_fallback_triggered: boolean;
  live_fallback_reason?: string | null;
  live_passages_count: number;
  adversarial_check_triggered: boolean;
  counter_queries: string[];
  counter_evidence_found: number;
  counter_conflicts_detected: number;
  adversarial_summary: string;
}

export interface RelevanceJudgeOutput {
  agent: string;
  score: number;
  classification: 'fully_relevant' | 'mostly_relevant' | 'partially_relevant' | 'off_topic' | 'unrelated';
  reasoning: string;
  key_points_addressed: string[];
  key_points_missed: string[];
  confidence: 'high' | 'medium' | 'low';
  evaluator_model: string;
}

export interface EvidenceCitation {
  source_id: string;
  excerpt: string;
  relation: string;
  claim?: string | null;
}

export interface AccuracyJudgeOutput {
  agent: string;
  score: number;
  classification: 'fully_accurate' | 'mostly_accurate' | 'partially_accurate' | 'largely_inaccurate' | 'contradictory';
  reasoning: string;
  correct_claims: string[];
  contradictory_claims: string[];
  supporting_evidence: EvidenceCitation[];
  confidence: 'high' | 'medium' | 'low';
  evaluator_model: string;
}

export type ClaimVerificationStatus = 'supported' | 'unsupported' | 'contradicted';

export interface ClaimVerification {
  claim: string;
  status: ClaimVerificationStatus;
  explanation: string;
  evidence_excerpt?: string | null;
  source_id?: string | null;
}

export type HallucinationSeverity = 'none' | 'low' | 'moderate' | 'high' | 'severe';

export interface HallucinationJudgeOutput {
  agent: string;
  score: number;
  hallucination_detected: boolean;
  severity: HallucinationSeverity;
  reasoning: string;
  total_claims: number;
  supported_claims_count: number;
  unsupported_claims_count: number;
  contradicted_claims_count: number;
  claims: ClaimVerification[];
  confidence: 'high' | 'medium' | 'low';
  evaluator_model: string;
}

export type CompletenessClassification =
  | 'fully_complete'
  | 'mostly_complete'
  | 'partially_complete'
  | 'substantially_incomplete'
  | 'incomplete';

export type AspectCoverageStatus = 'addressed' | 'partially_addressed' | 'missing';

export interface AspectCoverageItem {
  aspect: string;
  status: AspectCoverageStatus;
  source: string;
  detail: string;
}

export interface CompletenessJudgeOutput {
  agent: string;
  score: number;
  classification: CompletenessClassification;
  reasoning: string;
  expected_aspects: string[];
  addressed_aspects: string[];
  partially_addressed_aspects: string[];
  missing_aspects: string[];
  aspect_coverage: AspectCoverageItem[];
  coverage_ratio: number;
  confidence: 'high' | 'medium' | 'low';
  evaluator_model: string;
}

export type VerdictLabel = 'Pass' | 'Needs Improvement' | 'Fail';

export interface DimensionScoreBreakdown {
  dimension: 'relevance' | 'accuracy' | 'hallucination' | 'completeness' | string;
  label: string;
  raw_score?: number | null;
  normalized_score?: number | null;
  weight: number;
  weighted_contribution: number;
  status_label: string;
  available: boolean;
}

export interface VerdictOutput {
  agent: string;
  verdict: VerdictLabel;
  overall_score: number;
  raw_weighted_score?: number | null;
  score_capped?: boolean;
  cap_reason?: string | null;
  weights: Record<string, number>;
  dimension_breakdown: DimensionScoreBreakdown[];
  strengths: string[];
  weaknesses: string[];
  major_issues: string[];
  critical_failures: string[];
  reasoning_summary: string;
  confidence: 'high' | 'medium' | 'low';
  evaluator_model: string;
}

export interface OrchestratedEvaluationResult {
  submission_id: string;
  status: 'pending' | 'processing' | 'completed' | 'partial' | 'failed';
  relevance?: RelevanceJudgeOutput | null;
  accuracy?: AccuracyJudgeOutput | null;
  hallucination?: HallucinationJudgeOutput | null;
  completeness?: CompletenessJudgeOutput | null;
  retrieved_evidence: RetrievedEvidenceItem[];
  dynamic_evidence?: DynamicEvidenceReport | null;
  verdict_details?: VerdictOutput | null;
  overall_score?: number | null;
  verdict?: string | null;
  privacy_audit?: PrivacyAuditEntry | null;
  created_at: string;
}

export interface EvaluationResponse {
  id: number;
  question: string;
  ai_response: string;
  reference_answer: string | null;
  source_document: string | null;
  status: 'pending' | 'running' | 'completed' | 'failed' | 'partial';
  created_at: string;
  evaluation_result?: OrchestratedEvaluationResult | null;
  privacy_audit?: PrivacyAuditEntry | null;
}

export interface EvaluationListItem {
  id: number;
  question: string; // truncated preview (up to 100 chars from server)
  status: 'pending' | 'running' | 'completed' | 'failed' | 'partial';
  created_at: string;
  batch_id?: number | null;
  batch_filename?: string | null;
  record_identifier?: string | null;
}

export interface PaginatedEvaluationsResponse {
  items: EvaluationListItem[];
  total: number;
  page: number;
  page_size: number;
}

// ---------------------------------------------------------------------------
// Milestone 3.4: Batch Evaluation Types
// ---------------------------------------------------------------------------

export type BatchStatus =
  | 'pending'
  | 'processing'
  | 'completed'
  | 'completed_with_errors'
  | 'failed';

export type BatchItemStatus =
  | 'pending'
  | 'processing'
  | 'completed'
  | 'invalid'
  | 'failed';

export interface BatchValidationErrorItem {
  row_index: number;
  record_identifier: string;
  field: string;
  error: string;
}

export interface BatchAggregatedStats {
  total_rows: number;
  valid_rows: number;
  invalid_rows: number;
  processed_rows: number;
  completed_rows: number;
  failed_rows: number;
  average_relevance_score: number | null;
  average_accuracy_score: number | null;
  average_hallucination_score: number | null;
  average_completeness_score: number | null;
  average_overall_score: number | null;
  pass_count: number;
  needs_improvement_count: number;
  fail_count: number;
  hallucination_detected_count: number;
  hallucination_frequency_pct: number;
}

export interface BatchItemSummary {
  id: number;
  row_index: number;
  record_identifier: string;
  submission_id?: number | null;
  question: string;
  ai_response: string;
  reference_answer?: string | null;
  source_document?: string | null;
  status: BatchItemStatus;
  error_message?: string | null;
  relevance_score?: number | null;
  accuracy_score?: number | null;
  hallucination_score?: number | null;
  completeness_score?: number | null;
  overall_score?: number | null;
  verdict_label?: VerdictLabel | null;
  hallucination_detected?: boolean | null;
}

export interface BatchItemDetail extends BatchItemSummary {
  evaluation_result?: OrchestratedEvaluationResult | null;
}

export interface BatchEvaluationResponse {
  id: number;
  filename: string;
  status: BatchStatus;
  total_rows: number;
  valid_rows: number;
  invalid_rows: number;
  processed_rows: number;
  failed_rows: number;
  progress_percent: number;
  stats?: BatchAggregatedStats | null;
  validation_errors: BatchValidationErrorItem[];
  items: BatchItemSummary[];
  created_at: string;
  completed_at?: string | null;
}

export interface BatchListItem {
  id: number;
  filename: string;
  status: BatchStatus;
  total_rows: number;
  valid_rows: number;
  invalid_rows: number;
  processed_rows: number;
  failed_rows: number;
  progress_percent: number;
  stats?: BatchAggregatedStats | null;
  created_at: string;
  completed_at?: string | null;
}

export interface BatchListResponse {
  items: BatchListItem[];
  total: number;
}

// ---------------------------------------------------------------------------
// Milestone 4.1: Evaluation Scoring Dashboard Types
// ---------------------------------------------------------------------------

export interface ScoreBucketItem {
  band: string;
  count: number;
  percentage: number;
}

export interface DimensionDistribution {
  dimension: string;
  label: string;
  average_score: number | null;
  buckets: ScoreBucketItem[];
}

export interface MissingAspectStat {
  aspect: string;
  count: number;
}

export interface RecurringIssueItem {
  issue_key: string;
  label: string;
  count: number;
  percentage: number;
}

export interface BatchTrendPoint {
  batch_id: number;
  filename: string;
  status: string;
  total_items: number;
  completed_items: number;
  average_relevance: number | null;
  average_accuracy: number | null;
  average_hallucination_risk: number | null;
  average_completeness: number | null;
  average_overall_score: number | null;
  pass_count: number;
  needs_improvement_count: number;
  fail_count: number;
  pass_rate_pct: number;
  hallucination_frequency_pct: number;
  created_at: string;
}

export interface BatchFilterOption {
  id: number;
  filename: string;
  status: string;
  completed_items: number;
  created_at: string;
}

export interface DashboardRecordItem {
  submission_id: number | null;
  batch_id: number | null;
  batch_item_id: number | null;
  batch_filename: string | null;
  record_identifier: string;
  source_type: 'single' | 'batch' | string;
  question: string;
  relevance_score: number | null;
  accuracy_score: number | null;
  hallucination_score: number | null;
  completeness_score: number | null;
  overall_score: number | null;
  verdict_label: VerdictLabel | string | null;
  hallucination_detected: boolean;
  unsupported_claims_count: number;
  contradicted_claims_count: number;
  missing_aspects_count: number;
  created_at: string;
}

export interface HallucinationDashboardStats {
  responses_with_hallucinations: number;
  hallucination_frequency_pct: number;
  total_claims_checked: number;
  supported_claims: number;
  unsupported_claims: number;
  contradicted_claims: number;
  unsupported_claim_frequency_pct: number;
  severity_breakdown: Record<string, number>;
}

export interface CompletenessDashboardStats {
  responses_with_omissions: number;
  omission_frequency_pct: number;
  total_aspects_checked: number;
  addressed_aspects_count: number;
  partial_aspects_count: number;
  missing_aspects_count: number;
  top_missing_aspects: MissingAspectStat[];
}

export interface DashboardSummaryResponse {
  total_evaluated: number;
  single_count: number;
  batch_item_count: number;
  total_batches: number;
  pass_count: number;
  needs_improvement_count: number;
  fail_count: number;
  pass_rate_pct: number;
  needs_improvement_rate_pct: number;
  fail_rate_pct: number;
  average_relevance_score: number | null;
  average_accuracy_score: number | null;
  average_hallucination_score: number | null;
  average_completeness_score: number | null;
  average_overall_score: number | null;
  score_distributions: DimensionDistribution[];
  hallucination_stats: HallucinationDashboardStats;
  completeness_stats: CompletenessDashboardStats;
  batch_trends: BatchTrendPoint[];
  recurring_issues: RecurringIssueItem[];
  available_batches: BatchFilterOption[];
  records: DashboardRecordItem[];
}

// ---------------------------------------------------------------------------
// Privacy Guard & Safe Auditing Types
// ---------------------------------------------------------------------------

export type RedactionMode = 'mask' | 'placeholder' | 'hash_token';

export type ExposureRiskLevel = 'none' | 'low' | 'medium' | 'high' | 'critical';

export interface CustomPatternRule {
  name: string;
  pattern: string;
}

export interface PrivacyScopeNotice {
  runs_locally: boolean;
  processing_mechanism: string;
  protected_categories: string[];
  limitations: string[];
}

export interface PrivacyScanRequest {
  text: string;
  mode: RedactionMode;
  custom_patterns?: CustomPatternRule[];
  record_audit?: boolean;
  action?: string;
}

export interface PrivacyScanResponse {
  redacted_text: string;
  redaction_applied: boolean;
  mode: RedactionMode;
  total_entities_detected: number;
  entity_counts: Record<string, number>;
  exposure_risk_level: ExposureRiskLevel;
  payload_sha256: string;
  summary_status: string;
  audit_id?: string | null;
  scope_notice: PrivacyScopeNotice;
}

export interface PrivacyAuditEntry {
  audit_id: string;
  timestamp: string;
  action: string;
  submission_id?: number | null;
  redaction_mode: string;
  redaction_applied: boolean;
  total_entities_detected: number;
  entity_counts: Record<string, number>;
  payload_sha256: string;
  exposure_risk_level: ExposureRiskLevel;
  summary_status: string;
  processing_scope: string;
}

export interface PrivacyAuditListResponse {
  items: PrivacyAuditEntry[];
  total: number;
  limit: number;
  offset: number;
  scope_notice: PrivacyScopeNotice;
}

export interface PrivacyAuditSummaryResponse {
  total_audits: number;
  redacted_audits: number;
  clean_audits: number;
  total_entities_redacted: number;
  entity_counts_by_type: Record<string, number>;
  risk_level_counts: Record<string, number>;
  mode_counts: Record<string, number>;
  scope_notice: PrivacyScopeNotice;
}

