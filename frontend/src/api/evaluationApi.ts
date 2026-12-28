import axios, { AxiosError } from 'axios';
import type {
  EvaluationSubmitRequest,
  EvaluationResponse,
  PaginatedEvaluationsResponse,
  OrchestratedEvaluationResult,
  BatchEvaluationResponse,
  BatchListResponse,
  BatchItemDetail,
  DashboardSummaryResponse,
  PrivacyScanRequest,
  PrivacyScanResponse,
  PrivacyAuditListResponse,
  PrivacyAuditSummaryResponse,
  PrivacyAuditEntry,
} from '../types/evaluation';

// Base URL comes from the Vite environment variable (set in .env.local)
const BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';

const api = axios.create({
  baseURL: BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
});

/**
 * Submit a new evaluation request to the backend.
 * POST /api/v1/evaluations/
 */
export async function submitEvaluation(
  data: EvaluationSubmitRequest
): Promise<EvaluationResponse> {
  const response = await api.post<EvaluationResponse>('/api/v1/evaluations/', data);
  return response.data;
}

/**
 * Fetch a single evaluation submission by ID.
 * GET /api/v1/evaluations/{id}
 */
export async function getEvaluation(id: number): Promise<EvaluationResponse> {
  const response = await api.get<EvaluationResponse>(`/api/v1/evaluations/${id}`);
  return response.data;
}

/**
 * List evaluation submissions with optional pagination.
 * GET /api/v1/evaluations/?page={page}&page_size={pageSize}
 */
export async function listEvaluations(
  page: number = 1,
  pageSize: number = 10
): Promise<PaginatedEvaluationsResponse> {
  const response = await api.get<PaginatedEvaluationsResponse>('/api/v1/evaluations/', {
    params: { page, page_size: pageSize },
  });
  return response.data;
}

/**
 * Delete a single evaluation submission by ID.
 * DELETE /api/v1/evaluations/{id}
 */
export async function deleteEvaluation(id: number): Promise<void> {
  await api.delete(`/api/v1/evaluations/${id}`);
}

/**
 * Delete a batch evaluation run and its linked submissions.
 * DELETE /api/v1/batch/{batchId}
 */
export async function deleteBatch(batchId: number): Promise<void> {
  await api.delete(`/api/v1/batch/${batchId}`);
}

/**
 * Run multi-agent evaluation on a stored submission.
 * POST /api/v1/judge/submissions/{id}/evaluate
 */
export async function runSubmissionEvaluation(
  id: number
): Promise<OrchestratedEvaluationResult> {
  const response = await api.post<OrchestratedEvaluationResult>(
    `/api/v1/judge/submissions/${id}/evaluate`
  );
  return response.data;
}

// ---------------------------------------------------------------------------
// Milestone 3.4: Batch Evaluation API
// ---------------------------------------------------------------------------

/**
 * Upload a CSV file of Q&A pairs for automated batch evaluation.
 * POST /api/v1/batch/upload
 */
export async function uploadBatchCsv(file: File): Promise<BatchEvaluationResponse> {
  const formData = new FormData();
  formData.append('file', file);
  const response = await api.post<BatchEvaluationResponse>('/api/v1/batch/upload', formData, {
    headers: {
      'Content-Type': 'multipart/form-data',
    },
  });
  return response.data;
}

/**
 * List historical and active batch evaluation runs.
 * GET /api/v1/batch/
 */
export async function listBatches(limit: number = 20): Promise<BatchListResponse> {
  const response = await api.get<BatchListResponse>('/api/v1/batch/', {
    params: { limit },
  });
  return response.data;
}

/**
 * Fetch status, live progress, stats, and row results for a batch evaluation run.
 * GET /api/v1/batch/{batchId}
 */
export async function getBatch(batchId: number): Promise<BatchEvaluationResponse> {
  const response = await api.get<BatchEvaluationResponse>(`/api/v1/batch/${batchId}`);
  return response.data;
}

/**
 * Fetch detailed multi-agent evaluation results for a single batch row.
 * GET /api/v1/batch/{batchId}/items/{itemId}
 */
export async function getBatchItemDetail(
  batchId: number,
  itemId: number
): Promise<BatchItemDetail> {
  const response = await api.get<BatchItemDetail>(`/api/v1/batch/${batchId}/items/${itemId}`);
  return response.data;
}

/**
 * URL to download the sample CSV input template.
 */
export function getBatchTemplateUrl(): string {
  return `${BASE_URL}/api/v1/batch/template`;
}

/**
 * URL to download a structured PDF report for a batch run.
 */
export function getBatchPdfUrl(batchId: number): string {
  return `${BASE_URL}/api/v1/batch/${batchId}/export/pdf`;
}

/**
 * URL to download a structured PDF report for a single evaluation submission.
 */
export function getSubmissionPdfUrl(submissionId: number | string): string {
  return `${BASE_URL}/api/v1/evaluations/${submissionId}/export/pdf`;
}

export interface DashboardFilterParams {
  scope?: 'all' | 'single' | 'batch';
  batch_id?: number;
  verdict?: string;
  min_score?: number;
  max_score?: number;
  hallucination_only?: boolean;
}

/**
 * Fetch aggregated Evaluation Scoring Dashboard metrics.
 * GET /api/v1/dashboard/summary
 */
export async function getDashboardSummary(
  filters: DashboardFilterParams = {}
): Promise<DashboardSummaryResponse> {
  const response = await api.get<DashboardSummaryResponse>('/api/v1/dashboard/summary', {
    params: filters,
  });
  return response.data;
}

// ---------------------------------------------------------------------------
// Privacy Guard & Safe Auditing API
// ---------------------------------------------------------------------------

/**
 * Scan and redact text locally via Privacy Guard.
 * POST /api/v1/privacy/scan
 */
export async function scanPrivacyText(
  payload: PrivacyScanRequest
): Promise<PrivacyScanResponse> {
  const response = await api.post<PrivacyScanResponse>('/api/v1/privacy/scan', payload);
  return response.data;
}

/**
 * List privacy-preserving audit entries (newest first).
 * GET /api/v1/privacy/audits
 */
export async function listPrivacyAudits(params?: {
  limit?: number;
  offset?: number;
  action?: string;
  risk_level?: string;
}): Promise<PrivacyAuditListResponse> {
  const response = await api.get<PrivacyAuditListResponse>('/api/v1/privacy/audits', {
    params,
  });
  return response.data;
}

/**
 * Fetch aggregate safe auditing metrics.
 * GET /api/v1/privacy/audits/summary
 */
export async function getPrivacyAuditSummary(): Promise<PrivacyAuditSummaryResponse> {
  const response = await api.get<PrivacyAuditSummaryResponse>('/api/v1/privacy/audits/summary');
  return response.data;
}

/**
 * Fetch a single safe audit entry by audit_id.
 * GET /api/v1/privacy/audits/{auditId}
 */
export async function getPrivacyAudit(auditId: string): Promise<PrivacyAuditEntry> {
  const response = await api.get<PrivacyAuditEntry>(`/api/v1/privacy/audits/${auditId}`);
  return response.data;
}

/**
 * Extract a user-friendly error message from an Axios error.
 * Checks response.data.detail first (FastAPI validation errors), then falls
 * back to the HTTP status text or a generic message.
 */
export function extractApiError(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const axiosErr = error as AxiosError<{ detail?: string | { msg: string }[] }>;
    const detail = axiosErr.response?.data?.detail;

    if (typeof detail === 'string') {
      return detail;
    }

    // FastAPI validation errors come back as an array of objects
    if (Array.isArray(detail) && detail.length > 0) {
      return detail.map((d) => d.msg).join('; ');
    }

    if (axiosErr.response?.statusText) {
      return `Error ${axiosErr.response.status}: ${axiosErr.response.statusText}`;
    }

    if (axiosErr.message) {
      return axiosErr.message;
    }
  }

  return 'An unexpected error occurred. Please try again.';
}
