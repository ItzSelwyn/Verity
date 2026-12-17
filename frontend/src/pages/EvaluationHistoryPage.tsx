import React, { useEffect, useState, useCallback, useMemo } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import {
  RotateCw,
  Inbox,
  FileText,
  Clock,
  Calendar,
  AlertCircle,
  Hash,
  ChevronRight,
  ChevronDown,
  Layers,
  Trash2,
  Zap,
} from '../components/icons';
import {
  listEvaluations,
  getEvaluation,
  runSubmissionEvaluation,
  deleteEvaluation,
  deleteBatch,
  extractApiError,
} from '../api/evaluationApi';
import type { EvaluationListItem, EvaluationResponse } from '../types/evaluation';
import StatusBadge from '../components/StatusBadge';
import EvaluationResultsView from '../components/EvaluationResultsView';

/** Format an ISO date string as a human-readable relative time */
function formatRelativeTime(isoString: string): string {
  const date = new Date(isoString);
  const now = new Date();
  const diffSeconds = Math.floor((now.getTime() - date.getTime()) / 1000);

  if (diffSeconds < 60) return 'just now';
  if (diffSeconds < 3600) return `${Math.floor(diffSeconds / 60)}m ago`;
  if (diffSeconds < 86400) return `${Math.floor(diffSeconds / 3600)}h ago`;
  if (diffSeconds < 604800) return `${Math.floor(diffSeconds / 86400)}d ago`;

  return date.toLocaleDateString();
}

/** Truncate string to maxLen characters */
function truncate(text: string, maxLen: number): string {
  if (text.length <= maxLen) return text;
  return text.slice(0, maxLen) + '…';
}

/** Format an ISO date string for detailed view */
function formatFullDate(isoString: string): string {
  return new Date(isoString).toLocaleString('en-US', {
    dateStyle: 'medium',
    timeStyle: 'short',
  });
}

/** Detail section card */
const DetailSection: React.FC<{ label: string; value: string | null; placeholder?: string }> = ({
  label,
  value,
  placeholder = 'Not provided by user',
}) => (
  <div style={detailStyles.section}>
    <div style={detailStyles.sectionHeader}>
      <span style={detailStyles.sectionLabel}>{label}</span>
      {value && <span style={detailStyles.charCount}>{value.length} characters</span>}
    </div>
    <div style={detailStyles.sectionContent}>
      {value ? (
        <p style={detailStyles.sectionText}>{value}</p>
      ) : (
        <p style={detailStyles.sectionMuted}>{placeholder}</p>
      )}
    </div>
  </div>
);

const detailStyles: Record<string, React.CSSProperties> = {
  section: {
    marginBottom: '24px',
  },
  sectionHeader: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginBottom: '8px',
  },
  sectionLabel: {
    fontSize: '13px',
    fontWeight: '800',
    textTransform: 'uppercase',
    letterSpacing: '0.6px',
    color: '#09090b',
  },
  charCount: {
    fontSize: '12px',
    color: '#71717a',
    fontWeight: '500',
  },
  sectionContent: {
    backgroundColor: '#ffffff',
    border: '1px solid #e4e4e7',
    borderRadius: '8px',
    padding: '16px 18px',
    boxShadow: '0 1px 2px rgba(0, 0, 0, 0.02)',
  },
  sectionText: {
    fontSize: '15px',
    color: '#09090b',
    lineHeight: '1.7',
    whiteSpace: 'pre-wrap',
    wordBreak: 'break-word',
  },
  sectionMuted: {
    fontSize: '14px',
    color: '#71717a',
    fontStyle: 'italic',
  },
};

const resultStyles: Record<string, React.CSSProperties> = {
  actionBanner: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    backgroundColor: '#ffffff',
    border: '1px solid #e4e4e7',
    borderRadius: '10px',
    padding: '18px 20px',
    marginBottom: '24px',
    boxShadow: '0 1px 3px rgba(0, 0, 0, 0.03)',
    flexWrap: 'wrap',
    gap: '16px',
  },
  actionBannerLeft: {
    display: 'flex',
    alignItems: 'center',
    gap: '14px',
    maxWidth: '560px',
  },
  actionBannerIcon: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    width: '40px',
    height: '40px',
    backgroundColor: '#f4f4f5',
    borderRadius: '8px',
    flexShrink: 0,
  },
  actionBannerTitle: {
    fontSize: '15px',
    fontWeight: '700',
    color: '#09090b',
    margin: '0 0 3px 0',
  },
  actionBannerDesc: {
    fontSize: '13px',
    color: '#71717a',
    margin: 0,
    lineHeight: '1.5',
  },
  primaryRunBtn: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '8px',
    backgroundColor: '#09090b',
    color: '#ffffff',
    border: 'none',
    padding: '11px 20px',
    borderRadius: '6px',
    fontSize: '14px',
    fontWeight: '600',
    cursor: 'pointer',
    transition: 'opacity 0.15s ease',
  },
  errorBanner: {
    display: 'flex',
    alignItems: 'center',
    gap: '8px',
    backgroundColor: '#fafafa',
    border: '1px solid #09090b',
    padding: '12px 16px',
    borderRadius: '6px',
    marginBottom: '20px',
    fontSize: '13.5px',
    color: '#09090b',
    fontWeight: '500',
  },
};

const EvaluationHistoryPage: React.FC = () => {
  const { id } = useParams<{ id?: string }>();
  const navigate = useNavigate();

  // List & grouping state
  const [items, setItems] = useState<EvaluationListItem[]>([]);
  const [listLoading, setListLoading] = useState(true);
  const [listError, setListError] = useState<string | null>(null);
  const [viewMode, setViewMode] = useState<'grouped' | 'flat'>('grouped');
  const [expandedBatches, setExpandedBatches] = useState<Record<number, boolean>>({});

  // Delete confirmation state
  const [confirmDeleteItemId, setConfirmDeleteItemId] = useState<number | null>(null);
  const [confirmDeleteBatchId, setConfirmDeleteBatchId] = useState<number | null>(null);
  const [deleting, setDeleting] = useState(false);

  // Detail state
  const [detail, setDetail] = useState<EvaluationResponse | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);

  // Evaluation execution state
  const [evaluating, setEvaluating] = useState(false);
  const [evalError, setEvalError] = useState<string | null>(null);

  const selectedId = id ? parseInt(id, 10) : null;

  const handleRunEvaluation = async () => {
    if (!detail) return;
    setEvaluating(true);
    setEvalError(null);
    try {
      const result = await runSubmissionEvaluation(detail.id);
      setDetail((prev) => (prev ? { ...prev, status: 'completed', evaluation_result: result } : null));
      setItems((prev) =>
        prev.map((item) => (item.id === detail.id ? { ...item, status: 'completed' } : item))
      );
    } catch (err) {
      setEvalError(extractApiError(err));
    } finally {
      setEvaluating(false);
    }
  };

  // Load list
  const loadList = useCallback(async () => {
    setListLoading(true);
    setListError(null);
    try {
      const data = await listEvaluations(1, 100);
      setItems(data.items);
    } catch (err) {
      setListError(extractApiError(err));
    } finally {
      setListLoading(false);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    listEvaluations(1, 100)
      .then((data) => {
        if (cancelled) return;
        setItems(data.items);
        if (selectedId !== null) {
          const match = data.items.find((it) => it.id === selectedId);
          if (match?.batch_id) {
            setExpandedBatches((prev) => ({ ...prev, [match.batch_id!]: true }));
          }
        }
      })
      .catch((err) => {
        if (!cancelled) setListError(extractApiError(err));
      })
      .finally(() => {
        if (!cancelled) setListLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedId]);

  // Load detail on id change
  useEffect(() => {
    if (selectedId === null) {
      return;
    }

    let cancelled = false;
    getEvaluation(selectedId)
      .then((data) => {
        if (!cancelled) {
          setDetail(data);
          setDetailError(null);
          setDetailLoading(false);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setDetailError(extractApiError(err));
          setDetailLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [selectedId]);

  const handleSelectItem = (itemId: number) => {
    setConfirmDeleteItemId(null);
    setConfirmDeleteBatchId(null);
    if (itemId !== selectedId) {
      setDetailLoading(true);
      setDetailError(null);
      navigate(`/history/${itemId}`);
    }
  };

  const toggleBatchGroup = (batchId: number) => {
    setExpandedBatches((prev) => ({ ...prev, [batchId]: !prev[batchId] }));
  };

  const handleDeleteSubmission = async (targetId: number) => {
    setDeleting(true);
    try {
      await deleteEvaluation(targetId);
      setItems((prev) => prev.filter((it) => it.id !== targetId));
      setConfirmDeleteItemId(null);
      if (selectedId === targetId) {
        setDetail(null);
        navigate('/history');
      }
    } catch (err) {
      setEvalError(extractApiError(err));
    } finally {
      setDeleting(false);
    }
  };

  const handleDeleteBatchGroup = async (batchId: number) => {
    setDeleting(true);
    try {
      const deletingSelected =
        selectedId !== null && items.some((it) => it.id === selectedId && it.batch_id === batchId);
      await deleteBatch(batchId);
      setItems((prev) => prev.filter((it) => it.batch_id !== batchId));
      setConfirmDeleteBatchId(null);
      if (deletingSelected) {
        setDetail(null);
        navigate('/history');
      }
    } catch (err) {
      setListError(extractApiError(err));
    } finally {
      setDeleting(false);
    }
  };

  // Build chronological grouped feed merging standalone items and batch accordion groups
  const groupedEntries = useMemo(() => {
    type FeedEntry =
      | { kind: 'single'; item: EvaluationListItem; sortKey: number }
      | {
          kind: 'batch';
          batchId: number;
          filename: string;
          items: EvaluationListItem[];
          latestDate: string;
          sortKey: number;
        };

    const batchBuckets = new Map<number, { filename: string; items: EvaluationListItem[] }>();
    const entries: FeedEntry[] = [];

    for (const item of items) {
      if (item.batch_id !== null && item.batch_id !== undefined) {
        let bucket = batchBuckets.get(item.batch_id);
        if (!bucket) {
          bucket = {
            filename: item.batch_filename || `Batch #${item.batch_id}`,
            items: [],
          };
          batchBuckets.set(item.batch_id, bucket);
          entries.push({
            kind: 'batch',
            batchId: item.batch_id,
            filename: bucket.filename,
            items: bucket.items,
            latestDate: item.created_at,
            sortKey: item.id,
          });
        }
        bucket.items.push(item);
      } else {
        entries.push({
          kind: 'single',
          item,
          sortKey: item.id,
        });
      }
    }
    return entries;
  }, [items]);

  const renderSubmissionCard = (
    item: EvaluationListItem,
    { showBatchName = false, maxQuestionLen = 95 }: { showBatchName?: boolean; maxQuestionLen?: number } = {}
  ) => {
    const isSelected = item.id === selectedId;
    const isConfirmingDelete = confirmDeleteItemId === item.id;
    return (
      <li
        key={item.id}
        style={{
          ...styles.listItem,
          ...(isSelected ? styles.listItemActive : {}),
        }}
        onClick={() => handleSelectItem(item.id)}
      >
        <div style={styles.itemHeader}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
            <span style={styles.itemId}>#{item.id}</span>
            {item.record_identifier && (
              <span style={styles.recordTag}>{item.record_identifier}</span>
            )}
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
            <StatusBadge status={item.status} size="sm" />
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                setConfirmDeleteBatchId(null);
                setConfirmDeleteItemId(isConfirmingDelete ? null : item.id);
              }}
              style={styles.cardTrashBtn}
              title="Delete record"
              aria-label={`Delete submission #${item.id}`}
            >
              <Trash2 size={13} />
            </button>
          </div>
        </div>

        {isConfirmingDelete && (
          <div style={styles.inlineConfirmRow} onClick={(e) => e.stopPropagation()}>
            <span style={styles.inlineConfirmText}>Delete #{item.id}?</span>
            <div style={{ display: 'flex', gap: '6px' }}>
              <button
                type="button"
                disabled={deleting}
                onClick={() => handleDeleteSubmission(item.id)}
                style={styles.inlineConfirmDangerBtn}
              >
                {deleting ? 'Deleting…' : 'Confirm'}
              </button>
              <button
                type="button"
                disabled={deleting}
                onClick={() => setConfirmDeleteItemId(null)}
                style={styles.inlineConfirmCancelBtn}
              >
                Cancel
              </button>
            </div>
          </div>
        )}

        <p style={styles.itemQuestion}>{truncate(item.question, maxQuestionLen)}</p>
        <div style={styles.itemFooter}>
          <span style={styles.itemDate}>
            <Clock size={12} />
            {formatRelativeTime(item.created_at)}
            {showBatchName && item.batch_filename && ` · ${truncate(item.batch_filename, 18)}`}
          </span>
          <ChevronRight size={14} color="#71717a" />
        </div>
      </li>
    );
  };

  return (
    <div style={styles.page}>
      {/* ── Left Column: Submissions List ── */}
      <aside style={styles.listPanel}>
        <div style={styles.listHeader}>
          <div style={styles.listTitleGroup}>
            <h2 style={styles.listTitle}>Submissions</h2>
            {items.length > 0 && (
              <span style={styles.countBadge}>{items.length}</span>
            )}
          </div>
          <div style={styles.headerControls}>
            <div style={styles.viewSwitch}>
              <button
                type="button"
                onClick={() => setViewMode('grouped')}
                style={{
                  ...styles.viewSwitchBtn,
                  ...(viewMode === 'grouped' ? styles.viewSwitchBtnActive : {}),
                }}
              >
                Grouped
              </button>
              <button
                type="button"
                onClick={() => setViewMode('flat')}
                style={{
                  ...styles.viewSwitchBtn,
                  ...(viewMode === 'flat' ? styles.viewSwitchBtnActive : {}),
                }}
              >
                All
              </button>
            </div>
            <button
              style={styles.refreshBtn}
              onClick={loadList}
              disabled={listLoading}
              title="Refresh history"
              aria-label="Refresh history"
            >
              <RotateCw
                size={15}
                style={{
                  animation: listLoading ? 'spin 1s linear infinite' : undefined,
                }}
              />
            </button>
          </div>
        </div>

        {listLoading && (
          <div style={styles.centerMessage}>
            <RotateCw size={18} style={{ animation: 'spin 1s linear infinite' }} />
            <span>Loading submissions…</span>
          </div>
        )}

        {listError && (
          <div style={styles.errorBox}>
            <AlertCircle size={16} />
            <p>{listError}</p>
            <button style={styles.retryBtn} onClick={loadList}>
              Retry
            </button>
          </div>
        )}

        {!listLoading && !listError && items.length === 0 && (
          <div style={styles.emptyState}>
            <Inbox size={32} strokeWidth={1.5} color="#71717a" />
            <h4 style={styles.emptyTitle}>No Submissions Yet</h4>
            <p style={styles.emptyText}>
              Create a new evaluation to start building your evaluation history.
            </p>
          </div>
        )}

        {!listLoading && items.length > 0 && (
          <ul style={styles.list}>
            {viewMode === 'flat'
              ? items.map((item) => renderSubmissionCard(item, { showBatchName: true }))
              : groupedEntries.map((entry) => {
                  if (entry.kind === 'single') {
                    return renderSubmissionCard(entry.item);
                  }

                  const isExpanded = Boolean(expandedBatches[entry.batchId]);
                  const containsSelected = entry.items.some((it) => it.id === selectedId);
                  const isConfirmingBatchDelete = confirmDeleteBatchId === entry.batchId;

                  return (
                    <li key={`batch-${entry.batchId}`} style={styles.batchGroupWrapper}>
                      {/* Notification-style collapsible batch bar */}
                      <div
                        role="button"
                        tabIndex={0}
                        onClick={() => toggleBatchGroup(entry.batchId)}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter' || e.key === ' ') {
                            e.preventDefault();
                            toggleBatchGroup(entry.batchId);
                          }
                        }}
                        style={{
                          ...styles.batchGroupBar,
                          ...(containsSelected && !isExpanded ? styles.batchGroupBarHighlighted : {}),
                        }}
                      >
                        <div style={styles.batchBarLeft}>
                          <div style={styles.batchIconBox}>
                            <Layers size={14} color="#09090b" />
                          </div>
                          <div style={styles.batchTextBlock}>
                            <div style={styles.batchTitleRow}>
                              <span style={styles.batchFilename} title={entry.filename}>
                                {entry.filename}
                              </span>
                              <span style={styles.batchCountPill}>{entry.items.length}</span>
                            </div>
                            <span style={styles.batchMetaText}>
                              Batch #{entry.batchId} &middot; {formatRelativeTime(entry.latestDate)}
                            </span>
                          </div>
                        </div>

                        <div style={styles.batchBarRight}>
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              setConfirmDeleteItemId(null);
                              setConfirmDeleteBatchId(
                                isConfirmingBatchDelete ? null : entry.batchId
                              );
                            }}
                            style={styles.cardTrashBtn}
                            title={`Delete entire Batch #${entry.batchId}`}
                            aria-label={`Delete Batch #${entry.batchId}`}
                          >
                            <Trash2 size={13} />
                          </button>
                          <span style={styles.chevronBox}>
                            {isExpanded ? <ChevronDown size={16} /> : <ChevronRight size={16} />}
                          </span>
                        </div>
                      </div>

                      {isConfirmingBatchDelete && (
                        <div style={{ ...styles.inlineConfirmRow, marginTop: '6px' }}>
                          <span style={styles.inlineConfirmText}>
                            Delete batch &amp; {entry.items.length} items?
                          </span>
                          <div style={{ display: 'flex', gap: '6px' }}>
                            <button
                              type="button"
                              disabled={deleting}
                              onClick={() => handleDeleteBatchGroup(entry.batchId)}
                              style={styles.inlineConfirmDangerBtn}
                            >
                              {deleting ? 'Deleting…' : 'Confirm'}
                            </button>
                            <button
                              type="button"
                              disabled={deleting}
                              onClick={() => setConfirmDeleteBatchId(null)}
                              style={styles.inlineConfirmCancelBtn}
                            >
                              Cancel
                            </button>
                          </div>
                        </div>
                      )}

                      {isExpanded && (
                        <ul style={styles.nestedList}>
                          {entry.items.map((item) =>
                            renderSubmissionCard(item, { maxQuestionLen: 85 })
                          )}
                        </ul>
                      )}
                    </li>
                  );
                })}
          </ul>
        )}
      </aside>

      {/* ── Right Column: Submission Detail View ── */}
      <section style={styles.detailPanel}>
        {selectedId === null && (
          <div style={styles.emptyPlaceholder}>
            <div style={styles.placeholderIconCircle}>
              <FileText size={32} strokeWidth={1.5} color="#09090b" />
            </div>
            <h3 style={styles.placeholderTitle}>Select an Evaluation</h3>
            <p style={styles.placeholderSubtitle}>
              Click on any submission on the left to inspect its question, response, and reference context.
            </p>
          </div>
        )}

        {selectedId !== null && detailLoading && (
          <div style={styles.emptyPlaceholder}>
            <RotateCw size={24} style={{ animation: 'spin 1s linear infinite' }} />
            <p style={{ marginTop: '12px', fontSize: '15px', color: '#52525b' }}>
              Fetching submission #{selectedId}…
            </p>
          </div>
        )}

        {selectedId !== null && !detailLoading && detailError && (
          <div style={styles.emptyPlaceholder}>
            <AlertCircle size={32} color="#09090b" />
            <h4 style={{ marginTop: '12px', fontSize: '16px', color: '#09090b' }}>
              Could not load submission
            </h4>
            <p style={{ fontSize: '14px', color: '#52525b' }}>{detailError}</p>
          </div>
        )}

        {selectedId !== null && detail && !detailLoading && (
          <div style={styles.detailContainer}>
            {/* Detail Top Header */}
            <div style={styles.detailHeader}>
              <div style={styles.detailHeaderTop}>
                <div style={styles.detailTitleGroup}>
                  <div style={styles.detailIdPill}>
                    <Hash size={14} />
                    <span>{detail.id}</span>
                  </div>
                  <h1 style={styles.detailTitle}>Evaluation Record</h1>
                  <StatusBadge status={detail.status} size="md" />
                </div>

                {confirmDeleteItemId === detail.id ? (
                  <div style={styles.detailDeleteConfirm}>
                    <span style={styles.inlineConfirmText}>Delete this record?</span>
                    <button
                      type="button"
                      disabled={deleting}
                      onClick={() => handleDeleteSubmission(detail.id)}
                      style={styles.inlineConfirmDangerBtn}
                    >
                      {deleting ? 'Deleting…' : 'Yes, Delete'}
                    </button>
                    <button
                      type="button"
                      disabled={deleting}
                      onClick={() => setConfirmDeleteItemId(null)}
                      style={styles.inlineConfirmCancelBtn}
                    >
                      Cancel
                    </button>
                  </div>
                ) : (
                  <button
                    type="button"
                    onClick={() => setConfirmDeleteItemId(detail.id)}
                    style={styles.detailDeleteBtn}
                  >
                    <Trash2 size={14} />
                    <span>Delete</span>
                  </button>
                )}
              </div>

              <div style={styles.detailMetaRow}>
                <span style={styles.metaItem}>
                  <Calendar size={14} />
                  <span>Submitted {formatFullDate(detail.created_at)}</span>
                </span>
              </div>
            </div>

            {evalError && (
              <div style={resultStyles.errorBanner}>
                <AlertCircle size={16} color="#09090b" />
                <span>{evalError}</span>
              </div>
            )}

            {detail.evaluation_result ? (
              <EvaluationResultsView
                result={detail.evaluation_result}
                onRerun={handleRunEvaluation}
                evaluating={evaluating}
              />
            ) : (
              /* Run Evaluation Action Banner */
              <div style={resultStyles.actionBanner}>
                <div style={resultStyles.actionBannerLeft}>
                  <div style={resultStyles.actionBannerIcon}>
                    <Zap size={20} color="#09090b" strokeWidth={2.2} />
                  </div>
                  <div>
                    <h4 style={resultStyles.actionBannerTitle}>Ready for Automated Evaluation</h4>
                    <p style={resultStyles.actionBannerDesc}>
                      Run the full Milestone 3 pipeline: retrieve benchmark evidence from ChromaDB and evaluate Relevance, Accuracy, Hallucination Risk, Completeness, and Verdict.
                    </p>
                  </div>
                </div>

                <button
                  onClick={handleRunEvaluation}
                  disabled={evaluating}
                  style={resultStyles.primaryRunBtn}
                >
                  <Zap size={16} color="#ffffff" />
                  <span>{evaluating ? 'Running Evaluation…' : 'Run Evaluation'}</span>
                </button>
              </div>
            )}

            {/* Sections */}
            <DetailSection label="Question / Prompt" value={detail.question} />
            <DetailSection label="AI-Generated Response" value={detail.ai_response} />
            <DetailSection
              label="Reference Answer (Ground Truth)"
              value={detail.reference_answer}
              placeholder="No reference answer provided with this submission."
            />
            <DetailSection
              label="Source Document Context"
              value={detail.source_document}
              placeholder="No source document text supplied with this submission."
            />
          </div>
        )}
      </section>
    </div>
  );
};

const styles: Record<string, React.CSSProperties> = {
  page: {
    display: 'flex',
    height: '100%',
    overflow: 'hidden',
    backgroundColor: '#ffffff',
  },

  // Left List Panel
  listPanel: {
    width: '400px',
    minWidth: '320px',
    borderRight: '1px solid #e4e4e7',
    display: 'flex',
    flexDirection: 'column',
    overflow: 'hidden',
    backgroundColor: '#fafafa',
  },
  listHeader: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    padding: '20px 18px',
    borderBottom: '1px solid #e4e4e7',
    backgroundColor: '#ffffff',
  },
  listTitleGroup: {
    display: 'flex',
    alignItems: 'center',
    gap: '8px',
  },
  listTitle: {
    fontSize: '16px',
    fontWeight: '800',
    color: '#09090b',
    letterSpacing: '-0.3px',
  },
  countBadge: {
    fontSize: '11px',
    fontWeight: '800',
    padding: '1px 6px',
    borderRadius: '10px',
    backgroundColor: '#f4f4f6',
    border: '1px solid #e4e4e7',
    color: '#09090b',
  },
  refreshBtn: {
    background: '#ffffff',
    border: '1px solid #e4e4e7',
    borderRadius: '6px',
    cursor: 'pointer',
    padding: '6px 8px',
    color: '#09090b',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    transition: 'background-color 0.15s',
  },
  headerControls: {
    display: 'flex',
    alignItems: 'center',
    gap: '8px',
  },
  viewSwitch: {
    display: 'inline-flex',
    backgroundColor: '#f4f4f5',
    borderRadius: '6px',
    padding: '2px',
    border: '1px solid #e4e4e7',
  },
  viewSwitchBtn: {
    border: 'none',
    backgroundColor: 'transparent',
    color: '#52525b',
    fontSize: '11.5px',
    fontWeight: '600',
    padding: '4px 9px',
    borderRadius: '4px',
    cursor: 'pointer',
  },
  viewSwitchBtnActive: {
    backgroundColor: '#09090b',
    color: '#ffffff',
  },
  batchGroupWrapper: {
    display: 'flex',
    flexDirection: 'column',
  },
  batchGroupBar: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: '10px',
    padding: '12px 14px',
    backgroundColor: '#ffffff',
    border: '1px solid #e4e4e7',
    borderRadius: '8px',
    cursor: 'pointer',
    boxShadow: '0 1px 2px rgba(0, 0, 0, 0.02)',
    transition: 'all 0.15s ease',
  },
  batchGroupBarHighlighted: {
    border: '1.5px solid #09090b',
    backgroundColor: '#fafafa',
  },
  batchBarLeft: {
    display: 'flex',
    alignItems: 'center',
    gap: '10px',
    minWidth: 0,
    flex: 1,
  },
  batchIconBox: {
    width: '30px',
    height: '30px',
    borderRadius: '6px',
    backgroundColor: '#f4f4f5',
    border: '1px solid #e4e4e7',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    flexShrink: 0,
  },
  batchTextBlock: {
    display: 'flex',
    flexDirection: 'column',
    minWidth: 0,
    flex: 1,
  },
  batchTitleRow: {
    display: 'flex',
    alignItems: 'center',
    gap: '6px',
  },
  batchFilename: {
    fontSize: '13.5px',
    fontWeight: '700',
    color: '#09090b',
    whiteSpace: 'nowrap',
    overflow: 'hidden',
    textOverflow: 'ellipsis',
  },
  batchCountPill: {
    fontSize: '10.5px',
    fontWeight: '800',
    padding: '1px 6px',
    borderRadius: '100px',
    backgroundColor: '#09090b',
    color: '#ffffff',
    flexShrink: 0,
  },
  batchMetaText: {
    fontSize: '11.5px',
    color: '#71717a',
    marginTop: '2px',
  },
  batchBarRight: {
    display: 'flex',
    alignItems: 'center',
    gap: '4px',
    flexShrink: 0,
  },
  chevronBox: {
    display: 'flex',
    alignItems: 'center',
    color: '#52525b',
    paddingLeft: '2px',
  },
  nestedList: {
    listStyle: 'none',
    margin: '6px 0 4px 12px',
    padding: '0 0 0 10px',
    borderLeft: '2px solid #d4d4d8',
    display: 'flex',
    flexDirection: 'column',
    gap: '6px',
  },
  recordTag: {
    fontSize: '10.5px',
    fontWeight: '700',
    color: '#52525b',
    backgroundColor: '#f4f4f5',
    border: '1px solid #e4e4e7',
    padding: '1px 6px',
    borderRadius: '4px',
  },
  cardTrashBtn: {
    background: 'transparent',
    border: '1px solid transparent',
    borderRadius: '4px',
    color: '#71717a',
    cursor: 'pointer',
    padding: '4px',
    display: 'inline-flex',
    alignItems: 'center',
    justifyContent: 'center',
  },
  inlineConfirmRow: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: '8px',
    padding: '6px 8px',
    backgroundColor: '#fef2f2',
    border: '1px solid #fecaca',
    borderRadius: '6px',
    marginBottom: '8px',
  },
  inlineConfirmText: {
    fontSize: '12px',
    fontWeight: '700',
    color: '#b91c1c',
  },
  inlineConfirmDangerBtn: {
    padding: '3px 9px',
    fontSize: '11.5px',
    fontWeight: '700',
    backgroundColor: '#b91c1c',
    color: '#ffffff',
    border: 'none',
    borderRadius: '4px',
    cursor: 'pointer',
  },
  inlineConfirmCancelBtn: {
    padding: '3px 9px',
    fontSize: '11.5px',
    fontWeight: '600',
    backgroundColor: '#ffffff',
    color: '#52525b',
    border: '1px solid #d4d4d8',
    borderRadius: '4px',
    cursor: 'pointer',
  },
  list: {
    listStyle: 'none',
    overflowY: 'auto',
    flex: 1,
    padding: '10px',
    display: 'flex',
    flexDirection: 'column',
    gap: '6px',
  },
  listItem: {
    padding: '14px 16px',
    borderRadius: '8px',
    cursor: 'pointer',
    backgroundColor: '#ffffff',
    border: '1px solid #e4e4e7',
    boxShadow: 'none',
    transition: 'all 0.15s ease',
  },
  listItemActive: {
    border: '1.5px solid #09090b',
    backgroundColor: '#fafafa',
    boxShadow: '0 2px 6px rgba(0, 0, 0, 0.08)',
  },
  itemHeader: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginBottom: '8px',
  },
  itemId: {
    fontSize: '13px',
    fontWeight: '800',
    color: '#09090b',
    fontVariantNumeric: 'tabular-nums',
  },
  itemQuestion: {
    fontSize: '14px',
    fontWeight: '500',
    color: '#09090b',
    lineHeight: '1.5',
    marginBottom: '10px',
  },
  itemFooter: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  itemDate: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '4px',
    fontSize: '12px',
    color: '#71717a',
    fontWeight: '500',
  },
  centerMessage: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    gap: '8px',
    padding: '40px 16px',
    fontSize: '14px',
    color: '#71717a',
  },
  errorBox: {
    margin: '16px',
    padding: '16px',
    borderRadius: '8px',
    border: '1px solid #09090b',
    backgroundColor: '#ffffff',
    fontSize: '13px',
    color: '#09090b',
  },
  retryBtn: {
    marginTop: '10px',
    padding: '6px 14px',
    fontSize: '12px',
    fontWeight: '600',
    backgroundColor: '#09090b',
    color: '#ffffff',
    border: 'none',
    borderRadius: '4px',
    cursor: 'pointer',
  },
  emptyState: {
    padding: '60px 24px',
    textAlign: 'center',
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
  },
  emptyTitle: {
    fontSize: '15px',
    fontWeight: '700',
    color: '#09090b',
    marginTop: '12px',
    marginBottom: '4px',
  },
  emptyText: {
    fontSize: '13px',
    color: '#71717a',
    lineHeight: '1.5',
  },

  // Right Detail Panel
  detailPanel: {
    flex: 1,
    overflowY: 'auto',
    backgroundColor: '#ffffff',
    minWidth: 0,
  },
  emptyPlaceholder: {
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    justifyContent: 'center',
    height: '100%',
    padding: '48px',
    textAlign: 'center',
  },
  placeholderIconCircle: {
    width: '64px',
    height: '64px',
    borderRadius: '50%',
    backgroundColor: '#f4f4f6',
    border: '1px solid #e4e4e7',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: '16px',
  },
  placeholderTitle: {
    fontSize: '18px',
    fontWeight: '700',
    color: '#09090b',
    marginBottom: '6px',
    letterSpacing: '-0.3px',
  },
  placeholderSubtitle: {
    fontSize: '14px',
    color: '#52525b',
    maxWidth: '420px',
    lineHeight: '1.6',
  },
  detailContainer: {
    padding: '36px 40px 64px',
    maxWidth: '900px',
  },
  detailHeader: {
    paddingBottom: '20px',
    borderBottom: '1px solid #e4e4e7',
    marginBottom: '24px',
  },
  detailHeaderTop: {
    display: 'flex',
    alignItems: 'flex-start',
    justifyContent: 'space-between',
    gap: '12px',
    flexWrap: 'wrap',
  },
  detailDeleteBtn: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '6px',
    padding: '7px 12px',
    fontSize: '13px',
    fontWeight: '600',
    color: '#b91c1c',
    backgroundColor: '#ffffff',
    border: '1px solid #fecaca',
    borderRadius: '6px',
    cursor: 'pointer',
  },
  detailDeleteConfirm: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '8px',
    padding: '5px 10px',
    backgroundColor: '#fef2f2',
    border: '1px solid #fecaca',
    borderRadius: '6px',
  },
  detailTitleGroup: {
    display: 'flex',
    alignItems: 'center',
    gap: '12px',
    marginBottom: '8px',
    flexWrap: 'wrap',
  },
  detailIdPill: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '3px',
    padding: '2px 8px',
    backgroundColor: '#09090b',
    color: '#ffffff',
    borderRadius: '4px',
    fontSize: '12px',
    fontWeight: '800',
  },
  detailTitle: {
    fontSize: '24px',
    fontWeight: '800',
    letterSpacing: '-0.5px',
    color: '#09090b',
  },
  detailMetaRow: {
    display: 'flex',
    alignItems: 'center',
    gap: '16px',
  },
  metaItem: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '6px',
    fontSize: '13px',
    color: '#71717a',
    fontWeight: '500',
  },
  pendingCallout: {
    display: 'flex',
    gap: '14px',
    padding: '16px 18px',
    backgroundColor: '#fafafa',
    border: '1px solid #e4e4e7',
    borderRadius: '8px',
    marginBottom: '28px',
  },
  calloutIcon: {
    color: '#09090b',
    paddingTop: '2px',
    flexShrink: 0,
  },
  calloutBody: {
    flex: 1,
  },
  calloutTitle: {
    fontSize: '14px',
    fontWeight: '700',
    color: '#09090b',
    marginBottom: '4px',
  },
  calloutText: {
    fontSize: '13px',
    color: '#52525b',
    lineHeight: '1.6',
  },
};

export default EvaluationHistoryPage;
