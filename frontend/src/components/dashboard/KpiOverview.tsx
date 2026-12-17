import React from 'react';
import type { DashboardSummaryResponse } from '../../types/evaluation';

interface KpiOverviewProps {
  data: DashboardSummaryResponse;
}

function getScoreTone(score: number | null): string {
  if (score === null) return '#71717a';
  if (score >= 7.5) return '#15803d';
  if (score >= 4.5) return '#b45309';
  return '#b91c1c';
}

const KpiOverview: React.FC<KpiOverviewProps> = ({ data }) => {
  const total = data.total_evaluated;
  const halStats = data.hallucination_stats;

  const cards = [
    {
      label: 'Total Evaluations',
      value: String(total),
      unit: '',
      valueColor: '#09090b',
      context:
        total > 0
          ? `${data.batch_item_count} batch · ${data.single_count} single (${data.total_batches} ${data.total_batches === 1 ? 'batch' : 'batches'})`
          : 'No evaluations matching active filters',
    },
    {
      label: 'Pass Rate',
      value: total > 0 ? `${data.pass_rate_pct.toFixed(1)}%` : '—',
      unit: '',
      valueColor: total > 0 ? (data.pass_rate_pct >= 75 ? '#15803d' : data.pass_rate_pct >= 50 ? '#b45309' : '#b91c1c') : '#71717a',
      context: total > 0 ? `${data.pass_count} of ${total} passed` : 'Sample size n = 0',
    },
    {
      label: 'Average Overall Score',
      value: data.average_overall_score !== null ? data.average_overall_score.toFixed(2) : '—',
      unit: data.average_overall_score !== null ? ' / 10' : '',
      valueColor: getScoreTone(data.average_overall_score),
      context: total > 0 ? `Weighted composite (n = ${total})` : 'No scored responses available',
    },
    {
      label: 'Hallucination Rate',
      value: total > 0 ? `${halStats.hallucination_frequency_pct.toFixed(1)}%` : '—',
      unit: '',
      valueColor:
        total > 0
          ? halStats.hallucination_frequency_pct > 25
            ? '#b91c1c'
            : halStats.hallucination_frequency_pct > 0
            ? '#b45309'
            : '#15803d'
          : '#71717a',
      context:
        total > 0
          ? `${halStats.responses_with_hallucinations} of ${total} responses flagged`
          : 'Sample size n = 0',
    },
  ];

  return (
    <section aria-label="KPI Overview" style={styles.grid}>
      {cards.map((card) => (
        <div key={card.label} style={styles.card}>
          <span style={styles.label}>{card.label}</span>
          <div style={styles.valueRow}>
            <span style={{ ...styles.value, color: card.valueColor }}>{card.value}</span>
            {card.unit && <span style={styles.unit}>{card.unit}</span>}
          </div>
          <span style={styles.context}>{card.context}</span>
        </div>
      ))}
    </section>
  );
};

const styles: Record<string, React.CSSProperties> = {
  grid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))',
    gap: '12px',
  },
  card: {
    backgroundColor: '#fafafa',
    border: '1px solid #e4e4e7',
    borderRadius: '8px',
    padding: '16px 18px',
    display: 'flex',
    flexDirection: 'column',
    gap: '6px',
  },
  label: {
    fontSize: '12px',
    fontWeight: '600',
    color: '#52525b',
  },
  valueRow: {
    display: 'flex',
    alignItems: 'baseline',
    gap: '3px',
  },
  value: {
    fontSize: '28px',
    fontWeight: '800',
    letterSpacing: '-0.5px',
    lineHeight: 1.15,
    fontVariantNumeric: 'tabular-nums',
  },
  unit: {
    fontSize: '14px',
    fontWeight: '600',
    color: '#71717a',
  },
  context: {
    fontSize: '12px',
    color: '#71717a',
    lineHeight: '1.4',
  },
};

export default KpiOverview;
