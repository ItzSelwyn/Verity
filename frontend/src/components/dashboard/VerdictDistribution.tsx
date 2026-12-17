import React from 'react';

interface VerdictDistributionProps {
  passCount: number;
  needsImprovementCount: number;
  failCount: number;
  passRatePct: number;
  needsImprovementRatePct: number;
  failRatePct: number;
  total: number;
}

const VerdictDistribution: React.FC<VerdictDistributionProps> = ({
  passCount,
  needsImprovementCount,
  failCount,
  passRatePct,
  needsImprovementRatePct,
  failRatePct,
  total,
}) => {
  const radius = 58;
  const circumference = 2 * Math.PI * radius;

  const segments = [
    { label: 'Pass', count: passCount, pct: passRatePct, color: '#16a34a' },
    { label: 'Needs Improvement', count: needsImprovementCount, pct: needsImprovementRatePct, color: '#d97706' },
    { label: 'Fail', count: failCount, pct: failRatePct, color: '#dc2626' },
  ];

  let cumulativeOffset = 0;

  return (
    <section aria-label="Evaluation Verdict Distribution" style={styles.section}>
      <div style={styles.headerRow}>
        <h2 style={styles.title}>Evaluation Verdict Distribution</h2>
        <span style={styles.sampleBadge}>n = {total}</span>
      </div>

      {total === 0 ? (
        <div style={styles.emptyState}>
          No evaluated responses match the current filters.
        </div>
      ) : (
        <div style={styles.contentRow}>
          <svg width="156" height="156" viewBox="0 0 156 156" style={{ flexShrink: 0 }}>
            <circle cx="78" cy="78" r={radius} fill="none" stroke="#f4f4f5" strokeWidth="16" />
            {segments.map((seg) => {
              if (seg.count <= 0) return null;
              const fraction = seg.count / total;
              const dash = fraction * circumference;
              const gap = circumference - dash;
              const offset = -cumulativeOffset;
              cumulativeOffset += dash;
              return (
                <circle
                  key={seg.label}
                  cx="78"
                  cy="78"
                  r={radius}
                  fill="none"
                  stroke={seg.color}
                  strokeWidth="16"
                  strokeDasharray={`${dash} ${gap}`}
                  strokeDashoffset={offset}
                  transform="rotate(-90 78 78)"
                />
              );
            })}
            <text x="78" y="74" textAnchor="middle" fontSize="24" fontWeight="800" fill="#09090b">
              {total}
            </text>
            <text x="78" y="92" textAnchor="middle" fontSize="10.5" fontWeight="600" fill="#71717a">
              RESPONSES
            </text>
          </svg>

          <div style={styles.legend}>
            {segments.map((seg) => (
              <div key={seg.label} style={styles.legendRow}>
                <div style={styles.legendLeft}>
                  <span style={{ ...styles.dot, backgroundColor: seg.color }} />
                  <span style={styles.legendLabel}>{seg.label}</span>
                </div>
                <div style={styles.legendRight}>
                  <span style={styles.legendCount}>{seg.count}</span>
                  <span style={styles.legendPct}>{seg.pct.toFixed(1)}%</span>
                </div>
              </div>
            ))}
          </div>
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
  },
  title: {
    fontSize: '15px',
    fontWeight: '700',
    color: '#09090b',
    margin: 0,
  },
  sampleBadge: {
    fontSize: '12px',
    fontWeight: '600',
    color: '#71717a',
    fontVariantNumeric: 'tabular-nums',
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
  contentRow: {
    display: 'flex',
    alignItems: 'center',
    gap: '24px',
    flexWrap: 'wrap',
  },
  legend: {
    flex: 1,
    minWidth: '190px',
    display: 'flex',
    flexDirection: 'column',
    gap: '12px',
  },
  legendRow: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingBottom: '8px',
    borderBottom: '1px solid #f4f4f5',
  },
  legendLeft: {
    display: 'flex',
    alignItems: 'center',
    gap: '9px',
  },
  dot: {
    width: '10px',
    height: '10px',
    borderRadius: '3px',
    flexShrink: 0,
  },
  legendLabel: {
    fontSize: '13.5px',
    fontWeight: '600',
    color: '#18181b',
  },
  legendRight: {
    display: 'flex',
    alignItems: 'baseline',
    gap: '10px',
    fontVariantNumeric: 'tabular-nums',
  },
  legendCount: {
    fontSize: '14px',
    fontWeight: '700',
    color: '#09090b',
  },
  legendPct: {
    fontSize: '12.5px',
    color: '#71717a',
    minWidth: '42px',
    textAlign: 'right',
  },
};

export default VerdictDistribution;
