import React, { useState } from 'react';
import { ChevronDown, ChevronRight } from '../icons';
import type { DashboardSummaryResponse } from '../../types/evaluation';

interface AdvancedAnalyticsSectionProps {
  data: DashboardSummaryResponse;
}

const BAND_COLORS = ['#dc2626', '#d97706', '#2563eb', '#16a34a'];

const AdvancedAnalyticsSection: React.FC<AdvancedAnalyticsSectionProps> = ({ data }) => {
  const [expanded, setExpanded] = useState(false);

  const hal = data.hallucination_stats;
  const comp = data.completeness_stats;
  const sevEntries = Object.entries(hal.severity_breakdown || {});

  return (
    <section aria-label="Advanced Evaluation Analytics" style={styles.container}>
      <button
        type="button"
        onClick={() => setExpanded((prev) => !prev)}
        aria-expanded={expanded}
        style={styles.toggleHeader}
      >
        <div>
          <span style={styles.title}>Advanced Evaluation Analytics</span>
          <span style={styles.sub}>
            Claim verification, aspect coverage, severity counts, and score-band distributions
          </span>
        </div>
        <span style={styles.chevron}>
          {expanded ? <ChevronDown size={16} /> : <ChevronRight size={16} />}
        </span>
      </button>

      {expanded && (
        <div style={styles.body}>
          {/* Telemetry Summary Columns */}
          <div style={styles.twoCol}>
            {/* Hallucination & Claim Verification Telemetry */}
            <div style={styles.block}>
              <h3 style={styles.blockTitle}>Hallucination &amp; Claim Verification</h3>
              <div style={styles.metricGrid}>
                <div style={styles.metricItem}>
                  <span style={styles.metricLabel}>Claims Verified</span>
                  <strong style={styles.metricValue}>{hal.total_claims_checked}</strong>
                </div>
                <div style={styles.metricItem}>
                  <span style={styles.metricLabel}>Supported Claims</span>
                  <strong style={{ ...styles.metricValue, color: '#15803d' }}>{hal.supported_claims}</strong>
                </div>
                <div style={styles.metricItem}>
                  <span style={styles.metricLabel}>Unsupported Claims</span>
                  <strong style={{ ...styles.metricValue, color: '#b45309' }}>
                    {hal.unsupported_claims} ({hal.unsupported_claim_frequency_pct.toFixed(1)}%)
                  </strong>
                </div>
                <div style={styles.metricItem}>
                  <span style={styles.metricLabel}>Contradicted Claims</span>
                  <strong style={{ ...styles.metricValue, color: '#b91c1c' }}>{hal.contradicted_claims}</strong>
                </div>
              </div>

              {sevEntries.length > 0 && (
                <div style={styles.severityRow}>
                  <span style={styles.miniHeading}>Severity Breakdown:</span>
                  <div style={styles.tagRow}>
                    {sevEntries.map(([sev, count]) => (
                      <span key={sev} style={styles.tag}>
                        {sev}: <strong>{count}</strong>
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </div>

            {/* Completeness & Aspect Coverage Telemetry */}
            <div style={styles.block}>
              <h3 style={styles.blockTitle}>Completeness &amp; Aspect Coverage</h3>
              <div style={styles.metricGrid}>
                <div style={styles.metricItem}>
                  <span style={styles.metricLabel}>Aspects Checked</span>
                  <strong style={styles.metricValue}>{comp.total_aspects_checked}</strong>
                </div>
                <div style={styles.metricItem}>
                  <span style={styles.metricLabel}>Addressed</span>
                  <strong style={{ ...styles.metricValue, color: '#15803d' }}>
                    {comp.addressed_aspects_count}
                  </strong>
                </div>
                <div style={styles.metricItem}>
                  <span style={styles.metricLabel}>Partially Addressed</span>
                  <strong style={{ ...styles.metricValue, color: '#b45309' }}>
                    {comp.partial_aspects_count}
                  </strong>
                </div>
                <div style={styles.metricItem}>
                  <span style={styles.metricLabel}>Missing Aspects</span>
                  <strong style={{ ...styles.metricValue, color: '#b91c1c' }}>
                    {comp.missing_aspects_count} ({comp.omission_frequency_pct.toFixed(1)}% resp.)
                  </strong>
                </div>
              </div>

              {comp.top_missing_aspects.length > 0 && (
                <div style={styles.severityRow}>
                  <span style={styles.miniHeading}>Frequent Missing Aspects:</span>
                  <ul style={styles.missingList}>
                    {comp.top_missing_aspects.slice(0, 4).map((m, idx) => (
                      <li key={idx}>
                        {m.aspect} <strong>({m.count}&times;)</strong>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          </div>

          {/* Quality-Band Distributions (Preserved from original dashboard) */}
          {data.score_distributions.length > 0 && (
            <div style={styles.distBlock}>
              <div style={styles.distHeader}>
                <h3 style={{ ...styles.blockTitle, margin: 0 }}>Quality-Band Score Distributions</h3>
                <div style={styles.bandLegend}>
                  {['0–3.9 Critical', '4–6.9 Moderate', '7–8.9 Strong', '9–10 Excellent'].map((lbl, idx) => (
                    <span key={lbl} style={styles.bandLegendItem}>
                      <span style={{ ...styles.bandDot, backgroundColor: BAND_COLORS[idx] }} />
                      {lbl}
                    </span>
                  ))}
                </div>
              </div>

              <div style={styles.distList}>
                {data.score_distributions.map((dist) => (
                  <div key={dist.dimension} style={styles.distRow}>
                    <div style={styles.distMeta}>
                      <span style={styles.distLabel}>{dist.label}</span>
                      <span style={styles.distAvg}>
                        {dist.average_score !== null ? dist.average_score.toFixed(2) : '—'} / 10
                      </span>
                    </div>
                    <div style={styles.stackedTrack}>
                      {dist.buckets.map((b, idx) =>
                        b.percentage > 0 ? (
                          <div
                            key={b.band}
                            title={`${b.band}: ${b.count} (${b.percentage.toFixed(1)}%)`}
                            style={{
                              width: `${b.percentage}%`,
                              backgroundColor: BAND_COLORS[idx],
                              height: '100%',
                            }}
                          />
                        ) : null
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  );
};

const styles: Record<string, React.CSSProperties> = {
  container: {
    border: '1px solid #e4e4e7',
    borderRadius: '8px',
    backgroundColor: '#fafafa',
    overflow: 'hidden',
  },
  toggleHeader: {
    width: '100%',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    padding: '14px 18px',
    backgroundColor: '#fafafa',
    border: 'none',
    cursor: 'pointer',
    textAlign: 'left',
    gap: '12px',
  },
  title: {
    fontSize: '14.5px',
    fontWeight: '700',
    color: '#09090b',
    display: 'block',
  },
  sub: {
    fontSize: '12px',
    color: '#71717a',
    display: 'block',
    marginTop: '2px',
  },
  chevron: {
    color: '#52525b',
    display: 'flex',
    alignItems: 'center',
  },
  body: {
    padding: '16px 18px 18px',
    backgroundColor: '#ffffff',
    borderTop: '1px solid #e4e4e7',
    display: 'flex',
    flexDirection: 'column',
    gap: '18px',
  },
  twoCol: {
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))',
    gap: '16px',
  },
  block: {
    padding: '14px',
    backgroundColor: '#fafafa',
    border: '1px solid #e4e4e7',
    borderRadius: '8px',
    display: 'flex',
    flexDirection: 'column',
    gap: '10px',
  },
  blockTitle: {
    fontSize: '13px',
    fontWeight: '700',
    color: '#09090b',
    margin: '0 0 2px 0',
  },
  metricGrid: {
    display: 'grid',
    gridTemplateColumns: '1fr 1fr',
    gap: '10px',
  },
  metricItem: {
    display: 'flex',
    flexDirection: 'column',
    gap: '2px',
  },
  metricLabel: {
    fontSize: '11.5px',
    color: '#71717a',
  },
  metricValue: {
    fontSize: '14px',
    fontWeight: '700',
    color: '#09090b',
    fontVariantNumeric: 'tabular-nums',
  },
  severityRow: {
    borderTop: '1px solid #e4e4e7',
    paddingTop: '10px',
    display: 'flex',
    flexDirection: 'column',
    gap: '6px',
  },
  miniHeading: {
    fontSize: '11.5px',
    fontWeight: '600',
    color: '#52525b',
  },
  tagRow: {
    display: 'flex',
    flexWrap: 'wrap',
    gap: '6px',
  },
  tag: {
    fontSize: '11.5px',
    color: '#27272a',
    backgroundColor: '#ffffff',
    border: '1px solid #e4e4e7',
    padding: '2px 8px',
    borderRadius: '4px',
    textTransform: 'capitalize',
  },
  missingList: {
    margin: 0,
    paddingLeft: '16px',
    fontSize: '12px',
    color: '#27272a',
    lineHeight: '1.5',
  },
  distBlock: {
    display: 'flex',
    flexDirection: 'column',
    gap: '10px',
    paddingTop: '4px',
  },
  distHeader: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: '12px',
    flexWrap: 'wrap',
  },
  bandLegend: {
    display: 'flex',
    gap: '12px',
    flexWrap: 'wrap',
    fontSize: '11px',
    color: '#52525b',
  },
  bandLegendItem: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '5px',
  },
  bandDot: {
    width: '8px',
    height: '8px',
    borderRadius: '2px',
  },
  distList: {
    display: 'flex',
    flexDirection: 'column',
    gap: '8px',
  },
  distRow: {
    display: 'flex',
    flexDirection: 'column',
    gap: '4px',
  },
  distMeta: {
    display: 'flex',
    justifyContent: 'space-between',
    fontSize: '12px',
  },
  distLabel: {
    fontWeight: '600',
    color: '#18181b',
  },
  distAvg: {
    fontWeight: '600',
    color: '#52525b',
    fontVariantNumeric: 'tabular-nums',
  },
  stackedTrack: {
    display: 'flex',
    height: '8px',
    backgroundColor: '#f4f4f5',
    borderRadius: '999px',
    overflow: 'hidden',
  },
};

export default AdvancedAnalyticsSection;
