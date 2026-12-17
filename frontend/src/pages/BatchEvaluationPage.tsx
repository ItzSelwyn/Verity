import React, { useState, useEffect, useCallback, useRef } from 'react';
import {
  UploadCloud,
  Download,
  RotateCw,
  AlertCircle,
  CheckCircle2,
  XCircle,
  AlertTriangle,
  Eye,
  X,
  Layers,
} from '../components/icons';
import {
  uploadBatchCsv,
  listBatches,
  getBatch,
  getBatchItemDetail,
  getBatchTemplateUrl,
  getBatchPdfUrl,
  extractApiError,
} from '../api/evaluationApi';
import type {
  BatchEvaluationResponse,
  BatchListItem,
  BatchItemDetail,
  VerdictLabel,
} from '../types/evaluation';
import EvaluationResultsView from '../components/EvaluationResultsView';

type VerdictFilter = 'ALL' | 'Pass' | 'Needs Improvement' | 'Fail' | 'ERRORS';

function getVerdictBadgeStyle(verdict?: VerdictLabel | null): React.CSSProperties {
  if (verdict === 'Pass') {
    return { backgroundColor: '#f0fdf4', color: '#15803d', border: '1px solid #bbf7d0' };
  }
  if (verdict === 'Needs Improvement') {
    return { backgroundColor: '#fffbeb', color: '#b45309', border: '1px solid #fde68a' };
  }
  if (verdict === 'Fail') {
    return { backgroundColor: '#fef2f2', color: '#b91c1c', border: '1px solid #fecaca' };
  }
  return { backgroundColor: '#f4f4f5', color: '#71717a', border: '1px solid #e4e4e7' };
}

function getBatchStatusBadge(status: string): { label: string; style: React.CSSProperties } {
  switch (status) {
    case 'completed':
      return {
        label: 'Completed',
        style: { backgroundColor: '#f0fdf4', color: '#15803d', border: '1px solid #bbf7d0' },
      };
    case 'completed_with_errors':
      return {
        label: 'Completed (With Row Warnings)',
        style: { backgroundColor: '#fffbeb', color: '#b45309', border: '1px solid #fde68a' },
      };
    case 'processing':
    case 'pending':
      return {
        label: 'Processing…',
        style: { backgroundColor: '#f4f4f5', color: '#09090b', border: '1px solid #d4d4d8' },
      };
    default:
      return {
        label: 'Failed',
        style: { backgroundColor: '#fef2f2', color: '#b91c1c', border: '1px solid #fecaca' },
      };
  }
}

const BatchEvaluationPage: React.FC = () => {
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);

  const [batches, setBatches] = useState<BatchListItem[]>([]);
  const [activeBatch, setActiveBatch] = useState<BatchEvaluationResponse | null>(null);
  const [loadingBatch, setLoadingBatch] = useState(false);

  const [filter, setFilter] = useState<VerdictFilter>('ALL');

  // Inspection drawer/modal state
  const [inspectingItem, setInspectingItem] = useState<BatchItemDetail | null>(null);
  const [inspectLoading, setInspectLoading] = useState(false);
  const [inspectError, setInspectError] = useState<string | null>(null);

  const loadBatches = useCallback(async (selectLatest: boolean = false) => {
    try {
      const res = await listBatches(20);
      setBatches(res.items);
      if (selectLatest && res.items.length > 0) {
        const full = await getBatch(res.items[0].id);
        setActiveBatch(full);
      }
    } catch {
      // silent initial list failure handled via empty view
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    listBatches(20)
      .then(async (res) => {
        if (cancelled) return;
        setBatches(res.items);
        if (res.items.length > 0) {
          const full = await getBatch(res.items[0].id);
          if (!cancelled) setActiveBatch(full);
        }
      })
      .catch(() => {
        // silent initial list failure handled via empty view
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const activeBatchId = activeBatch?.id;
  const activeBatchStatus = activeBatch?.status;

  // Poll live progress while batch is pending or processing
  useEffect(() => {
    if (!activeBatchId) return;
    if (activeBatchStatus !== 'pending' && activeBatchStatus !== 'processing') return;

    const timer = window.setInterval(async () => {
      try {
        const updated = await getBatch(activeBatchId);
        setActiveBatch(updated);
        if (updated.status !== 'pending' && updated.status !== 'processing') {
          loadBatches(false);
        }
      } catch {
        // ignore transient poll error
      }
    }, 1000);

    return () => window.clearInterval(timer);
  }, [activeBatchId, activeBatchStatus, loadBatches]);

  const handleSelectBatch = async (batchId: number) => {
    setLoadingBatch(true);
    setUploadError(null);
    setInspectingItem(null);
    try {
      const data = await getBatch(batchId);
      setActiveBatch(data);
    } catch (err) {
      setUploadError(extractApiError(err));
    } finally {
      setLoadingBatch(false);
    }
  };

  const handleUpload = async () => {
    if (!selectedFile) return;
    setUploading(true);
    setUploadError(null);
    setInspectingItem(null);
    setFilter('ALL');
    try {
      const batch = await uploadBatchCsv(selectedFile);
      setActiveBatch(batch);
      setSelectedFile(null);
      if (fileInputRef.current) {
        fileInputRef.current.value = '';
      }
      await loadBatches(false);
    } catch (err) {
      setUploadError(extractApiError(err));
    } finally {
      setUploading(false);
    }
  };

  const handleInspectRow = async (itemId: number) => {
    if (!activeBatch) return;
    setInspectLoading(true);
    setInspectError(null);
    try {
      const detail = await getBatchItemDetail(activeBatch.id, itemId);
      setInspectingItem(detail);
    } catch (err) {
      setInspectError(extractApiError(err));
    } finally {
      setInspectLoading(false);
    }
  };

  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragActive(false);
    const file = e.dataTransfer.files?.[0];
    if (file) {
      setSelectedFile(file);
      setUploadError(null);
    }
  };

  const filteredItems = (activeBatch?.items || []).filter((it) => {
    if (filter === 'ALL') return true;
    if (filter === 'ERRORS') return it.status === 'invalid' || it.status === 'failed';
    return it.verdict_label === filter;
  });

  const stats = activeBatch?.stats;
  const statusInfo = activeBatch ? getBatchStatusBadge(activeBatch.status) : null;

  return (
    <div style={styles.page}>
      <div style={styles.container}>
        {/* Header */}
        <div style={styles.headerRow}>
          <div>
            <div style={styles.headerPill}>
              <Layers size={13} color="#09090b" />
              <span>MILESTONE 3.4 BATCH EVALUATION MODULE</span>
            </div>
            <h1 style={styles.title}>Batch CSV Evaluation</h1>
            <p style={styles.subtitle}>
              Upload a CSV of question-answer pairs to evaluate Relevance, Accuracy, Hallucination Risk,
              Completeness, and Overall Verdicts across your entire dataset automatically.
            </p>
          </div>

          <a href={getBatchTemplateUrl()} download="verity_batch_template.csv" style={styles.templateBtn}>
            <Download size={15} />
            <span>Download CSV Template</span>
          </a>
        </div>

        {/* Upload Zone Card */}
        <div style={styles.uploadCard}>
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragActive(true);
            }}
            onDragLeave={() => setDragActive(false)}
            onDrop={handleDrop}
            onClick={() => fileInputRef.current?.click()}
            style={{
              ...styles.dropZone,
              ...(dragActive ? styles.dropZoneActive : {}),
            }}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept=".csv,text/csv"
              style={{ display: 'none' }}
              onChange={(e) => {
                const file = e.target.files?.[0] || null;
                setSelectedFile(file);
                setUploadError(null);
              }}
            />
            <div style={styles.dropIconCircle}>
              <UploadCloud size={22} color="#09090b" />
            </div>
            {selectedFile ? (
              <div>
                <p style={styles.dropTitle}>{selectedFile.name}</p>
                <p style={styles.dropHint}>
                  {(selectedFile.size / 1024).toFixed(1)} KB ready for validation &amp; multi-agent evaluation
                </p>
              </div>
            ) : (
              <div>
                <p style={styles.dropTitle}>Click or drag &amp; drop a CSV file here</p>
                <p style={styles.dropHint}>
                  Required columns: <code>question</code>, <code>ai_response</code> &middot; Optional:{' '}
                  <code>reference_answer</code>, <code>source_document</code>, <code>record_id</code>
                </p>
              </div>
            )}
          </div>

          <div style={styles.uploadActions}>
            <button
              onClick={handleUpload}
              disabled={!selectedFile || uploading}
              style={{
                ...styles.primaryBtn,
                ...(!selectedFile || uploading ? styles.btnDisabled : {}),
              }}
            >
              {uploading ? (
                <>
                  <RotateCw size={15} style={{ animation: 'spin 1s linear infinite' }} />
                  <span>Uploading &amp; Starting Batch…</span>
                </>
              ) : (
                <>
                  <UploadCloud size={15} />
                  <span>Upload &amp; Evaluate Batch</span>
                </>
              )}
            </button>

            {batches.length > 0 && (
              <div style={styles.historySelector}>
                <span style={styles.historyLabel}>Batch Run:</span>
                <select
                  value={activeBatch?.id || ''}
                  onChange={(e) => handleSelectBatch(Number(e.target.value))}
                  style={styles.selectBox}
                  disabled={loadingBatch}
                >
                  {batches.map((b) => (
                    <option key={b.id} value={b.id}>
                      #{b.id} — {b.filename} ({b.processed_rows}/{b.valid_rows} evaluated)
                    </option>
                  ))}
                </select>
              </div>
            )}
          </div>

          {uploadError && (
            <div style={styles.errorBanner}>
              <AlertCircle size={16} color="#b91c1c" />
              <span>{uploadError}</span>
            </div>
          )}
        </div>

        {/* Active Batch Results & Progress */}
        {activeBatch && (
          <div style={styles.batchSection}>
            {/* Progress & Status Header */}
            <div style={styles.batchHeaderCard}>
              <div style={styles.batchMetaTop}>
                <div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
                    <span style={styles.batchIdTag}>BATCH #{activeBatch.id}</span>
                    <h2 style={styles.batchTitle}>{activeBatch.filename}</h2>
                    {statusInfo && (
                      <span style={{ ...styles.statusPill, ...statusInfo.style }}>
                        {statusInfo.label}
                      </span>
                    )}
                  </div>
                  <p style={styles.batchSubMeta}>
                    Total rows: <strong>{activeBatch.total_rows}</strong> &middot; Valid:{' '}
                    <strong>{activeBatch.valid_rows}</strong> &middot; Invalid/Malformed:{' '}
                    <strong>{activeBatch.invalid_rows}</strong> &middot; Runtime Failures:{' '}
                    <strong>{activeBatch.failed_rows}</strong>
                  </p>
                </div>

                <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
                  <a
                    href={getBatchPdfUrl(activeBatch.id)}
                    download={`verity_batch_${activeBatch.id}_report.pdf`}
                    style={{ ...styles.refreshBtn, textDecoration: 'none', backgroundColor: '#09090b', color: '#ffffff', borderColor: '#09090b' }}
                  >
                    <Download size={14} />
                    <span>Export PDF Report</span>
                  </a>
                  <button
                    onClick={() => handleSelectBatch(activeBatch.id)}
                    style={styles.refreshBtn}
                    disabled={loadingBatch}
                  >
                    <RotateCw
                      size={14}
                      style={{ animation: loadingBatch ? 'spin 1s linear infinite' : undefined }}
                    />
                    <span>Refresh</span>
                  </button>
                </div>
              </div>

              {/* Live Progress Bar */}
              <div style={styles.progressSection}>
                <div style={styles.progressLabels}>
                  <span>
                    Evaluation Progress: <strong>{activeBatch.processed_rows}</strong> /{' '}
                    <strong>{activeBatch.valid_rows}</strong> valid records
                  </span>
                  <strong>{activeBatch.progress_percent.toFixed(0)}%</strong>
                </div>
                <div style={styles.progressBarBg}>
                  <div
                    style={{
                      ...styles.progressBarFill,
                      width: `${activeBatch.progress_percent}%`,
                    }}
                  />
                </div>
              </div>
            </div>

            {/* Validation Errors Warning Box */}
            {activeBatch.validation_errors.length > 0 && (
              <div style={styles.validationCard}>
                <div style={styles.validationHeader}>
                  <AlertTriangle size={16} color="#b45309" />
                  <span>
                    {activeBatch.validation_errors.length} Preprocessing Validation Issue(s) Isolated
                    (Valid rows continued normally)
                  </span>
                </div>
                <ul style={styles.validationList}>
                  {activeBatch.validation_errors.slice(0, 8).map((ve, idx) => (
                    <li key={idx}>
                      Row #{ve.row_index} (<code>{ve.record_identifier}</code>) —{' '}
                      <strong>{ve.field}</strong>: {ve.error}
                    </li>
                  ))}
                  {activeBatch.validation_errors.length > 8 && (
                    <li>…and {activeBatch.validation_errors.length - 8} more validation warning(s).</li>
                  )}
                </ul>
              </div>
            )}

            {/* Aggregated Batch Statistics */}
            {stats && stats.completed_rows > 0 && (
              <div style={styles.statsGrid}>
                <div style={styles.statCard}>
                  <span style={styles.statLabel}>AVG OVERALL SCORE</span>
                  <div style={styles.statValueRow}>
                    <span style={styles.statNumber}>
                      {stats.average_overall_score?.toFixed(2) ?? '—'}
                    </span>
                    <span style={styles.statMax}>/ 10</span>
                  </div>
                  <span style={styles.statFoot}>{stats.completed_rows} evaluated</span>
                </div>

                <div style={styles.statCard}>
                  <span style={styles.statLabel}>VERDICT DISTRIBUTION</span>
                  <div style={styles.verdictDistRow}>
                    <span style={{ ...styles.miniPill, backgroundColor: '#f0fdf4', color: '#15803d', borderColor: '#bbf7d0' }}>
                      Pass: {stats.pass_count}
                    </span>
                    <span style={{ ...styles.miniPill, backgroundColor: '#fffbeb', color: '#b45309', borderColor: '#fde68a' }}>
                      Needs Imp: {stats.needs_improvement_count}
                    </span>
                    <span style={{ ...styles.miniPill, backgroundColor: '#fef2f2', color: '#b91c1c', borderColor: '#fecaca' }}>
                      Fail: {stats.fail_count}
                    </span>
                  </div>
                </div>

                <div style={styles.statCard}>
                  <span style={styles.statLabel}>HALLUCINATION FREQUENCY</span>
                  <div style={styles.statValueRow}>
                    <span style={styles.statNumber}>{stats.hallucination_frequency_pct.toFixed(1)}%</span>
                  </div>
                  <span style={styles.statFoot}>
                    {stats.hallucination_detected_count} of {stats.completed_rows} flagged
                  </span>
                </div>

                <div style={styles.statCard}>
                  <span style={styles.statLabel}>AVG DIMENSION SCORES</span>
                  <div style={styles.dimMiniGrid}>
                    <span>Rel: <strong>{stats.average_relevance_score?.toFixed(1) ?? '—'}</strong></span>
                    <span>Acc: <strong>{stats.average_accuracy_score?.toFixed(1) ?? '—'}</strong></span>
                    <span>Hal: <strong>{stats.average_hallucination_score?.toFixed(1) ?? '—'}</strong></span>
                    <span>Cmp: <strong>{stats.average_completeness_score?.toFixed(1) ?? '—'}</strong></span>
                  </div>
                </div>
              </div>
            )}

            {/* Structured Results Table */}
            <div style={styles.tableCard}>
              <div style={styles.tableToolbar}>
                <h3 style={styles.tableTitle}>Batch Evaluation Records</h3>
                <div style={styles.filterGroup}>
                  {(['ALL', 'Pass', 'Needs Improvement', 'Fail', 'ERRORS'] as VerdictFilter[]).map((f) => (
                    <button
                      key={f}
                      onClick={() => setFilter(f)}
                      style={{
                        ...styles.filterBtn,
                        ...(filter === f ? styles.filterBtnActive : {}),
                      }}
                    >
                      {f === 'ERRORS' ? 'Invalid / Failed' : f}
                    </button>
                  ))}
                </div>
              </div>

              <div style={styles.tableWrapper}>
                <table style={styles.table}>
                  <thead>
                    <tr style={styles.theadRow}>
                      <th style={styles.th}>ID</th>
                      <th style={styles.th}>Question</th>
                      <th style={styles.thNum}>Rel</th>
                      <th style={styles.thNum}>Acc</th>
                      <th style={styles.thNum}>Hal Risk</th>
                      <th style={styles.thNum}>Comp</th>
                      <th style={styles.thNum}>Overall</th>
                      <th style={styles.th}>Verdict / Status</th>
                      <th style={styles.th}>Details</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredItems.map((row) => (
                      <tr key={row.id} style={styles.tbodyRow}>
                        <td style={styles.tdId}>{row.record_identifier}</td>
                        <td style={styles.tdQuestion}>
                          {row.question
                            ? row.question.length > 90
                              ? row.question.slice(0, 90) + '…'
                              : row.question
                            : <span style={{ color: '#a1a1aa', fontStyle: 'italic' }}>Missing question</span>}
                        </td>
                        <td style={styles.tdNum}>
                          {row.relevance_score !== null && row.relevance_score !== undefined
                            ? row.relevance_score.toFixed(1)
                            : '—'}
                        </td>
                        <td style={styles.tdNum}>
                          {row.accuracy_score !== null && row.accuracy_score !== undefined
                            ? row.accuracy_score.toFixed(1)
                            : '—'}
                        </td>
                        <td style={styles.tdNum}>
                          {row.hallucination_score !== null && row.hallucination_score !== undefined
                            ? row.hallucination_score.toFixed(1)
                            : '—'}
                        </td>
                        <td style={styles.tdNum}>
                          {row.completeness_score !== null && row.completeness_score !== undefined
                            ? row.completeness_score.toFixed(1)
                            : '—'}
                        </td>
                        <td style={{ ...styles.tdNum, fontWeight: '800' }}>
                          {row.overall_score !== null && row.overall_score !== undefined
                            ? row.overall_score.toFixed(2)
                            : '—'}
                        </td>
                        <td style={styles.td}>
                          {row.status === 'completed' && row.verdict_label ? (
                            <span
                              style={{
                                ...styles.verdictBadge,
                                ...getVerdictBadgeStyle(row.verdict_label),
                              }}
                            >
                              {row.verdict_label === 'Pass' && <CheckCircle2 size={12} />}
                              {row.verdict_label === 'Needs Improvement' && <AlertCircle size={12} />}
                              {row.verdict_label === 'Fail' && <XCircle size={12} />}
                              <span>{row.verdict_label}</span>
                            </span>
                          ) : (
                            <span style={styles.statusText}>
                              {row.status.toUpperCase()}
                              {row.error_message ? ` — ${row.error_message.slice(0, 40)}` : ''}
                            </span>
                          )}
                        </td>
                        <td style={styles.td}>
                          {row.status === 'completed' ? (
                            <button
                              onClick={() => handleInspectRow(row.id)}
                              style={styles.inspectBtn}
                              disabled={inspectLoading}
                            >
                              <Eye size={13} />
                              <span>Inspect</span>
                            </button>
                          ) : (
                            <span style={{ fontSize: '12px', color: '#a1a1aa' }}>N/A</span>
                          )}
                        </td>
                      </tr>
                    ))}
                    {filteredItems.length === 0 && (
                      <tr>
                        <td colSpan={9} style={styles.emptyTableCell}>
                          No records match the selected filter.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}

        {/* Record Inspection Modal */}
        {(inspectingItem || inspectError) && (
          <div style={styles.modalBackdrop} onClick={() => setInspectingItem(null)}>
            <div style={styles.modalContent} onClick={(e) => e.stopPropagation()}>
              <div style={styles.modalHeader}>
                <div>
                  <span style={styles.batchIdTag}>
                    ROW #{inspectingItem?.row_index} &middot; {inspectingItem?.record_identifier}
                  </span>
                  <h2 style={{ fontSize: '20px', fontWeight: '800', margin: '6px 0 0 0', color: '#09090b' }}>
                    Detailed Record Evaluation
                  </h2>
                </div>
                <button
                  onClick={() => {
                    setInspectingItem(null);
                    setInspectError(null);
                  }}
                  style={styles.modalCloseBtn}
                  aria-label="Close inspection panel"
                >
                  <X size={18} />
                </button>
              </div>

              {inspectError ? (
                <div style={styles.errorBanner}>
                  <AlertCircle size={16} color="#b91c1c" />
                  <span>{inspectError}</span>
                </div>
              ) : inspectingItem ? (
                <div style={styles.modalBody}>
                  <div style={styles.qaGrid}>
                    <div style={styles.qaBox}>
                      <span style={styles.qaLabel}>QUESTION / PROMPT</span>
                      <p style={styles.qaText}>{inspectingItem.question}</p>
                    </div>
                    <div style={styles.qaBox}>
                      <span style={styles.qaLabel}>AI-GENERATED RESPONSE</span>
                      <p style={styles.qaText}>{inspectingItem.ai_response}</p>
                    </div>
                    {inspectingItem.reference_answer && (
                      <div style={styles.qaBox}>
                        <span style={styles.qaLabel}>REFERENCE ANSWER</span>
                        <p style={styles.qaText}>{inspectingItem.reference_answer}</p>
                      </div>
                    )}
                    {inspectingItem.source_document && (
                      <div style={styles.qaBox}>
                        <span style={styles.qaLabel}>SOURCE CONTEXT</span>
                        <p style={styles.qaText}>{inspectingItem.source_document}</p>
                      </div>
                    )}
                  </div>

                  {inspectingItem.evaluation_result && (
                    <EvaluationResultsView
                      result={inspectingItem.evaluation_result}
                      compactHeader={true}
                    />
                  )}
                </div>
              ) : null}
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

const styles: Record<string, React.CSSProperties> = {
  page: {
    padding: '32px 32px 64px',
    minHeight: '100%',
    backgroundColor: '#ffffff',
  },
  container: {
    maxWidth: '1120px',
    margin: '0 auto',
  },
  headerRow: {
    display: 'flex',
    alignItems: 'flex-start',
    justifyContent: 'space-between',
    gap: '16px',
    flexWrap: 'wrap',
    marginBottom: '24px',
  },
  headerPill: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '6px',
    fontSize: '11px',
    fontWeight: '700',
    letterSpacing: '0.6px',
    color: '#09090b',
    backgroundColor: '#f4f4f5',
    padding: '4px 10px',
    borderRadius: '100px',
    marginBottom: '10px',
  },
  title: {
    fontSize: '28px',
    fontWeight: '800',
    letterSpacing: '-0.6px',
    color: '#09090b',
    margin: '0 0 6px 0',
  },
  subtitle: {
    fontSize: '14.5px',
    color: '#52525b',
    lineHeight: '1.6',
    maxWidth: '680px',
    margin: 0,
  },
  templateBtn: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '8px',
    padding: '10px 16px',
    backgroundColor: '#ffffff',
    color: '#09090b',
    border: '1px solid #d4d4d8',
    borderRadius: '8px',
    fontSize: '13.5px',
    fontWeight: '600',
    textDecoration: 'none',
  },
  uploadCard: {
    backgroundColor: '#fafafa',
    border: '1px solid #e4e4e7',
    borderRadius: '12px',
    padding: '20px',
    marginBottom: '28px',
  },
  dropZone: {
    border: '2px dashed #d4d4d8',
    borderRadius: '10px',
    backgroundColor: '#ffffff',
    padding: '28px 20px',
    textAlign: 'center',
    cursor: 'pointer',
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    gap: '10px',
    transition: 'border-color 0.15s, background-color 0.15s',
  },
  dropZoneActive: {
    border: '2px dashed #09090b',
    backgroundColor: '#f4f4f5',
  },
  dropIconCircle: {
    width: '44px',
    height: '44px',
    borderRadius: '50%',
    backgroundColor: '#f4f4f5',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
  },
  dropTitle: {
    fontSize: '15px',
    fontWeight: '700',
    color: '#09090b',
    margin: '0 0 4px 0',
  },
  dropHint: {
    fontSize: '13px',
    color: '#71717a',
    margin: 0,
  },
  uploadActions: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: '12px',
    flexWrap: 'wrap',
    marginTop: '16px',
  },
  primaryBtn: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '8px',
    padding: '10px 20px',
    backgroundColor: '#09090b',
    color: '#ffffff',
    border: 'none',
    borderRadius: '6px',
    fontSize: '14px',
    fontWeight: '600',
    cursor: 'pointer',
  },
  btnDisabled: {
    opacity: 0.55,
    cursor: 'not-allowed',
  },
  historySelector: {
    display: 'flex',
    alignItems: 'center',
    gap: '8px',
  },
  historyLabel: {
    fontSize: '13px',
    fontWeight: '600',
    color: '#52525b',
  },
  selectBox: {
    padding: '8px 12px',
    borderRadius: '6px',
    border: '1px solid #d4d4d8',
    backgroundColor: '#ffffff',
    fontSize: '13px',
    color: '#09090b',
    maxWidth: '340px',
  },
  errorBanner: {
    display: 'flex',
    alignItems: 'center',
    gap: '8px',
    marginTop: '14px',
    padding: '10px 14px',
    backgroundColor: '#fef2f2',
    border: '1px solid #fecaca',
    borderRadius: '6px',
    fontSize: '13px',
    color: '#b91c1c',
    fontWeight: '500',
  },
  batchSection: {
    display: 'flex',
    flexDirection: 'column',
    gap: '20px',
  },
  batchHeaderCard: {
    backgroundColor: '#ffffff',
    border: '1px solid #e4e4e7',
    borderRadius: '10px',
    padding: '20px',
  },
  batchMetaTop: {
    display: 'flex',
    alignItems: 'flex-start',
    justifyContent: 'space-between',
    gap: '12px',
    flexWrap: 'wrap',
    marginBottom: '16px',
  },
  batchIdTag: {
    fontSize: '11px',
    fontWeight: '800',
    letterSpacing: '0.5px',
    backgroundColor: '#09090b',
    color: '#ffffff',
    padding: '3px 8px',
    borderRadius: '4px',
  },
  batchTitle: {
    fontSize: '18px',
    fontWeight: '800',
    color: '#09090b',
    margin: 0,
  },
  statusPill: {
    fontSize: '11.5px',
    fontWeight: '700',
    padding: '3px 10px',
    borderRadius: '100px',
  },
  batchSubMeta: {
    fontSize: '13px',
    color: '#52525b',
    margin: '6px 0 0 0',
  },
  refreshBtn: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '6px',
    padding: '7px 12px',
    backgroundColor: '#ffffff',
    border: '1px solid #e4e4e7',
    borderRadius: '6px',
    fontSize: '12.5px',
    fontWeight: '600',
    cursor: 'pointer',
    color: '#09090b',
  },
  progressSection: {
    marginTop: '4px',
  },
  progressLabels: {
    display: 'flex',
    justifyContent: 'space-between',
    fontSize: '12.5px',
    color: '#52525b',
    marginBottom: '6px',
  },
  progressBarBg: {
    height: '8px',
    backgroundColor: '#f4f4f5',
    borderRadius: '999px',
    overflow: 'hidden',
  },
  progressBarFill: {
    height: '100%',
    backgroundColor: '#09090b',
    borderRadius: '999px',
    transition: 'width 0.3s ease',
  },
  validationCard: {
    backgroundColor: '#fffbeb',
    border: '1px solid #fde68a',
    borderRadius: '10px',
    padding: '14px 18px',
  },
  validationHeader: {
    display: 'flex',
    alignItems: 'center',
    gap: '8px',
    fontSize: '13px',
    fontWeight: '700',
    color: '#b45309',
    marginBottom: '6px',
  },
  validationList: {
    margin: 0,
    paddingLeft: '18px',
    fontSize: '12.5px',
    color: '#78350f',
    lineHeight: '1.5',
  },
  statsGrid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))',
    gap: '14px',
  },
  statCard: {
    backgroundColor: '#fafafa',
    border: '1px solid #e4e4e7',
    borderRadius: '10px',
    padding: '16px',
    display: 'flex',
    flexDirection: 'column',
    gap: '6px',
  },
  statLabel: {
    fontSize: '10.5px',
    fontWeight: '800',
    letterSpacing: '0.7px',
    color: '#71717a',
  },
  statValueRow: {
    display: 'flex',
    alignItems: 'baseline',
    gap: '4px',
  },
  statNumber: {
    fontSize: '26px',
    fontWeight: '900',
    color: '#09090b',
    lineHeight: 1.1,
  },
  statMax: {
    fontSize: '13px',
    fontWeight: '600',
    color: '#71717a',
  },
  statFoot: {
    fontSize: '12px',
    color: '#52525b',
  },
  verdictDistRow: {
    display: 'flex',
    flexWrap: 'wrap',
    gap: '6px',
    marginTop: '4px',
  },
  miniPill: {
    fontSize: '11.5px',
    fontWeight: '700',
    padding: '3px 8px',
    borderRadius: '6px',
    border: '1px solid transparent',
  },
  dimMiniGrid: {
    display: 'grid',
    gridTemplateColumns: '1fr 1fr',
    gap: '6px',
    fontSize: '13px',
    color: '#27272a',
    marginTop: '4px',
  },
  tableCard: {
    backgroundColor: '#ffffff',
    border: '1px solid #e4e4e7',
    borderRadius: '10px',
    overflow: 'hidden',
  },
  tableToolbar: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    padding: '16px 20px',
    borderBottom: '1px solid #e4e4e7',
    flexWrap: 'wrap',
    gap: '10px',
  },
  tableTitle: {
    fontSize: '16px',
    fontWeight: '800',
    color: '#09090b',
    margin: 0,
  },
  filterGroup: {
    display: 'flex',
    gap: '6px',
    flexWrap: 'wrap',
  },
  filterBtn: {
    padding: '5px 10px',
    fontSize: '12px',
    fontWeight: '600',
    backgroundColor: '#ffffff',
    color: '#52525b',
    border: '1px solid #e4e4e7',
    borderRadius: '6px',
    cursor: 'pointer',
  },
  filterBtnActive: {
    backgroundColor: '#09090b',
    color: '#ffffff',
    borderColor: '#09090b',
  },
  tableWrapper: {
    overflowX: 'auto',
  },
  table: {
    width: '100%',
    borderCollapse: 'collapse',
    fontSize: '13.5px',
  },
  theadRow: {
    backgroundColor: '#fafafa',
    borderBottom: '1px solid #e4e4e7',
  },
  th: {
    textAlign: 'left',
    padding: '10px 14px',
    fontSize: '11px',
    fontWeight: '800',
    color: '#71717a',
    textTransform: 'uppercase',
    letterSpacing: '0.5px',
  },
  thNum: {
    textAlign: 'right',
    padding: '10px 12px',
    fontSize: '11px',
    fontWeight: '800',
    color: '#71717a',
    textTransform: 'uppercase',
    letterSpacing: '0.5px',
  },
  tbodyRow: {
    borderBottom: '1px solid #f4f4f5',
  },
  td: {
    padding: '12px 14px',
    color: '#18181b',
    verticalAlign: 'middle',
  },
  tdId: {
    padding: '12px 14px',
    fontWeight: '700',
    color: '#09090b',
    whiteSpace: 'nowrap',
  },
  tdQuestion: {
    padding: '12px 14px',
    color: '#18181b',
    maxWidth: '320px',
    lineHeight: '1.4',
  },
  tdNum: {
    padding: '12px 12px',
    textAlign: 'right',
    fontVariantNumeric: 'tabular-nums',
    color: '#09090b',
  },
  verdictBadge: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '5px',
    padding: '3px 9px',
    borderRadius: '100px',
    fontSize: '11.5px',
    fontWeight: '700',
    whiteSpace: 'nowrap',
  },
  statusText: {
    fontSize: '11.5px',
    fontWeight: '600',
    color: '#b45309',
  },
  inspectBtn: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '5px',
    padding: '5px 10px',
    backgroundColor: '#ffffff',
    border: '1px solid #d4d4d8',
    borderRadius: '6px',
    fontSize: '12px',
    fontWeight: '600',
    color: '#09090b',
    cursor: 'pointer',
  },
  emptyTableCell: {
    padding: '28px',
    textAlign: 'center',
    color: '#71717a',
    fontSize: '13.5px',
  },
  modalBackdrop: {
    position: 'fixed',
    inset: 0,
    backgroundColor: 'rgba(9, 9, 11, 0.55)',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    padding: '24px',
    zIndex: 50,
  },
  modalContent: {
    backgroundColor: '#ffffff',
    borderRadius: '12px',
    maxWidth: '940px',
    width: '100%',
    maxHeight: '90vh',
    display: 'flex',
    flexDirection: 'column',
    overflow: 'hidden',
    boxShadow: '0 20px 50px rgba(0,0,0,0.2)',
  },
  modalHeader: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    padding: '18px 24px',
    borderBottom: '1px solid #e4e4e7',
    backgroundColor: '#fafafa',
  },
  modalCloseBtn: {
    background: '#ffffff',
    border: '1px solid #e4e4e7',
    borderRadius: '6px',
    padding: '6px',
    cursor: 'pointer',
    color: '#09090b',
    display: 'flex',
  },
  modalBody: {
    padding: '20px 24px',
    overflowY: 'auto',
  },
  qaGrid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))',
    gap: '12px',
    marginBottom: '20px',
  },
  qaBox: {
    backgroundColor: '#fafafa',
    border: '1px solid #e4e4e7',
    borderRadius: '8px',
    padding: '12px 14px',
  },
  qaLabel: {
    fontSize: '10.5px',
    fontWeight: '800',
    letterSpacing: '0.6px',
    color: '#71717a',
    display: 'block',
    marginBottom: '4px',
  },
  qaText: {
    fontSize: '13.5px',
    color: '#09090b',
    lineHeight: '1.5',
    margin: 0,
    whiteSpace: 'pre-wrap',
  },
};

export default BatchEvaluationPage;
