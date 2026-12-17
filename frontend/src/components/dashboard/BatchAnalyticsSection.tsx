import React from 'react';
import { Link } from 'react-router-dom';
import { Download, Eye } from '../icons';
import { getBatchPdfUrl } from '../../api/evaluationApi';
import type { BatchTrendPoint } from '../../types/evaluation';

interface BatchAnalyticsSectionProps {
  trends: BatchTrendPoint[];
  onSelectBatch: (batchId: number) => void;
  activeBatchId: string;
}

const BatchTrendChart: React.FC<{ trends: BatchTrendPoint[] }> = ({ trends }) => {
  const width = 680;
  const height = 190;
  const padL = 34;
  const padR = 20;
  const padT = 14;
  const padB = 30;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;

  const getX = (idx: number) => padL + (idx / Math.max(1, trends.length - 1)) * plotW;
  const getY = (score: number | null) => {
    const s = score ?? 0;
    return padT + plotH - (Math.max(0, Math.min(10, s)) / 10) * plotH;
  };

  const series = [
    { key: 'average_overall_score' as const, label: 'Overall Score', color: '#09090b', width: 2.2 },
    { key: 'average_accuracy' as const, label: 'Accuracy', color: '#16a34a', width: 1.7 },
    { key: 'average_completeness' as const, label: 'Completeness', color: '#d97706', width: 1.7 },
  ];

  return (
    <div style={styles.trendWrapper}>
      <div style={styles.trendLegend}>
        {series.map((s) => (
          <span key={s.key} style={styles.legendItem}>
            <span style={{ ...styles.legendLine, backgroundColor: s.color }} />
            <span>{s.label}</span>
          </span>
        ))}
      </div>
      <svg viewBox={`0 0 ${width} ${height}`} style={{ width: '100%', maxHeight: '200px', display: 'block' }}>
        {[0, 2.5, 5, 7.5, 10].map((tick) => {
          const y = getY(tick);
          return (
            <g key={tick}>
              <line x1={padL} y1={y} x2={width - padR} y2={y} stroke="#f4f4f5" strokeWidth="1" />
              <text x={padL - 6} y={y + 3} textAnchor="end" fontSize="10" fill="#71717a">
                {tick}
              </text>
            </g>
          );
        })}

        {series.map((s) => {
          const pts = trends.map((t, i) => `${getX(i)},${getY(t[s.key])}`).join(' ');
          return (
            <g key={s.key}>
              <polyline fill="none" stroke={s.color} strokeWidth={s.width} points={pts} />
              {trends.map((t, i) => (
                <circle
                  key={`${s.key}-${t.batch_id}`}
                  cx={getX(i)}
                  cy={getY(t[s.key])}
                  r="3.5"
                  fill={s.color}
                  stroke="#ffffff"
                  strokeWidth="1.5"
                >
                  <title>{`Batch #${t.batch_id} (${t.filename}) — ${s.label}: ${(t[s.key] ?? 0).toFixed(2)} / 10`}</title>
                </circle>
              ))}
            </g>
          );
        })}

        {trends.map((t, i) => (
          <text
            key={t.batch_id}
            x={getX(i)}
            y={height - 8}
            textAnchor="middle"
            fontSize="10"
            fontWeight="600"
            fill="#52525b"
          >
            B#{t.batch_id}
          </text>
        ))}
      </svg>
    </div>
  );
};

const BatchAnalyticsSection: React.FC<BatchAnalyticsSectionProps> = ({
  trends,
  onSelectBatch,
  activeBatchId,
}) => {
  const showTrendChart = trends.length >= 3;

  return (
    <section aria-label="Batch Analytics" style={styles.section}>
      <div style={styles.headerRow}>
        <div>
          <h2 style={styles.title}>Batch Analytics</h2>
          <p style={styles.sub}>
            Comparison across uploaded CSV evaluation batches ({trends.length}{' '}
            {trends.length === 1 ? 'batch' : 'batches'})
          </p>
        </div>

        <Link to="/batch" style={styles.manageLink}>
          Open Batch Evaluation &rarr;
        </Link>
      </div>

      {trends.length === 0 ? (
        <div style={styles.emptyState}>
          No CSV batches uploaded yet. Upload a batch from the Batch Evaluation page to compare batch performance.
        </div>
      ) : (
        <>
          {showTrendChart && <BatchTrendChart trends={trends} />}

          <div style={styles.tableWrapper}>
            <table style={styles.table}>
              <thead>
                <tr style={styles.theadRow}>
                  <th style={styles.th}>Batch Name</th>
                  <th style={styles.thNum}>Evaluations</th>
                  <th style={styles.thNum}>Average Score</th>
                  <th style={styles.thNum}>Pass Rate</th>
                  <th style={styles.thNum}>Hallucination Rate</th>
                  <th style={styles.thRight}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {trends.map((bt) => {
                  const isActive = activeBatchId === String(bt.batch_id);
                  return (
                    <tr
                      key={bt.batch_id}
                      style={{
                        ...styles.tbodyRow,
                        ...(isActive ? styles.activeRow : {}),
                      }}
                    >
                      <td style={styles.tdName}>
                        <span style={styles.batchIdBadge}>#{bt.batch_id}</span>
                        <span title={bt.filename}>{bt.filename}</span>
                      </td>
                      <td style={styles.tdNum}>{bt.completed_items}</td>
                      <td style={{ ...styles.tdNum, fontWeight: '700' }}>
                        {bt.average_overall_score !== null ? `${bt.average_overall_score.toFixed(2)} / 10` : '—'}
                      </td>
                      <td style={styles.tdNum}>
                        {bt.completed_items > 0 ? `${bt.pass_rate_pct.toFixed(1)}%` : '—'}
                      </td>
                      <td style={styles.tdNum}>
                        {bt.completed_items > 0 ? `${bt.hallucination_frequency_pct.toFixed(1)}%` : '—'}
                      </td>
                      <td style={styles.tdActions}>
                        <button
                          type="button"
                          onClick={() => onSelectBatch(bt.batch_id)}
                          style={{
                            ...styles.actionBtn,
                            ...(isActive ? styles.actionBtnActive : {}),
                          }}
                          title="Filter dashboard to this batch"
                        >
                          <Eye size={13} />
                          <span>{isActive ? 'Filtered' : 'Inspect'}</span>
                        </button>
                        <a
                          href={getBatchPdfUrl(bt.batch_id)}
                          download={`verity_batch_${bt.batch_id}_report.pdf`}
                          style={styles.actionLink}
                          title="Export batch PDF report"
                        >
                          <Download size={13} />
                          <span>PDF</span>
                        </a>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
};

const styles: Record<string, React.CSSProperties> = {
  section: {
    display: 'flex',
    flexDirection: 'column',
    gap: '14px',
  },
  headerRow: {
    display: 'flex',
    alignItems: 'flex-end',
    justifyContent: 'space-between',
    gap: '12px',
    flexWrap: 'wrap',
  },
  title: {
    fontSize: '15px',
    fontWeight: '700',
    color: '#09090b',
    margin: '0 0 2px 0',
  },
  sub: {
    fontSize: '12.5px',
    color: '#71717a',
    margin: 0,
  },
  manageLink: {
    fontSize: '12.5px',
    fontWeight: '600',
    color: '#09090b',
    textDecoration: 'none',
  },
  emptyState: {
    padding: '24px 16px',
    textAlign: 'center',
    fontSize: '13px',
    color: '#71717a',
    backgroundColor: '#fafafa',
    border: '1px solid #e4e4e7',
    borderRadius: '8px',
  },
  trendWrapper: {
    backgroundColor: '#fafafa',
    border: '1px solid #e4e4e7',
    borderRadius: '8px',
    padding: '14px 16px',
  },
  trendLegend: {
    display: 'flex',
    gap: '16px',
    flexWrap: 'wrap',
    fontSize: '12px',
    color: '#52525b',
    marginBottom: '8px',
  },
  legendItem: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '6px',
    fontWeight: '600',
  },
  legendLine: {
    width: '12px',
    height: '2.5px',
    borderRadius: '2px',
    display: 'inline-block',
  },
  tableWrapper: {
    overflowX: 'auto',
    border: '1px solid #e4e4e7',
    borderRadius: '8px',
    backgroundColor: '#ffffff',
  },
  table: {
    width: '100%',
    borderCollapse: 'collapse',
    fontSize: '13px',
  },
  theadRow: {
    backgroundColor: '#fafafa',
    borderBottom: '1px solid #e4e4e7',
  },
  th: {
    textAlign: 'left',
    padding: '10px 14px',
    fontSize: '11.5px',
    fontWeight: '700',
    color: '#71717a',
  },
  thNum: {
    textAlign: 'right',
    padding: '10px 12px',
    fontSize: '11.5px',
    fontWeight: '700',
    color: '#71717a',
  },
  thRight: {
    textAlign: 'right',
    padding: '10px 14px',
    fontSize: '11.5px',
    fontWeight: '700',
    color: '#71717a',
  },
  tbodyRow: {
    borderBottom: '1px solid #f4f4f5',
  },
  activeRow: {
    backgroundColor: '#fafafa',
  },
  tdName: {
    padding: '11px 14px',
    fontWeight: '600',
    color: '#09090b',
    display: 'flex',
    alignItems: 'center',
    gap: '8px',
    whiteSpace: 'nowrap',
  },
  batchIdBadge: {
    fontSize: '11px',
    fontWeight: '700',
    color: '#52525b',
    backgroundColor: '#f4f4f5',
    border: '1px solid #e4e4e7',
    padding: '1px 6px',
    borderRadius: '4px',
  },
  tdNum: {
    padding: '11px 12px',
    textAlign: 'right',
    color: '#18181b',
    fontVariantNumeric: 'tabular-nums',
    whiteSpace: 'nowrap',
  },
  tdActions: {
    padding: '10px 14px',
    textAlign: 'right',
    whiteSpace: 'nowrap',
  },
  actionBtn: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '5px',
    padding: '4px 10px',
    marginRight: '6px',
    fontSize: '12px',
    fontWeight: '600',
    color: '#09090b',
    backgroundColor: '#ffffff',
    border: '1px solid #d4d4d8',
    borderRadius: '5px',
    cursor: 'pointer',
  },
  actionBtnActive: {
    backgroundColor: '#09090b',
    color: '#ffffff',
    borderColor: '#09090b',
  },
  actionLink: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '4px',
    padding: '4px 10px',
    fontSize: '12px',
    fontWeight: '600',
    color: '#09090b',
    backgroundColor: '#ffffff',
    border: '1px solid #d4d4d8',
    borderRadius: '5px',
    textDecoration: 'none',
  },
};

export default BatchAnalyticsSection;
