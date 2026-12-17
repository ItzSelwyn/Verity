import React from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight } from '../icons';
import type { RecurringIssueItem } from '../../types/evaluation';

interface CommonFailuresProps {
  issues: RecurringIssueItem[];
  totalEvaluated: number;
}

const CommonFailures: React.FC<CommonFailuresProps> = ({ issues, totalEvaluated }) => {
  const activeIssues = issues.filter((iss) => iss.count > 0);

  return (
    <section aria-label="Common Evaluation Failures" style={styles.section}>
      <div style={styles.headerRow}>
        <div>
          <h2 style={styles.title}>Common Evaluation Failures</h2>
          <p style={styles.sub}>
            Most frequent quality weaknesses across {totalEvaluated} evaluated{' '}
            {totalEvaluated === 1 ? 'response' : 'responses'}
          </p>
        </div>

        <Link to="/history" style={styles.historyLink}>
          <span>Inspect records in Evaluation History</span>
          <ArrowRight size={14} />
        </Link>
      </div>

      {totalEvaluated === 0 ? (
        <div style={styles.emptyState}>No evaluated responses to analyze for failure patterns.</div>
      ) : activeIssues.length === 0 ? (
        <div style={styles.cleanState}>
          No recurring evaluation failures detected in the current selection.
        </div>
      ) : (
        <div style={styles.list}>
          {activeIssues.map((iss) => (
            <div key={iss.issue_key} style={styles.row}>
              <div style={styles.rowMeta}>
                <span style={styles.issueName}>{iss.label}</span>
                <span style={styles.issueMetrics}>
                  <strong>{iss.count}</strong> affected ({iss.percentage.toFixed(1)}%)
                </span>
              </div>
              <div style={styles.track}>
                <div
                  style={{
                    ...styles.fill,
                    width: `${Math.min(100, iss.percentage)}%`,
                  }}
                />
              </div>
            </div>
          ))}
        </div>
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
  historyLink: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '5px',
    fontSize: '12.5px',
    fontWeight: '600',
    color: '#09090b',
    textDecoration: 'none',
  },
  emptyState: {
    padding: '22px 16px',
    textAlign: 'center',
    fontSize: '13px',
    color: '#71717a',
    backgroundColor: '#fafafa',
    border: '1px solid #e4e4e7',
    borderRadius: '8px',
  },
  cleanState: {
    padding: '16px 18px',
    fontSize: '13px',
    color: '#15803d',
    backgroundColor: '#f0fdf4',
    border: '1px solid #bbf7d0',
    borderRadius: '8px',
    fontWeight: '500',
  },
  list: {
    display: 'flex',
    flexDirection: 'column',
    gap: '12px',
  },
  row: {
    display: 'flex',
    flexDirection: 'column',
    gap: '5px',
  },
  rowMeta: {
    display: 'flex',
    alignItems: 'baseline',
    justifyContent: 'space-between',
    gap: '12px',
  },
  issueName: {
    fontSize: '13.5px',
    fontWeight: '600',
    color: '#18181b',
  },
  issueMetrics: {
    fontSize: '12.5px',
    color: '#52525b',
    fontVariantNumeric: 'tabular-nums',
    whiteSpace: 'nowrap',
  },
  track: {
    height: '6px',
    backgroundColor: '#f4f4f5',
    borderRadius: '999px',
    overflow: 'hidden',
  },
  fill: {
    height: '100%',
    backgroundColor: '#18181b',
    borderRadius: '999px',
  },
};

export default CommonFailures;
