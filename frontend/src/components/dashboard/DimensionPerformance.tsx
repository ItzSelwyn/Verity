import React from 'react';
import type { DashboardSummaryResponse } from '../../types/evaluation';

interface DimensionPerformanceProps {
  data: DashboardSummaryResponse;
}

interface DimensionMetric {
  key: string;
  label: string;
  score: number | null;
  description: string;
}

function getBarColor(score: number | null): string {
  if (score === null) return '#d4d4d8';
  if (score >= 7.5) return '#16a34a';
  if (score >= 4.5) return '#d97706';
  return '#dc2626';
}

const DimensionPerformance: React.FC<DimensionPerformanceProps> = ({ data }) => {
  const faithfulnessAvg =
    data.score_distributions.find((d) => d.dimension === 'faithfulness')?.average_score ?? null;

  const dimensions: DimensionMetric[] = [
    {
      key: 'relevance',
      label: 'Relevance',
      score: data.average_relevance_score,
      description: 'How well the response addresses the question.',
    },
    {
      key: 'accuracy',
      label: 'Accuracy',
      score: data.average_accuracy_score,
      description: 'How factually correct the response is.',
    },
    {
      key: 'faithfulness',
      label: 'Faithfulness',
      score: faithfulnessAvg,
      description: 'How well the response is supported by the provided evidence or context.',
    },
    {
      key: 'completeness',
      label: 'Completeness',
      score: data.average_completeness_score,
      description: 'Whether the response covers the important aspects of the question.',
    },
  ].sort((a, b) => {
    if (a.score === null && b.score === null) return 0;
    if (a.score === null) return 1;
    if (b.score === null) return -1;
    return b.score - a.score;
  });

  return (
    <section aria-label="Dimension Performance" style={styles.section}>
      <div style={styles.headerRow}>
        <h2 style={styles.title}>Dimension Performance</h2>
        <span style={styles.scaleHint}>0–10 scale · sorted high to low</span>
      </div>

      {data.total_evaluated === 0 ? (
        <div style={styles.emptyState}>
          No dimension scores available for the active filter selection.
        </div>
      ) : (
        <div style={styles.list}>
          {dimensions.map((dim) => {
            const pct = dim.score !== null ? Math.max(0, Math.min(100, (dim.score / 10) * 100)) : 0;
            const barColor = getBarColor(dim.score);
            return (
              <div key={dim.key} style={styles.item}>
                <div style={styles.rowTop}>
                  <div style={styles.labelGroup} title={dim.description}>
                    <span style={styles.dimLabel}>{dim.label}</span>
                  </div>
                  <span style={styles.scoreText}>
                    {dim.score !== null ? (
                      <>
                        <strong>{dim.score.toFixed(2)}</strong>
                        <span style={styles.scoreMax}> / 10</span>
                      </>
                    ) : (
                      <span style={styles.scoreMax}>Unavailable</span>
                    )}
                  </span>
                </div>

                <div style={styles.track} aria-label={`${dim.label} score progress`}>
                  <div
                    style={{
                      ...styles.fill,
                      width: `${pct}%`,
                      backgroundColor: barColor,
                    }}
                  />
                </div>

                <p style={styles.desc}>{dim.description}</p>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
};

const styles: Record<string, React.CSSProperties> = {
  section: {
    display: 'flex',
    flexDirection: 'column',
    gap: '16px',
  },
  headerRow: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: '8px',
    flexWrap: 'wrap',
  },
  title: {
    fontSize: '15px',
    fontWeight: '700',
    color: '#09090b',
    margin: 0,
  },
  scaleHint: {
    fontSize: '12px',
    color: '#71717a',
  },
  emptyState: {
    padding: '32px 16px',
    textAlign: 'center',
    fontSize: '13px',
    color: '#71717a',
    backgroundColor: '#fafafa',
    border: '1px solid #e4e4e7',
    borderRadius: '8px',
  },
  list: {
    display: 'flex',
    flexDirection: 'column',
    gap: '14px',
  },
  item: {
    display: 'flex',
    flexDirection: 'column',
    gap: '5px',
  },
  rowTop: {
    display: 'flex',
    alignItems: 'baseline',
    justifyContent: 'space-between',
    gap: '8px',
  },
  labelGroup: {
    display: 'flex',
    alignItems: 'center',
    gap: '6px',
  },
  dimLabel: {
    fontSize: '13.5px',
    fontWeight: '700',
    color: '#09090b',
  },
  scoreText: {
    fontSize: '13.5px',
    color: '#09090b',
    fontVariantNumeric: 'tabular-nums',
  },
  scoreMax: {
    fontSize: '12px',
    color: '#71717a',
    fontWeight: '500',
  },
  track: {
    height: '7px',
    width: '100%',
    backgroundColor: '#f4f4f5',
    borderRadius: '999px',
    overflow: 'hidden',
  },
  fill: {
    height: '100%',
    borderRadius: '999px',
  },
  desc: {
    fontSize: '12px',
    color: '#71717a',
    margin: 0,
    lineHeight: '1.35',
  },
};

export default DimensionPerformance;
