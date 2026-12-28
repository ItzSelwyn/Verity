import React, { useEffect, useState, useCallback } from 'react';
import {
  ShieldCheck,
  ShieldAlert,
  RotateCw,
  AlertCircle,
  CheckCircle2,
  Zap,
} from '../components/icons';
import {
  listPrivacyAudits,
  getPrivacyAuditSummary,
  scanPrivacyText,
  extractApiError,
} from '../api/evaluationApi';
import type {
  ExposureRiskLevel,
  PrivacyAuditEntry,
  PrivacyAuditSummaryResponse,
  PrivacyScanResponse,
  RedactionMode,
} from '../types/evaluation';

function formatTimestamp(iso: string): string {
  try {
    return new Date(iso).toLocaleString('en-US', {
      dateStyle: 'medium',
      timeStyle: 'short',
    });
  } catch {
    return iso;
  }
}

function getRiskBadgeStyle(risk: ExposureRiskLevel): React.CSSProperties {
  switch (risk) {
    case 'none':
      return { backgroundColor: '#f0fdf4', color: '#15803d', border: '1px solid #bbf7d0' };
    case 'low':
      return { backgroundColor: '#f4f4f5', color: '#18181b', border: '1px solid #d4d4d8' };
    case 'medium':
      return { backgroundColor: '#fffbeb', color: '#b45309', border: '1px solid #fde68a' };
    case 'high':
    case 'critical':
      return { backgroundColor: '#fef2f2', color: '#b91c1c', border: '1px solid #fecaca' };
    default:
      return { backgroundColor: '#f4f4f5', color: '#52525b', border: '1px solid #e4e4e7' };
  }
}

const SafeAuditingPage: React.FC = () => {
  const [summary, setSummary] = useState<PrivacyAuditSummaryResponse | null>(null);
  const [audits, setAudits] = useState<PrivacyAuditEntry[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [riskFilter, setRiskFilter] = useState<string>('');

  // Interactive local scanner state
  const [scanInput, setScanInput] = useState('');
  const [scanMode, setScanMode] = useState<RedactionMode>('placeholder');
  const [customPatternName, setCustomPatternName] = useState('');
  const [customPatternRegex, setCustomPatternRegex] = useState('');
  const [scanning, setScanning] = useState(false);
  const [scanResult, setScanResult] = useState<PrivacyScanResponse | null>(null);
  const [scanError, setScanError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setError(null);
    try {
      const [summaryRes, listRes] = await Promise.all([
        getPrivacyAuditSummary(),
        listPrivacyAudits({
          limit: 50,
          offset: 0,
          risk_level: riskFilter || undefined,
        }),
      ]);
      setSummary(summaryRes);
      setAudits(listRes.items);
      setTotal(listRes.total);
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setLoading(false);
    }
  }, [riskFilter]);

  useEffect(() => {
    let active = true;
    Promise.all([
      getPrivacyAuditSummary(),
      listPrivacyAudits({
        limit: 50,
        offset: 0,
        risk_level: riskFilter || undefined,
      }),
    ])
      .then(([summaryRes, listRes]) => {
        if (!active) return;
        setSummary(summaryRes);
        setAudits(listRes.items);
        setTotal(listRes.total);
        setError(null);
      })
      .catch((err) => {
        if (!active) return;
        setError(extractApiError(err));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [riskFilter]);

  const handleRunScan = async (e: React.FormEvent) => {
    e.preventDefault();
    setScanError(null);
    if (!scanInput.trim()) {
      setScanError('Enter text to scan with Privacy Guard.');
      return;
    }

    const customPatterns =
      customPatternRegex.trim()
        ? [{ name: customPatternName.trim() || 'custom', pattern: customPatternRegex.trim() }]
        : [];

    setScanning(true);
    try {
      const res = await scanPrivacyText({
        text: scanInput,
        mode: scanMode,
        custom_patterns: customPatterns,
        record_audit: true,
        action: 'privacy_scan',
      });
      setScanResult(res);
      await loadData();
    } catch (err) {
      setScanError(extractApiError(err));
    } finally {
      setScanning(false);
    }
  };

  return (
    <div style={styles.page}>
      <div style={styles.container}>
        {/* Header */}
        <div style={styles.headerRow}>
          <div>
            <div style={styles.localPill}>
              <ShieldCheck size={14} strokeWidth={2.3} />
              <span>RUNS LOCALLY · REGEX + LUHN + SHA-256</span>
            </div>
            <h1 style={styles.title}>Privacy Guard &amp; Safe Auditing</h1>
            <p style={styles.subtitle}>
              Local sensitive-entity detection, configurable redaction, and privacy-preserving audit trails.
              Raw secrets and PII are never logged, stored in audit records, or returned by audit APIs.
            </p>
          </div>
          <button onClick={loadData} disabled={loading} style={styles.refreshBtn}>
            <RotateCw size={15} />
            <span>{loading ? 'Refreshing…' : 'Refresh'}</span>
          </button>
        </div>

        {/* Honest Scope Notice */}
        <div style={styles.scopeCard}>
          <div style={styles.scopeHeader}>
            <ShieldAlert size={18} color="#09090b" strokeWidth={2.2} />
            <span style={styles.scopeTitle}>Local Processing &amp; Honest Security Scope</span>
          </div>
          <div style={styles.scopeGrid}>
            <div>
              <p style={styles.scopeColTitle}>Actively Protected Locally</p>
              <ul style={styles.scopeList}>
                <li>Emails, phone numbers, and government IDs (SSN, Aadhaar, PAN, labeled IDs)</li>
                <li>Luhn-validated payment card numbers &amp; IBANs</li>
                <li>API keys, bearer tokens, JWTs, labeled passwords, and custom regex rules</li>
                <li>SHA-256 payload digests &amp; entity-type counts in audit storage (zero raw secrets)</li>
              </ul>
            </div>
            <div>
              <p style={styles.scopeColTitle}>Explicitly Out of Scope</p>
              <ul style={styles.scopeList}>
                <li>Pattern redaction and SHA-256 hashing are <strong>not</strong> homomorphic encryption or zero-knowledge proofs.</li>
                <li>Does <strong>not</strong> constitute HIPAA, GDPR, SOC2, or regulatory compliance certification.</li>
                <li>Unstructured or obfuscated secrets outside configured patterns may not be matched.</li>
              </ul>
            </div>
          </div>
        </div>

        {/* KPI Summary Cards */}
        {summary && (
          <div style={styles.kpiGrid}>
            <div style={styles.kpiCard}>
              <span style={styles.kpiLabel}>Total Audit Events</span>
              <span style={styles.kpiValue}>{summary.total_audits}</span>
            </div>
            <div style={styles.kpiCard}>
              <span style={styles.kpiLabel}>Payloads Redacted</span>
              <span style={styles.kpiValue}>{summary.redacted_audits}</span>
            </div>
            <div style={styles.kpiCard}>
              <span style={styles.kpiLabel}>Clean Scans</span>
              <span style={styles.kpiValue}>{summary.clean_audits}</span>
            </div>
            <div style={styles.kpiCard}>
              <span style={styles.kpiLabel}>Entities Redacted</span>
              <span style={styles.kpiValue}>{summary.total_entities_redacted}</span>
            </div>
          </div>
        )}

        {/* Entity Breakdown Pills */}
        {summary && Object.keys(summary.entity_counts_by_type).length > 0 && (
          <div style={styles.entitySummaryBar}>
            <span style={styles.entityBarLabel}>Detected Entity Totals:</span>
            <div style={styles.badgeRow}>
              {Object.entries(summary.entity_counts_by_type).map(([type, count]) => (
                <span key={type} style={styles.entityPill}>
                  {type}: <strong>{count}</strong>
                </span>
              ))}
            </div>
          </div>
        )}

        {/* Interactive Local Privacy Scanner */}
        <div style={styles.card}>
          <div style={styles.cardHeader}>
            <h2 style={styles.cardTitle}>Local Privacy Guard Scanner</h2>
            <span style={styles.modeTag}>Redacts Locally &amp; Records Safe Audit Entry</span>
          </div>

          <form onSubmit={handleRunScan} style={styles.scanForm}>
            <textarea
              rows={4}
              value={scanInput}
              onChange={(e) => setScanInput(e.target.value)}
              placeholder="Paste sample text with email, phone, SSN, card, or API key to test local redaction..."
              style={styles.textarea}
            />

            <div style={styles.controlsRow}>
              <div style={styles.controlGroup}>
                <label style={styles.controlLabel} htmlFor="scan-mode">
                  Redaction Mode
                </label>
                <select
                  id="scan-mode"
                  value={scanMode}
                  onChange={(e) => setScanMode(e.target.value as RedactionMode)}
                  style={styles.select}
                >
                  <option value="placeholder">placeholder ([EMAIL_REDACTED])</option>
                  <option value="mask">mask (j***@gmail.com)</option>
                  <option value="hash_token">hash_token ([EMAIL_HASH_a1b2c3d4])</option>
                </select>
              </div>

              <div style={styles.controlGroup}>
                <label style={styles.controlLabel} htmlFor="custom-name">
                  Custom Rule Name (Optional)
                </label>
                <input
                  id="custom-name"
                  type="text"
                  value={customPatternName}
                  onChange={(e) => setCustomPatternName(e.target.value)}
                  placeholder="e.g. employee_id"
                  style={styles.input}
                />
              </div>

              <div style={styles.controlGroup}>
                <label style={styles.controlLabel} htmlFor="custom-regex">
                  Custom Regex (Optional)
                </label>
                <input
                  id="custom-regex"
                  type="text"
                  value={customPatternRegex}
                  onChange={(e) => setCustomPatternRegex(e.target.value)}
                  placeholder="e.g. EMP-\d{5}"
                  style={styles.input}
                />
              </div>

              <button type="submit" disabled={scanning} style={styles.primaryBtn}>
                <Zap size={15} />
                <span>{scanning ? 'Scanning…' : 'Scan & Audit'}</span>
              </button>
            </div>

            {scanError && (
              <p style={styles.errorText}>
                <AlertCircle size={14} /> {scanError}
              </p>
            )}
          </form>

          {scanResult && (
            <div style={styles.scanResultBox}>
              <div style={styles.scanResultMeta}>
                <div style={styles.badgeRow}>
                  <span style={{ ...styles.riskBadge, ...getRiskBadgeStyle(scanResult.exposure_risk_level) }}>
                    Risk: {scanResult.exposure_risk_level.toUpperCase()}
                  </span>
                  <span style={styles.entityPill}>
                    Entities: <strong>{scanResult.total_entities_detected}</strong>
                  </span>
                  {Object.entries(scanResult.entity_counts).map(([k, v]) => (
                    <span key={k} style={styles.entityPill}>
                      {k}: <strong>{v}</strong>
                    </span>
                  ))}
                  {scanResult.audit_id && (
                    <span style={styles.auditIdPill}>Audit: {scanResult.audit_id}</span>
                  )}
                </div>
                <span style={styles.hashText} title={scanResult.payload_sha256}>
                  SHA-256: {scanResult.payload_sha256.slice(0, 16)}…
                </span>
              </div>
              <pre style={styles.redactedPreview}>{scanResult.redacted_text}</pre>
            </div>
          )}
        </div>

        {/* Safe Audit Log Table */}
        <div style={styles.card}>
          <div style={styles.cardHeader}>
            <div>
              <h2 style={styles.cardTitle}>Safe Audit Trail ({total})</h2>
              <p style={styles.cardSub}>
                Zero raw secret exposure — only audit IDs, timestamps, entity counts, redaction status, and SHA-256 digests.
              </p>
            </div>
            <select
              value={riskFilter}
              onChange={(e) => setRiskFilter(e.target.value)}
              style={styles.select}
              aria-label="Filter by risk level"
            >
              <option value="">All Risk Levels</option>
              <option value="none">None</option>
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
              <option value="critical">Critical</option>
            </select>
          </div>

          {error && (
            <p style={styles.errorText}>
              <AlertCircle size={14} /> {error}
            </p>
          )}

          {audits.length === 0 ? (
            <div style={styles.emptyState}>
              <CheckCircle2 size={24} color="#71717a" />
              <p style={styles.emptyText}>
                No audit entries recorded yet. Run a scan above or submit an evaluation with Privacy Guard enabled.
              </p>
            </div>
          ) : (
            <div style={styles.tableWrap}>
              <table style={styles.table}>
                <thead>
                  <tr>
                    <th style={styles.th}>Audit ID</th>
                    <th style={styles.th}>Timestamp</th>
                    <th style={styles.th}>Action</th>
                    <th style={styles.th}>Redaction</th>
                    <th style={styles.th}>Risk</th>
                    <th style={styles.th}>Detected Entities</th>
                    <th style={styles.th}>Payload SHA-256</th>
                  </tr>
                </thead>
                <tbody>
                  {audits.map((entry) => (
                    <tr key={entry.audit_id} style={styles.tr}>
                      <td style={styles.tdMono}>{entry.audit_id}</td>
                      <td style={styles.td}>{formatTimestamp(entry.timestamp)}</td>
                      <td style={styles.td}>
                        <span style={styles.actionPill}>{entry.action}</span>
                        {entry.submission_id != null && (
                          <span style={styles.subIdText}> #{entry.submission_id}</span>
                        )}
                      </td>
                      <td style={styles.td}>
                        <span style={entry.redaction_applied ? styles.redactedYes : styles.redactedNo}>
                          {entry.redaction_applied ? `Applied (${entry.redaction_mode})` : `Clean (${entry.redaction_mode})`}
                        </span>
                      </td>
                      <td style={styles.td}>
                        <span style={{ ...styles.riskBadge, ...getRiskBadgeStyle(entry.exposure_risk_level) }}>
                          {entry.exposure_risk_level.toUpperCase()}
                        </span>
                      </td>
                      <td style={styles.td}>
                        {Object.keys(entry.entity_counts).length === 0 ? (
                          <span style={styles.mutedText}>0 entities</span>
                        ) : (
                          <div style={styles.badgeRow}>
                            {Object.entries(entry.entity_counts).map(([k, v]) => (
                              <span key={k} style={styles.entityPill}>
                                {k}: {v}
                              </span>
                            ))}
                          </div>
                        )}
                      </td>
                      <td style={styles.tdMono} title={entry.payload_sha256}>
                        {entry.payload_sha256.slice(0, 14)}…
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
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
    display: 'flex',
    flexDirection: 'column',
    gap: '22px',
  },
  headerRow: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'flex-start',
    gap: '16px',
    flexWrap: 'wrap',
  },
  localPill: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '6px',
    padding: '4px 10px',
    borderRadius: '4px',
    backgroundColor: '#f4f4f5',
    border: '1px solid #d4d4d8',
    fontSize: '11px',
    fontWeight: '800',
    letterSpacing: '0.5px',
    color: '#09090b',
    marginBottom: '10px',
  },
  title: {
    fontSize: '28px',
    fontWeight: '800',
    letterSpacing: '-0.6px',
    color: '#09090b',
    marginBottom: '6px',
  },
  subtitle: {
    fontSize: '14px',
    color: '#52525b',
    lineHeight: '1.6',
    maxWidth: '720px',
  },
  refreshBtn: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '7px',
    padding: '9px 14px',
    backgroundColor: '#ffffff',
    border: '1px solid #e4e4e7',
    borderRadius: '8px',
    fontSize: '13px',
    fontWeight: '600',
    color: '#09090b',
    cursor: 'pointer',
  },
  scopeCard: {
    backgroundColor: '#fafafa',
    border: '1px solid #e4e4e7',
    borderRadius: '10px',
    padding: '16px 20px',
  },
  scopeHeader: {
    display: 'flex',
    alignItems: 'center',
    gap: '8px',
    marginBottom: '10px',
  },
  scopeTitle: {
    fontSize: '14px',
    fontWeight: '700',
    color: '#09090b',
  },
  scopeGrid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))',
    gap: '16px',
  },
  scopeColTitle: {
    fontSize: '12px',
    fontWeight: '700',
    textTransform: 'uppercase',
    letterSpacing: '0.5px',
    color: '#09090b',
    marginBottom: '6px',
  },
  scopeList: {
    margin: 0,
    paddingLeft: '18px',
    fontSize: '13px',
    color: '#52525b',
    lineHeight: '1.55',
  },
  kpiGrid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))',
    gap: '14px',
  },
  kpiCard: {
    border: '1px solid #e4e4e7',
    borderRadius: '10px',
    padding: '16px 18px',
    backgroundColor: '#ffffff',
    display: 'flex',
    flexDirection: 'column',
    gap: '6px',
  },
  kpiLabel: {
    fontSize: '12px',
    fontWeight: '600',
    color: '#71717a',
    textTransform: 'uppercase',
    letterSpacing: '0.4px',
  },
  kpiValue: {
    fontSize: '26px',
    fontWeight: '800',
    color: '#09090b',
    letterSpacing: '-0.5px',
  },
  entitySummaryBar: {
    display: 'flex',
    alignItems: 'center',
    gap: '12px',
    flexWrap: 'wrap',
    padding: '12px 16px',
    border: '1px solid #e4e4e7',
    borderRadius: '8px',
    backgroundColor: '#ffffff',
  },
  entityBarLabel: {
    fontSize: '13px',
    fontWeight: '700',
    color: '#09090b',
  },
  card: {
    border: '1px solid #e4e4e7',
    borderRadius: '10px',
    padding: '20px',
    backgroundColor: '#ffffff',
  },
  cardHeader: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: '12px',
    marginBottom: '14px',
    flexWrap: 'wrap',
  },
  cardTitle: {
    fontSize: '17px',
    fontWeight: '800',
    color: '#09090b',
    letterSpacing: '-0.3px',
  },
  cardSub: {
    fontSize: '13px',
    color: '#71717a',
    marginTop: '2px',
  },
  modeTag: {
    fontSize: '12px',
    fontWeight: '600',
    color: '#52525b',
    backgroundColor: '#f4f4f5',
    padding: '4px 10px',
    borderRadius: '6px',
  },
  scanForm: {
    display: 'flex',
    flexDirection: 'column',
    gap: '12px',
  },
  textarea: {
    width: '100%',
    padding: '12px 14px',
    borderRadius: '8px',
    border: '1px solid #d4d4d8',
    fontSize: '14px',
    fontFamily: 'inherit',
    color: '#09090b',
    resize: 'vertical',
  },
  controlsRow: {
    display: 'flex',
    gap: '12px',
    alignItems: 'flex-end',
    flexWrap: 'wrap',
  },
  controlGroup: {
    display: 'flex',
    flexDirection: 'column',
    gap: '5px',
    flex: '1 1 180px',
  },
  controlLabel: {
    fontSize: '12px',
    fontWeight: '700',
    color: '#09090b',
  },
  select: {
    padding: '9px 12px',
    borderRadius: '8px',
    border: '1px solid #d4d4d8',
    backgroundColor: '#ffffff',
    fontSize: '13px',
    color: '#09090b',
  },
  input: {
    padding: '9px 12px',
    borderRadius: '8px',
    border: '1px solid #d4d4d8',
    backgroundColor: '#ffffff',
    fontSize: '13px',
    color: '#09090b',
  },
  primaryBtn: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '7px',
    padding: '10px 18px',
    backgroundColor: '#09090b',
    color: '#ffffff',
    border: 'none',
    borderRadius: '8px',
    fontSize: '13px',
    fontWeight: '700',
    cursor: 'pointer',
    height: '38px',
  },
  scanResultBox: {
    marginTop: '16px',
    border: '1px solid #e4e4e7',
    borderRadius: '8px',
    padding: '14px',
    backgroundColor: '#fafafa',
  },
  scanResultMeta: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: '10px',
    flexWrap: 'wrap',
    marginBottom: '10px',
  },
  redactedPreview: {
    margin: 0,
    padding: '12px',
    backgroundColor: '#ffffff',
    border: '1px solid #e4e4e7',
    borderRadius: '6px',
    fontSize: '13px',
    color: '#09090b',
    whiteSpace: 'pre-wrap',
    wordBreak: 'break-word',
  },
  badgeRow: {
    display: 'flex',
    flexWrap: 'wrap',
    gap: '6px',
    alignItems: 'center',
  },
  entityPill: {
    fontSize: '12px',
    padding: '3px 8px',
    borderRadius: '999px',
    backgroundColor: '#f4f4f5',
    border: '1px solid #e4e4e7',
    color: '#09090b',
  },
  auditIdPill: {
    fontSize: '12px',
    fontFamily: 'monospace',
    padding: '3px 8px',
    borderRadius: '6px',
    backgroundColor: '#09090b',
    color: '#ffffff',
  },
  riskBadge: {
    fontSize: '11px',
    fontWeight: '800',
    padding: '3px 8px',
    borderRadius: '999px',
    letterSpacing: '0.4px',
  },
  hashText: {
    fontSize: '12px',
    fontFamily: 'monospace',
    color: '#52525b',
  },
  errorText: {
    display: 'flex',
    alignItems: 'center',
    gap: '6px',
    fontSize: '13px',
    color: '#b91c1c',
    fontWeight: '600',
  },
  emptyState: {
    padding: '36px 20px',
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    gap: '10px',
    color: '#71717a',
  },
  emptyText: {
    fontSize: '14px',
    color: '#71717a',
    textAlign: 'center',
  },
  tableWrap: {
    overflowX: 'auto',
  },
  table: {
    width: '100%',
    borderCollapse: 'collapse',
    fontSize: '13px',
  },
  th: {
    textAlign: 'left',
    padding: '10px 12px',
    borderBottom: '1px solid #e4e4e7',
    fontSize: '11px',
    fontWeight: '800',
    textTransform: 'uppercase',
    letterSpacing: '0.5px',
    color: '#71717a',
  },
  tr: {
    borderBottom: '1px solid #f4f4f5',
  },
  td: {
    padding: '12px',
    color: '#09090b',
    verticalAlign: 'middle',
  },
  tdMono: {
    padding: '12px',
    fontFamily: 'monospace',
    fontSize: '12px',
    color: '#09090b',
    verticalAlign: 'middle',
  },
  actionPill: {
    fontSize: '12px',
    fontWeight: '600',
    backgroundColor: '#f4f4f5',
    padding: '2px 8px',
    borderRadius: '4px',
  },
  subIdText: {
    fontSize: '12px',
    color: '#71717a',
  },
  redactedYes: {
    fontSize: '12px',
    fontWeight: '700',
    color: '#09090b',
  },
  redactedNo: {
    fontSize: '12px',
    color: '#71717a',
  },
  mutedText: {
    fontSize: '12px',
    color: '#71717a',
  },
};

export default SafeAuditingPage;
