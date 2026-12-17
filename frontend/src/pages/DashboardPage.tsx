import React, { useEffect, useState, useCallback } from 'react';
import { Link } from 'react-router-dom';
import { RotateCw, Download, AlertCircle } from '../components/icons';
import {
  getDashboardSummary,
  getBatchPdfUrl,
  extractApiError,
  type DashboardFilterParams,
} from '../api/evaluationApi';
import type { DashboardSummaryResponse } from '../types/evaluation';
import KpiOverview from '../components/dashboard/KpiOverview';
import VerdictDistribution from '../components/dashboard/VerdictDistribution';
import DimensionPerformance from '../components/dashboard/DimensionPerformance';
import CommonFailures from '../components/dashboard/CommonFailures';
import BatchAnalyticsSection from '../components/dashboard/BatchAnalyticsSection';
import AdvancedAnalyticsSection from '../components/dashboard/AdvancedAnalyticsSection';

const DashboardPage: React.FC = () => {
  const [scope, setScope] = useState<'all' | 'single' | 'batch'>('all');
  const [batchId, setBatchId] = useState<string>('');
  const [verdict, setVerdict] = useState<string>('');
  const [minScore, setMinScore] = useState<string>('');
  const [maxScore, setMaxScore] = useState<string>('');
  const [hallucinationOnly, setHallucinationOnly] = useState<boolean>(false);

  const [data, setData] = useState<DashboardSummaryResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const fetchDashboard = useCallback(async () => {
    setLoading(true);
    setError(null);

    const params: DashboardFilterParams = { scope };
    if (batchId) params.batch_id = Number(batchId);
    if (verdict) params.verdict = verdict;
    if (minScore !== '' && !Number.isNaN(Number(minScore))) {
      params.min_score = Math.max(0, Math.min(10, Number(minScore)));
    }
    if (maxScore !== '' && !Number.isNaN(Number(maxScore))) {
      params.max_score = Math.max(0, Math.min(10, Number(maxScore)));
    }
    if (hallucinationOnly) params.hallucination_only = true;

    try {
      const res = await getDashboardSummary(params);
      setData(res);
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setLoading(false);
    }
  }, [scope, batchId, verdict, minScore, maxScore, hallucinationOnly]);

  useEffect(() => {
    const t = window.setTimeout(() => {
      fetchDashboard();
    }, 60);
    return () => window.clearTimeout(t);
  }, [fetchDashboard]);

  const hasActiveFilters =
    scope !== 'all' ||
    batchId !== '' ||
    verdict !== '' ||
    minScore !== '' ||
    maxScore !== '' ||
    hallucinationOnly;

  const handleReset = () => {
    setScope('all');
    setBatchId('');
    setVerdict('');
    setMinScore('');
    setMaxScore('');
    setHallucinationOnly(false);
  };

  const handleSelectBatchFromTable = (selectedId: number) => {
    const idStr = String(selectedId);
    if (batchId === idStr) {
      setBatchId('');
      setScope('all');
    } else {
      setScope('batch');
      setBatchId(idStr);
    }
  };

  return (
    <div style={styles.page}>
      <div style={styles.container}>
        {/* 1. Dashboard Header and Filters */}
        <header style={styles.header}>
          <div style={styles.headerTop}>
            <div>
              <h1 style={styles.title}>Scoring Dashboard</h1>
              <p style={styles.subtitle}>
                Response quality, hallucination detection rates, and recurring failure patterns.
              </p>
            </div>

            <div style={styles.headerActions}>
              <Link to="/history" style={styles.secondaryLink}>
                Evaluation History &rarr;
              </Link>
              {batchId && (
                <a
                  href={getBatchPdfUrl(Number(batchId))}
                  download={`verity_batch_${batchId}_report.pdf`}
                  style={styles.primaryLink}
                >
                  <Download size={14} />
                  <span>Export Batch #{batchId} PDF</span>
                </a>
              )}
              <button
                type="button"
                onClick={fetchDashboard}
                disabled={loading}
                style={styles.refreshBtn}
                aria-label="Refresh dashboard"
              >
                <RotateCw
                  size={14}
                  style={{ animation: loading ? 'spin 1s linear infinite' : undefined }}
                />
                <span>Refresh</span>
              </button>
            </div>
          </div>

          <div style={styles.filterBar}>
            <div style={styles.filterField}>
              <label htmlFor="dash-scope" style={styles.filterLabel}>
                Evaluation Scope
              </label>
              <select
                id="dash-scope"
                value={scope}
                onChange={(e) => {
                  const next = e.target.value as 'all' | 'single' | 'batch';
                  setScope(next);
                  if (next === 'single') setBatchId('');
                }}
                style={styles.select}
              >
                <option value="all">All Evaluations</option>
                <option value="batch">Batch Evaluations</option>
                <option value="single">Single Evaluations</option>
              </select>
            </div>

            <div style={styles.filterField}>
              <label htmlFor="dash-batch" style={styles.filterLabel}>
                Batch / Source Run
              </label>
              <select
                id="dash-batch"
                value={batchId}
                onChange={(e) => {
                  setBatchId(e.target.value);
                  if (e.target.value) setScope('batch');
                }}
                style={styles.select}
                disabled={scope === 'single'}
              >
                <option value="">All Batches</option>
                {(data?.available_batches || []).map((b) => (
                  <option key={b.id} value={b.id}>
                    #{b.id} — {b.filename} ({b.completed_items})
                  </option>
                ))}
              </select>
            </div>

            <div style={styles.filterField}>
              <label htmlFor="dash-verdict" style={styles.filterLabel}>
                Verdict
              </label>
              <select
                id="dash-verdict"
                value={verdict}
                onChange={(e) => setVerdict(e.target.value)}
                style={styles.selectCompact}
              >
                <option value="">All Verdicts</option>
                <option value="Pass">Pass</option>
                <option value="Needs Improvement">Needs Improvement</option>
                <option value="Fail">Fail</option>
              </select>
            </div>

            <div style={styles.filterField}>
              <label htmlFor="dash-min-score" style={styles.filterLabel}>
                Score Range
              </label>
              <div style={styles.rangeRow}>
                <input
                  id="dash-min-score"
                  type="number"
                  min="0"
                  max="10"
                  step="0.5"
                  placeholder="Min"
                  value={minScore}
                  onChange={(e) => setMinScore(e.target.value)}
                  style={styles.numInput}
                />
                <span style={styles.rangeDash}>&ndash;</span>
                <input
                  aria-label="Maximum score"
                  type="number"
                  min="0"
                  max="10"
                  step="0.5"
                  placeholder="Max"
                  value={maxScore}
                  onChange={(e) => setMaxScore(e.target.value)}
                  style={styles.numInput}
                />
              </div>
            </div>

            <label style={styles.checkboxLabel}>
              <input
                type="checkbox"
                checked={hallucinationOnly}
                onChange={(e) => setHallucinationOnly(e.target.checked)}
              />
              <span>Hallucinated Only</span>
            </label>

            {hasActiveFilters && (
              <button type="button" onClick={handleReset} style={styles.resetBtn}>
                Reset Filters
              </button>
            )}
          </div>
        </header>

        {error && (
          <div style={styles.errorBanner} role="alert">
            <AlertCircle size={16} color="#b91c1c" />
            <span>{error}</span>
          </div>
        )}

        {loading && !data && (
          <div style={styles.loadingState}>Loading evaluation analytics…</div>
        )}

        {data && (
          <div style={styles.sectionsStack}>
            {/* 2. Four KPI Cards */}
            <KpiOverview data={data} />

            {/* 3 & 4. Evaluation Verdict Distribution & Dimension Performance */}
            <div style={styles.twoColSection}>
              <div style={styles.colPane}>
                <VerdictDistribution
                  passCount={data.pass_count}
                  needsImprovementCount={data.needs_improvement_count}
                  failCount={data.fail_count}
                  passRatePct={data.pass_rate_pct}
                  needsImprovementRatePct={data.needs_improvement_rate_pct}
                  failRatePct={data.fail_rate_pct}
                  total={data.total_evaluated}
                />
              </div>

              <div style={styles.colPane}>
                <DimensionPerformance data={data} />
              </div>
            </div>

            <div style={styles.divider} />

            {/* 5. Common Evaluation Failures */}
            <CommonFailures
              issues={data.recurring_issues}
              totalEvaluated={data.total_evaluated}
            />

            <div style={styles.divider} />

            {/* 6. Batch Analytics */}
            <BatchAnalyticsSection
              trends={data.batch_trends}
              onSelectBatch={handleSelectBatchFromTable}
              activeBatchId={batchId}
            />

            {/* 7. Advanced Evaluation Analytics (Collapsible) */}
            <AdvancedAnalyticsSection data={data} />
          </div>
        )}
      </div>
    </div>
  );
};

const styles: Record<string, React.CSSProperties> = {
  page: {
    padding: '28px 32px 56px',
    minHeight: '100%',
    backgroundColor: '#ffffff',
  },
  container: {
    maxWidth: '1120px',
    margin: '0 auto',
    display: 'flex',
    flexDirection: 'column',
    gap: '24px',
  },
  header: {
    display: 'flex',
    flexDirection: 'column',
    gap: '16px',
    paddingBottom: '18px',
    borderBottom: '1px solid #e4e4e7',
  },
  headerTop: {
    display: 'flex',
    alignItems: 'flex-start',
    justifyContent: 'space-between',
    gap: '16px',
    flexWrap: 'wrap',
  },
  title: {
    fontSize: '24px',
    fontWeight: '800',
    letterSpacing: '-0.5px',
    color: '#09090b',
    margin: '0 0 4px 0',
  },
  subtitle: {
    fontSize: '13.5px',
    color: '#71717a',
    margin: 0,
  },
  headerActions: {
    display: 'flex',
    alignItems: 'center',
    gap: '8px',
    flexWrap: 'wrap',
  },
  secondaryLink: {
    display: 'inline-flex',
    alignItems: 'center',
    height: '34px',
    padding: '0 12px',
    fontSize: '13px',
    fontWeight: '600',
    color: '#09090b',
    backgroundColor: '#ffffff',
    border: '1px solid #e4e4e7',
    borderRadius: '6px',
    textDecoration: 'none',
  },
  primaryLink: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '6px',
    height: '34px',
    padding: '0 12px',
    fontSize: '13px',
    fontWeight: '600',
    color: '#ffffff',
    backgroundColor: '#09090b',
    borderRadius: '6px',
    textDecoration: 'none',
  },
  refreshBtn: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '6px',
    height: '34px',
    padding: '0 12px',
    fontSize: '13px',
    fontWeight: '600',
    color: '#09090b',
    backgroundColor: '#ffffff',
    border: '1px solid #d4d4d8',
    borderRadius: '6px',
    cursor: 'pointer',
  },
  filterBar: {
    display: 'flex',
    alignItems: 'flex-end',
    gap: '12px',
    flexWrap: 'wrap',
    padding: '12px 14px',
    backgroundColor: '#fafafa',
    border: '1px solid #e4e4e7',
    borderRadius: '8px',
  },
  filterField: {
    display: 'flex',
    flexDirection: 'column',
    gap: '4px',
  },
  filterLabel: {
    fontSize: '11px',
    fontWeight: '600',
    color: '#71717a',
  },
  select: {
    height: '34px',
    padding: '0 10px',
    borderRadius: '6px',
    border: '1px solid #d4d4d8',
    backgroundColor: '#ffffff',
    fontSize: '13px',
    color: '#09090b',
    minWidth: '175px',
  },
  selectCompact: {
    height: '34px',
    padding: '0 10px',
    borderRadius: '6px',
    border: '1px solid #d4d4d8',
    backgroundColor: '#ffffff',
    fontSize: '13px',
    color: '#09090b',
    minWidth: '148px',
  },
  rangeRow: {
    display: 'flex',
    alignItems: 'center',
    gap: '6px',
  },
  numInput: {
    height: '34px',
    width: '62px',
    padding: '0 8px',
    borderRadius: '6px',
    border: '1px solid #d4d4d8',
    backgroundColor: '#ffffff',
    fontSize: '13px',
    color: '#09090b',
    fontVariantNumeric: 'tabular-nums',
  },
  rangeDash: {
    color: '#71717a',
    fontSize: '12px',
  },
  checkboxLabel: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '6px',
    height: '34px',
    fontSize: '13px',
    fontWeight: '600',
    color: '#18181b',
    cursor: 'pointer',
    padding: '0 4px',
  },
  resetBtn: {
    height: '34px',
    padding: '0 12px',
    borderRadius: '6px',
    border: '1px solid #d4d4d8',
    backgroundColor: '#ffffff',
    fontSize: '12.5px',
    fontWeight: '600',
    color: '#52525b',
    cursor: 'pointer',
    marginLeft: 'auto',
  },
  errorBanner: {
    display: 'flex',
    alignItems: 'center',
    gap: '8px',
    padding: '12px 14px',
    backgroundColor: '#fef2f2',
    border: '1px solid #fecaca',
    borderRadius: '8px',
    color: '#b91c1c',
    fontSize: '13px',
    fontWeight: '500',
  },
  loadingState: {
    padding: '48px 16px',
    textAlign: 'center',
    color: '#71717a',
    fontSize: '14px',
  },
  sectionsStack: {
    display: 'flex',
    flexDirection: 'column',
    gap: '26px',
  },
  twoColSection: {
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 380px), 1fr))',
    gap: '28px',
    paddingTop: '4px',
  },
  colPane: {
    minWidth: 0,
  },
  divider: {
    height: '1px',
    backgroundColor: '#e4e4e7',
    width: '100%',
  },
};

export default DashboardPage;
