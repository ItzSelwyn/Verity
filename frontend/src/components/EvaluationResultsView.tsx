import React from 'react';
import {
  RotateCw,
  Zap,
  Database,
  Check,
  AlertTriangle,
  X,
  ShieldCheck,
  ShieldAlert,
  CheckCircle2,
  AlertCircle,
  XCircle,
  Download,
} from './icons';
import { getSubmissionPdfUrl } from '../api/evaluationApi';
import type {
  OrchestratedEvaluationResult,
  VerdictLabel,
  CompletenessClassification,
} from '../types/evaluation';

interface EvaluationResultsViewProps {
  result: OrchestratedEvaluationResult;
  onRerun?: () => void;
  evaluating?: boolean;
  compactHeader?: boolean;
}

function getVerdictTheme(verdict?: VerdictLabel | null): {
  label: string;
  bg: string;
  color: string;
  border: string;
  icon: 'pass' | 'warn' | 'fail';
} {
  if (verdict === 'Pass') {
    return {
      label: 'PASS',
      bg: '#f0fdf4',
      color: '#15803d',
      border: '#bbf7d0',
      icon: 'pass',
    };
  }
  if (verdict === 'Needs Improvement') {
    return {
      label: 'NEEDS IMPROVEMENT',
      bg: '#fffbeb',
      color: '#b45309',
      border: '#fde68a',
      icon: 'warn',
    };
  }
  if (verdict === 'Fail') {
    return {
      label: 'FAIL',
      bg: '#fef2f2',
      color: '#b91c1c',
      border: '#fecaca',
      icon: 'fail',
    };
  }
  return {
    label: 'EVALUATED',
    bg: '#f4f4f5',
    color: '#09090b',
    border: '#e4e4e7',
    icon: 'pass',
  };
}

function getRelevanceBadgeStyle(classification?: string): React.CSSProperties {
  switch (classification) {
    case 'fully_relevant':
      return { backgroundColor: '#f0fdf4', color: '#15803d', border: '1px solid #bbf7d0' };
    case 'mostly_relevant':
      return { backgroundColor: '#27272a', color: '#ffffff' };
    case 'partially_relevant':
      return { backgroundColor: '#fffbeb', color: '#b45309', border: '1px solid #fde68a' };
    case 'off_topic':
    case 'unrelated':
      return { backgroundColor: '#fef2f2', color: '#b91c1c', border: '1px solid #fecaca' };
    default:
      return { backgroundColor: '#f4f4f5', color: '#71717a' };
  }
}

function getAccuracyBadgeStyle(classification?: string): React.CSSProperties {
  switch (classification) {
    case 'fully_accurate':
      return { backgroundColor: '#f0fdf4', color: '#15803d', border: '1px solid #bbf7d0' };
    case 'mostly_accurate':
      return { backgroundColor: '#27272a', color: '#ffffff' };
    case 'partially_accurate':
      return { backgroundColor: '#fffbeb', color: '#b45309', border: '1px solid #fde68a' };
    case 'largely_inaccurate':
    case 'contradictory':
      return { backgroundColor: '#fef2f2', color: '#b91c1c', border: '1px solid #fecaca', fontWeight: '800' };
    default:
      return { backgroundColor: '#f4f4f5', color: '#71717a' };
  }
}

function getHallucinationBadgeStyle(severity?: string): React.CSSProperties {
  switch (severity) {
    case 'none':
      return { backgroundColor: '#f0fdf4', color: '#15803d', border: '1px solid #bbf7d0' };
    case 'low':
      return { backgroundColor: '#27272a', color: '#ffffff' };
    case 'moderate':
      return { backgroundColor: '#fffbeb', color: '#b45309', border: '1px solid #fde68a' };
    case 'high':
    case 'severe':
      return { backgroundColor: '#fef2f2', color: '#b91c1c', border: '1px solid #fecaca', fontWeight: '800' };
    default:
      return { backgroundColor: '#f4f4f5', color: '#71717a' };
  }
}

function getCompletenessBadgeStyle(classification?: CompletenessClassification | string): React.CSSProperties {
  switch (classification) {
    case 'fully_complete':
      return { backgroundColor: '#f0fdf4', color: '#15803d', border: '1px solid #bbf7d0' };
    case 'mostly_complete':
      return { backgroundColor: '#27272a', color: '#ffffff' };
    case 'partially_complete':
      return { backgroundColor: '#fffbeb', color: '#b45309', border: '1px solid #fde68a' };
    case 'substantially_incomplete':
    case 'incomplete':
      return { backgroundColor: '#fef2f2', color: '#b91c1c', border: '1px solid #fecaca', fontWeight: '800' };
    default:
      return { backgroundColor: '#f4f4f5', color: '#71717a' };
  }
}

function getScoreAccentColor(score: number, inverse: boolean = false): string {
  const effective = inverse ? 10 - score : score;
  if (effective >= 7.5) return '#15803d';
  if (effective >= 4.5) return '#b45309';
  return '#b91c1c';
}

const EvaluationResultsView: React.FC<EvaluationResultsViewProps> = ({
  result,
  onRerun,
  evaluating = false,
  compactHeader = false,
}) => {
  const verdictDetails = result.verdict_details;
  const inferredVerdict: VerdictLabel | null =
    verdictDetails?.verdict ??
    (result.verdict?.startsWith('Pass')
      ? 'Pass'
      : result.verdict?.startsWith('Fail')
      ? 'Fail'
      : result.verdict?.startsWith('Needs Improvement')
      ? 'Needs Improvement'
      : null);

  const verdictTheme = getVerdictTheme(inferredVerdict);

  return (
    <div style={styles.resultsContainer}>
      {/* Report Header */}
      {!compactHeader && (
        <div style={styles.resultsHeader}>
          <div>
            <div style={styles.resultsPill}>
              <Zap size={13} color="#09090b" />
              <span>MULTI-AGENT EVALUATION REPORT</span>
            </div>
            <h2 style={styles.resultsTitle}>Per-Dimension Scoring & Verdict</h2>
            <p style={styles.resultsSubtitle}>
              Evaluated by Relevance, Accuracy, Hallucination Detection, Completeness, and Verdict Agents
            </p>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
            {result.submission_id && (
              <a
                href={getSubmissionPdfUrl(result.submission_id)}
                download={`verity_evaluation_${result.submission_id}.pdf`}
                style={{ ...styles.rerunBtn, textDecoration: 'none' }}
              >
                <Download size={14} />
                <span>Export PDF</span>
              </a>
            )}
            {onRerun && (
              <button onClick={onRerun} disabled={evaluating} style={styles.rerunBtn}>
                <RotateCw
                  size={14}
                  style={{ animation: evaluating ? 'spin 1s linear infinite' : undefined }}
                />
                <span>{evaluating ? 'Evaluating…' : 'Re-run Evaluation'}</span>
              </button>
            )}
          </div>
        </div>
      )}

      {/* Privacy Guard & Safe Auditing Summary */}
      {result.privacy_audit && (
        <div
          style={{
            border: '1px solid #d4d4d8',
            borderRadius: '10px',
            padding: '12px 16px',
            backgroundColor: '#fafafa',
            marginBottom: '16px',
            display: 'flex',
            flexWrap: 'wrap',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: '10px',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
            <ShieldCheck size={16} color="#09090b" strokeWidth={2.2} />
            <span style={{ fontSize: '12px', fontWeight: '800', color: '#09090b' }}>
              PRIVACY GUARD ({result.privacy_audit.redaction_mode.toUpperCase()})
            </span>
            <span
              style={{
                fontSize: '11px',
                fontWeight: '700',
                padding: '2px 8px',
                borderRadius: '999px',
                backgroundColor: '#f4f4f5',
                border: '1px solid #e4e4e7',
                color: '#09090b',
              }}
            >
              Risk: {result.privacy_audit.exposure_risk_level.toUpperCase()}
            </span>
            {Object.entries(result.privacy_audit.entity_counts).map(([type, count]) => (
              <span
                key={type}
                style={{
                  fontSize: '11px',
                  padding: '2px 8px',
                  borderRadius: '999px',
                  backgroundColor: '#ffffff',
                  border: '1px solid #e4e4e7',
                  color: '#09090b',
                }}
              >
                {type}: {count}
              </span>
            ))}
          </div>
          <span style={{ fontSize: '11px', fontFamily: 'monospace', color: '#52525b' }}>
            Audit {result.privacy_audit.audit_id} · SHA-256 {result.privacy_audit.payload_sha256.slice(0, 12)}…
          </span>
        </div>
      )}

      {/* Overall Verdict & Weighted Score Banner (M3.2 / M3.3) */}
      {(result.overall_score !== undefined && result.overall_score !== null) && (
        <div
          style={{
            ...styles.verdictHeroCard,
            borderColor: verdictTheme.border,
          }}
        >
          <div style={styles.verdictHeroTop}>
            <div style={styles.overallScoreLeft}>
              <span style={styles.overallScoreLabel}>WEIGHTED OVERALL SCORE</span>
              <div style={styles.overallScoreValue}>
                <span style={styles.overallScoreNumber}>{result.overall_score.toFixed(2)}</span>
                <span style={styles.overallScoreMax}>/ 10.0</span>
              </div>
              {verdictDetails?.score_capped &&
                verdictDetails.raw_weighted_score !== null &&
                verdictDetails.raw_weighted_score !== undefined && (
                  <span
                    title={verdictDetails.cap_reason || 'Capped by Critical Failure Safeguard'}
                    style={{
                      marginTop: '6px',
                      fontSize: '10.5px',
                      fontWeight: '700',
                      color: '#b91c1c',
                      backgroundColor: '#fef2f2',
                      border: '1px solid #fecaca',
                      borderRadius: '4px',
                      padding: '2px 6px',
                      display: 'inline-block',
                    }}
                  >
                    Capped from {verdictDetails.raw_weighted_score.toFixed(2)} weighted
                  </span>
                )}
            </div>

            <div style={styles.overallScoreRight}>
              <div style={styles.verdictBadgeRow}>
                <span
                  style={{
                    ...styles.verdictStatusPill,
                    backgroundColor: verdictTheme.bg,
                    color: verdictTheme.color,
                    border: `1.5px solid ${verdictTheme.border}`,
                  }}
                >
                  {verdictTheme.icon === 'pass' && <CheckCircle2 size={14} color={verdictTheme.color} />}
                  {verdictTheme.icon === 'warn' && <AlertCircle size={14} color={verdictTheme.color} />}
                  {verdictTheme.icon === 'fail' && <XCircle size={14} color={verdictTheme.color} />}
                  <span>{verdictTheme.label}</span>
                </span>
                {verdictDetails && (
                  <span style={styles.metaPill}>
                    Confidence: {verdictDetails.confidence.toUpperCase()}
                  </span>
                )}
              </div>
              <p style={styles.verdictText}>
                {verdictDetails?.reasoning_summary || result.verdict || 'Evaluation completed.'}
              </p>
            </div>
          </div>

          {/* Per-Dimension Quick Score Strip */}
          <div style={styles.dimensionStripGrid}>
            {result.relevance && (
              <div style={styles.dimTile}>
                <div style={styles.dimTileTop}>
                  <span style={styles.dimTileTitle}>Relevance (25%)</span>
                  <span
                    style={{
                      ...styles.dimTileScore,
                      color: getScoreAccentColor(result.relevance.score),
                    }}
                  >
                    {result.relevance.score.toFixed(1)}
                  </span>
                </div>
                <div style={styles.progressTrack}>
                  <div
                    style={{
                      ...styles.progressFill,
                      width: `${Math.min(100, result.relevance.score * 10)}%`,
                      backgroundColor: getScoreAccentColor(result.relevance.score),
                    }}
                  />
                </div>
                <span style={styles.dimTileSub}>
                  {result.relevance.classification.replace(/_/g, ' ')}
                </span>
              </div>
            )}

            {result.accuracy && (
              <div style={styles.dimTile}>
                <div style={styles.dimTileTop}>
                  <span style={styles.dimTileTitle}>Accuracy (35%)</span>
                  <span
                    style={{
                      ...styles.dimTileScore,
                      color: getScoreAccentColor(result.accuracy.score),
                    }}
                  >
                    {result.accuracy.score.toFixed(1)}
                  </span>
                </div>
                <div style={styles.progressTrack}>
                  <div
                    style={{
                      ...styles.progressFill,
                      width: `${Math.min(100, result.accuracy.score * 10)}%`,
                      backgroundColor: getScoreAccentColor(result.accuracy.score),
                    }}
                  />
                </div>
                <span style={styles.dimTileSub}>
                  {result.accuracy.classification.replace(/_/g, ' ')}
                </span>
              </div>
            )}

            {result.hallucination && (
              <div style={styles.dimTile}>
                <div style={styles.dimTileTop}>
                  <span style={styles.dimTileTitle}>Hallucination Risk (25%)</span>
                  <span
                    style={{
                      ...styles.dimTileScore,
                      color: getScoreAccentColor(result.hallucination.score, true),
                    }}
                  >
                    {result.hallucination.score.toFixed(1)}
                  </span>
                </div>
                <div style={styles.progressTrack}>
                  <div
                    style={{
                      ...styles.progressFill,
                      width: `${Math.min(100, (10 - result.hallucination.score) * 10)}%`,
                      backgroundColor: getScoreAccentColor(result.hallucination.score, true),
                    }}
                  />
                </div>
                <span style={styles.dimTileSub}>
                  {result.hallucination.severity} risk ({(10 - result.hallucination.score).toFixed(1)}/10 faithful)
                </span>
              </div>
            )}

            {result.completeness && (
              <div style={styles.dimTile}>
                <div style={styles.dimTileTop}>
                  <span style={styles.dimTileTitle}>Completeness (15%)</span>
                  <span
                    style={{
                      ...styles.dimTileScore,
                      color: getScoreAccentColor(result.completeness.score),
                    }}
                  >
                    {result.completeness.score.toFixed(1)}
                  </span>
                </div>
                <div style={styles.progressTrack}>
                  <div
                    style={{
                      ...styles.progressFill,
                      width: `${Math.min(100, result.completeness.score * 10)}%`,
                      backgroundColor: getScoreAccentColor(result.completeness.score),
                    }}
                  />
                </div>
                <span style={styles.dimTileSub}>
                  {result.completeness.classification.replace(/_/g, ' ')}
                </span>
              </div>
            )}
          </div>

          {/* Verdict Consolidated Strengths / Weaknesses / Critical Issues */}
          {verdictDetails &&
            (verdictDetails.critical_failures.length > 0 ||
              verdictDetails.strengths.length > 0 ||
              verdictDetails.weaknesses.length > 0 ||
              verdictDetails.major_issues.length > 0) && (
              <div style={styles.synthesisGrid}>
                {verdictDetails.critical_failures.length > 0 && (
                  <div style={styles.criticalBox}>
                    <div style={styles.synthHeading}>
                      <ShieldAlert size={14} color="#b91c1c" />
                      <span style={{ color: '#b91c1c' }}>CRITICAL FAILURES</span>
                    </div>
                    <ul style={styles.synthList}>
                      {verdictDetails.critical_failures.map((item, i) => (
                        <li key={i}>{item}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {verdictDetails.strengths.length > 0 && (
                  <div style={styles.strengthBox}>
                    <div style={styles.synthHeading}>
                      <ShieldCheck size={14} color="#15803d" />
                      <span style={{ color: '#15803d' }}>KEY STRENGTHS</span>
                    </div>
                    <ul style={styles.synthList}>
                      {verdictDetails.strengths.map((item, i) => (
                        <li key={i}>{item}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {(verdictDetails.weaknesses.length > 0 || verdictDetails.major_issues.length > 0) && (
                  <div style={styles.weaknessBox}>
                    <div style={styles.synthHeading}>
                      <AlertTriangle size={14} color="#b45309" />
                      <span style={{ color: '#b45309' }}>AREAS FOR IMPROVEMENT & ISSUES</span>
                    </div>
                    <ul style={styles.synthList}>
                      {Array.from(
                        new Set([...verdictDetails.major_issues, ...verdictDetails.weaknesses])
                      )
                        .filter((x) => !verdictDetails.critical_failures.includes(x))
                        .map((item, i) => (
                          <li key={i}>{item}</li>
                        ))}
                    </ul>
                  </div>
                )}
              </div>
            )}
        </div>
      )}

      {/* 1. Relevance Judge Card */}
      {result.relevance && (
        <div style={styles.card}>
          <div style={styles.cardHeader}>
            <div style={styles.cardBadgeGroup}>
              <span style={styles.cardTypeTag}>RELEVANCE JUDGE AGENT</span>
              <span
                style={{
                  ...styles.classificationBadge,
                  ...getRelevanceBadgeStyle(result.relevance.classification),
                }}
              >
                {result.relevance.classification.replace(/_/g, ' ').toUpperCase()}
              </span>
            </div>

            <div style={styles.scoreBox}>
              <span style={styles.scoreNumber}>{result.relevance.score.toFixed(1)}</span>
              <span style={styles.scoreMax}>/ 10.0</span>
            </div>
          </div>

          <div style={styles.metaInfoRow}>
            <span style={styles.metaPill}>Confidence: {result.relevance.confidence.toUpperCase()}</span>
            <span style={styles.metaPill}>Model: {result.relevance.evaluator_model}</span>
          </div>

          <div style={styles.reasoningBox}>
            <h5 style={styles.sectionSubtitle}>Assessment Reasoning</h5>
            <p style={styles.reasoningText}>{result.relevance.reasoning}</p>
          </div>

          {((result.relevance.key_points_addressed?.length ?? 0) > 0 ||
            (result.relevance.key_points_missed?.length ?? 0) > 0) && (
            <div style={styles.pointsGrid}>
              {(result.relevance.key_points_addressed?.length ?? 0) > 0 && (
                <div>
                  <span style={styles.pointGroupLabel}>Key Points Addressed:</span>
                  <div style={styles.tagRow}>
                    {result.relevance.key_points_addressed.map((pt, idx) => (
                      <span key={idx} style={styles.tagAddressed}>
                        <Check size={12} strokeWidth={2.5} />
                        <span>{pt}</span>
                      </span>
                    ))}
                  </div>
                </div>
              )}

              {(result.relevance.key_points_missed?.length ?? 0) > 0 && (
                <div>
                  <span style={styles.pointGroupLabel}>Key Points Missed / Ignored:</span>
                  <div style={styles.tagRow}>
                    {result.relevance.key_points_missed.map((pt, idx) => (
                      <span key={idx} style={styles.tagMissed}>
                        <span>• {pt}</span>
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* 2. Accuracy Judge Card */}
      {result.accuracy && (
        <div style={styles.card}>
          <div style={styles.cardHeader}>
            <div style={styles.cardBadgeGroup}>
              <span style={styles.cardTypeTag}>ACCURACY JUDGE AGENT</span>
              <span
                style={{
                  ...styles.classificationBadge,
                  ...getAccuracyBadgeStyle(result.accuracy.classification),
                }}
              >
                {result.accuracy.classification.replace(/_/g, ' ').toUpperCase()}
              </span>
            </div>

            <div style={styles.scoreBox}>
              <span style={styles.scoreNumber}>{result.accuracy.score.toFixed(1)}</span>
              <span style={styles.scoreMax}>/ 10.0</span>
            </div>
          </div>

          <div style={styles.metaInfoRow}>
            <span style={styles.metaPill}>Confidence: {result.accuracy.confidence.toUpperCase()}</span>
            <span style={styles.metaPill}>Model: {result.accuracy.evaluator_model}</span>
          </div>

          <div style={styles.reasoningBox}>
            <h5 style={styles.sectionSubtitle}>Assessment Reasoning</h5>
            <p style={styles.reasoningText}>{result.accuracy.reasoning}</p>
          </div>

          {(result.accuracy.contradictory_claims?.length ?? 0) > 0 && (
            <div style={styles.contradictionAlertBox}>
              <div style={styles.contradictionHeader}>
                <AlertTriangle size={15} color="#b91c1c" strokeWidth={2.5} />
                <span style={{ ...styles.contradictionTitle, color: '#b91c1c' }}>
                  FACTUAL CONTRADICTION / UNVERIFIED CLAIM FLAGGED
                </span>
              </div>
              <p style={styles.contradictionDesc}>
                Claims conflicting with or uncorroborated by reference knowledge:
              </p>
              <div style={styles.tagRow}>
                {result.accuracy.contradictory_claims.map((claim, idx) => (
                  <span key={idx} style={styles.tagContradiction}>
                    <X size={12} strokeWidth={2.5} />
                    <span>{claim}</span>
                  </span>
                ))}
              </div>
            </div>
          )}

          {(result.accuracy.correct_claims?.length ?? 0) > 0 && (
            <div style={{ marginTop: '14px' }}>
              <span style={styles.pointGroupLabel}>Verified Factual Claims:</span>
              <div style={styles.tagRow}>
                {result.accuracy.correct_claims.map((claim, idx) => (
                  <span key={idx} style={styles.tagAddressed}>
                    <Check size={12} strokeWidth={2.5} />
                    <span>{claim}</span>
                  </span>
                ))}
              </div>
            </div>
          )}

          {(result.accuracy.supporting_evidence?.length ?? 0) > 0 && (
            <div style={{ marginTop: '16px' }}>
              <span style={styles.pointGroupLabel}>Grounding Citations:</span>
              <div style={styles.citationList}>
                {result.accuracy.supporting_evidence.map((cit, idx) => (
                  <div key={idx} style={styles.citationCard}>
                    <div style={styles.citationHeader}>
                      <span
                        style={
                          cit.relation === 'contradicts'
                            ? styles.citationRelationContradicts
                            : styles.citationRelationSupports
                        }
                      >
                        {cit.relation.toUpperCase()}
                      </span>
                      <span style={styles.citationSourceId}>Source: {cit.source_id}</span>
                    </div>
                    <div style={styles.citationExcerpt}>"{cit.excerpt}"</div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* 3. Hallucination Detection Agent Card */}
      {result.hallucination && (
        <div style={styles.card}>
          <div style={styles.cardHeader}>
            <div style={styles.cardBadgeGroup}>
              <span style={styles.cardTypeTag}>HALLUCINATION DETECTION AGENT</span>
              <span
                style={{
                  ...styles.classificationBadge,
                  ...getHallucinationBadgeStyle(result.hallucination.severity),
                }}
              >
                {result.hallucination.severity.toUpperCase()} RISK
              </span>
              {result.hallucination.hallucination_detected ? (
                <span style={styles.detectedAlertBadge}>
                  <AlertTriangle size={12} strokeWidth={2.5} />
                  <span>HALLUCINATION DETECTED</span>
                </span>
              ) : (
                <span style={styles.detectedCleanBadge}>
                  <Check size={12} strokeWidth={2.5} />
                  <span>GROUNDED / NO HALLUCINATION</span>
                </span>
              )}
            </div>

            <div style={styles.scoreBox}>
              <span style={styles.scoreNumber}>{result.hallucination.score.toFixed(1)}</span>
              <span style={styles.scoreMax}>/ 10.0</span>
            </div>
          </div>

          <div style={styles.metaInfoRow}>
            <span style={styles.metaPill}>Confidence: {result.hallucination.confidence.toUpperCase()}</span>
            <span style={styles.metaPill}>Model: {result.hallucination.evaluator_model}</span>
            <span style={styles.metaPill}>Scale: 0.0 (Grounded) — 10.0 (Severe Risk)</span>
          </div>

          <div style={styles.reasoningBox}>
            <h5 style={styles.sectionSubtitle}>Assessment Reasoning</h5>
            <p style={styles.reasoningText}>{result.hallucination.reasoning}</p>
          </div>

          <div style={styles.claimCountsSummary}>
            <div style={styles.claimCountPill}>
              <span>Total Claims:</span>
              <strong>{result.hallucination.total_claims}</strong>
            </div>
            <div style={styles.claimCountPill}>
              <Check size={12} strokeWidth={2.5} color="#15803d" />
              <span>Supported:</span>
              <strong>{result.hallucination.supported_claims_count}</strong>
            </div>
            {result.hallucination.unsupported_claims_count > 0 && (
              <div style={{ ...styles.claimCountPill, borderColor: '#fde68a', backgroundColor: '#fffbeb', color: '#b45309' }}>
                <AlertTriangle size={12} strokeWidth={2.5} />
                <span>Unsupported:</span>
                <strong>{result.hallucination.unsupported_claims_count}</strong>
              </div>
            )}
            {result.hallucination.contradicted_claims_count > 0 && (
              <div style={{ ...styles.claimCountPill, borderColor: '#fecaca', backgroundColor: '#fef2f2', color: '#b91c1c' }}>
                <X size={12} strokeWidth={2.5} />
                <span>Contradicted:</span>
                <strong>{result.hallucination.contradicted_claims_count}</strong>
              </div>
            )}
          </div>

          {(result.hallucination.claims?.length ?? 0) > 0 && (
            <div style={{ marginTop: '14px' }}>
              <span style={styles.pointGroupLabel}>Claim-by-Claim Verification & Grounding:</span>
              <div style={styles.claimVerificationList}>
                {result.hallucination.claims.map((claimItem, idx) => {
                  const isContradicted = claimItem.status === 'contradicted';
                  const isUnsupported = claimItem.status === 'unsupported';
                  const cardStyle = isContradicted
                    ? styles.claimCardContradicted
                    : isUnsupported
                    ? styles.claimCardUnsupported
                    : styles.claimCard;

                  return (
                    <div key={idx} style={cardStyle}>
                      <div style={styles.claimHeader}>
                        <div>
                          {claimItem.status === 'supported' && (
                            <span style={styles.claimStatusSupported}>
                              <Check size={11} strokeWidth={2.5} />
                              <span>SUPPORTED</span>
                            </span>
                          )}
                          {claimItem.status === 'unsupported' && (
                            <span style={styles.claimStatusUnsupported}>
                              <AlertTriangle size={11} strokeWidth={2.5} />
                              <span>UNSUPPORTED / HALLUCINATED</span>
                            </span>
                          )}
                          {claimItem.status === 'contradicted' && (
                            <span style={styles.claimStatusContradicted}>
                              <X size={11} strokeWidth={2.5} />
                              <span>CONTRADICTED</span>
                            </span>
                          )}
                        </div>
                        {claimItem.source_id && (
                          <span style={styles.citationSourceId}>Source: {claimItem.source_id}</span>
                        )}
                      </div>

                      <p style={styles.claimText}>"{claimItem.claim}"</p>
                      <p style={styles.claimExplanation}>{claimItem.explanation}</p>

                      {claimItem.evidence_excerpt && (
                        <div style={styles.claimEvidenceExcerpt}>
                          Reference Ground Truth: "{claimItem.evidence_excerpt}"
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      )}

      {/* 4. Completeness Judge Card (Milestone 3.1) */}
      {result.completeness && (
        <div style={styles.card}>
          <div style={styles.cardHeader}>
            <div style={styles.cardBadgeGroup}>
              <span style={styles.cardTypeTag}>COMPLETENESS JUDGE AGENT</span>
              <span
                style={{
                  ...styles.classificationBadge,
                  ...getCompletenessBadgeStyle(result.completeness.classification),
                }}
              >
                {result.completeness.classification.replace(/_/g, ' ').toUpperCase()}
              </span>
              <span style={styles.metaPill}>
                Coverage: {Math.round(result.completeness.coverage_ratio * 100)}%
              </span>
            </div>

            <div style={styles.scoreBox}>
              <span style={styles.scoreNumber}>{result.completeness.score.toFixed(1)}</span>
              <span style={styles.scoreMax}>/ 10.0</span>
            </div>
          </div>

          <div style={styles.metaInfoRow}>
            <span style={styles.metaPill}>Confidence: {result.completeness.confidence.toUpperCase()}</span>
            <span style={styles.metaPill}>Model: {result.completeness.evaluator_model}</span>
            <span style={styles.metaPill}>
              Aspects: {result.completeness.addressed_aspects.length} addressed,{' '}
              {result.completeness.partially_addressed_aspects.length} partial,{' '}
              {result.completeness.missing_aspects.length} missing
            </span>
          </div>

          <div style={styles.reasoningBox}>
            <h5 style={styles.sectionSubtitle}>Assessment Reasoning</h5>
            <p style={styles.reasoningText}>{result.completeness.reasoning}</p>
          </div>

          {/* Aspect-by-Aspect Coverage Breakdown */}
          {(result.completeness.aspect_coverage?.length ?? 0) > 0 && (
            <div style={{ marginTop: '14px' }}>
              <span style={styles.pointGroupLabel}>Aspect & Requirement Coverage Breakdown:</span>
              <div style={styles.claimVerificationList}>
                {result.completeness.aspect_coverage.map((asp, idx) => (
                  <div
                    key={idx}
                    style={{
                      ...styles.claimCard,
                      borderColor:
                        asp.status === 'missing'
                          ? '#fecaca'
                          : asp.status === 'partially_addressed'
                          ? '#fde68a'
                          : '#e4e4e7',
                    }}
                  >
                    <div style={styles.claimHeader}>
                      <div>
                        {asp.status === 'addressed' && (
                          <span style={styles.claimStatusSupported}>
                            <Check size={11} strokeWidth={2.5} />
                            <span>ADDRESSED</span>
                          </span>
                        )}
                        {asp.status === 'partially_addressed' && (
                          <span style={styles.claimStatusUnsupported}>
                            <AlertTriangle size={11} strokeWidth={2.5} />
                            <span>PARTIALLY ADDRESSED</span>
                          </span>
                        )}
                        {asp.status === 'missing' && (
                          <span style={styles.claimStatusContradicted}>
                            <X size={11} strokeWidth={2.5} />
                            <span>MISSING / OMITTED</span>
                          </span>
                        )}
                      </div>
                      <span style={styles.citationSourceId}>
                        Expectation Source: {asp.source.replace(/_/g, ' ')}
                      </span>
                    </div>
                    <p style={styles.claimText}>{asp.aspect}</p>
                    <p style={{ ...styles.claimExplanation, marginBottom: 0 }}>{asp.detail}</p>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* 5. Dynamic Evidence, Freshness & Adversarial Audit Card */}
      <div style={styles.card}>
        <div style={styles.cardHeader}>
          <div style={styles.cardBadgeGroup}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
              <Database size={16} color="#09090b" />
              <span style={styles.cardTypeTag}>DYNAMIC EVIDENCE &amp; FRESHNESS ENGINE</span>
            </div>
            {result.dynamic_evidence && (
              <span
                style={{
                  ...styles.freshnessBadge,
                  ...(result.dynamic_evidence.freshness_status === 'fresh'
                    ? { backgroundColor: '#f0fdf4', color: '#15803d', borderColor: '#bbf7d0' }
                    : result.dynamic_evidence.freshness_status === 'stale'
                    ? { backgroundColor: '#fffbeb', color: '#b45309', borderColor: '#fde68a' }
                    : result.dynamic_evidence.freshness_status === 'insufficient'
                    ? { backgroundColor: '#fef2f2', color: '#b91c1c', borderColor: '#fecaca' }
                    : { backgroundColor: '#f4f4f5', color: '#3f3f46', borderColor: '#e4e4e7' }),
                }}
              >
                {result.dynamic_evidence.freshness_status === 'fresh'
                  ? 'FRESH EVIDENCE'
                  : result.dynamic_evidence.freshness_status === 'stale'
                  ? 'STALE WARNING'
                  : result.dynamic_evidence.freshness_status === 'insufficient'
                  ? 'INSUFFICIENT'
                  : 'TIMELESS REFERENCE'}
              </span>
            )}
          </div>
          <span style={styles.evidenceCountBadge}>
            {result.retrieved_evidence?.length || 0} chunks extracted
          </span>
        </div>

        {result.dynamic_evidence && (
          <div style={styles.dynamicAuditBox}>
            <div style={styles.dynamicAuditRow}>
              <span style={styles.dynamicTagChip}>
                Temporal Mode: <strong>{result.dynamic_evidence.temporal_intent.replace('_', ' ')}</strong>
              </span>
              {result.dynamic_evidence.live_fallback_triggered && (
                <span style={{ ...styles.dynamicTagChip, backgroundColor: '#eff6ff', borderColor: '#bfdbfe', color: '#1d4ed8' }}>
                  Live Web / Wikipedia Fallback: <strong>{result.dynamic_evidence.live_passages_count}</strong> passage(s)
                </span>
              )}
              {result.dynamic_evidence.adversarial_check_triggered && (
                <span
                  style={{
                    ...styles.dynamicTagChip,
                    ...(result.dynamic_evidence.counter_conflicts_detected > 0
                      ? { backgroundColor: '#fef2f2', borderColor: '#fecaca', color: '#b91c1c' }
                      : { backgroundColor: '#fafafa', borderColor: '#e4e4e7', color: '#3f3f46' }),
                  }}
                >
                  Devil&apos;s Advocate:{' '}
                  <strong>
                    {result.dynamic_evidence.counter_conflicts_detected > 0
                      ? `${result.dynamic_evidence.counter_conflicts_detected} Conflict(s)`
                      : 'Checked'}
                  </strong>
                </span>
              )}
            </div>

            {result.dynamic_evidence.freshness_warning && (
              <div style={styles.dynamicWarningLine}>
                <AlertTriangle size={13} color="#b45309" />
                <span>{result.dynamic_evidence.freshness_warning}</span>
              </div>
            )}

            {result.dynamic_evidence.live_fallback_reason && (
              <div style={styles.dynamicMetaLine}>
                <strong>Live Fallback:</strong> {result.dynamic_evidence.live_fallback_reason}
              </div>
            )}

            {result.dynamic_evidence.adversarial_summary && (
              <div style={styles.dynamicMetaLine}>
                <strong>Adversarial Counter-Check:</strong> {result.dynamic_evidence.adversarial_summary}
                {result.dynamic_evidence.counter_queries?.length > 0 && (
                  <div style={styles.counterQueryList}>
                    {result.dynamic_evidence.counter_queries.map((cq, cIdx) => (
                      <span key={cIdx} style={styles.counterQueryChip}>
                        Probe {cIdx + 1}: &ldquo;{cq}&rdquo;
                      </span>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        )}

        <p style={styles.evidenceIntro}>
          Ranked evidence passages retrieved from ChromaDB knowledge base, live Wikipedia/Web fallback, and adversarial counter-checks:
        </p>

        {(!result.retrieved_evidence || result.retrieved_evidence.length === 0) ? (
          <p style={styles.noEvidenceText}>
            No relevant reference passages matched the query above the similarity threshold.
          </p>
        ) : (
          <div style={styles.evidenceList}>
            {result.retrieved_evidence.map((chunk, idx) => (
              <div key={chunk.chunk_id || idx} style={styles.evidenceItem}>
                <div style={styles.evidenceItemHeader}>
                  <span style={styles.similarityBadge}>
                    {(chunk.similarity_score * 100).toFixed(1)}% Match
                  </span>
                  <span style={styles.datasetBadge}>{chunk.dataset_name.toUpperCase()}</span>
                  {chunk.evidence_role === 'adversarial_counter' && (
                    <span style={styles.counterRoleBadge}>DEVIL&apos;S ADVOCATE</span>
                  )}
                  {chunk.evidence_role === 'live_fallback' && (
                    <span style={styles.liveRoleBadge}>LIVE FALLBACK</span>
                  )}
                  {chunk.freshness_status && chunk.freshness_status !== 'unknown' && (
                    <span style={styles.evidenceTopicBadge}>
                      {chunk.source_date ? `${chunk.source_date} · ` : ''}
                      {chunk.freshness_status.toUpperCase()}
                    </span>
                  )}
                  {chunk.title && <span style={styles.evidenceTopicBadge}>{chunk.title}</span>}
                  {chunk.category && !chunk.title && (
                    <span style={styles.evidenceTopicBadge}>Topic: {chunk.category}</span>
                  )}
                  {chunk.source_url && (
                    <a
                      href={chunk.source_url}
                      target="_blank"
                      rel="noreferrer"
                      style={styles.sourceUrlLink}
                    >
                      Source ↗
                    </a>
                  )}
                  <span style={styles.sourceIdBadge}>#{chunk.source_record_id}</span>
                </div>
                <div style={styles.evidenceTextQuote}>{chunk.text}</div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};

const styles: Record<string, React.CSSProperties> = {
  resultsContainer: {
    marginBottom: '28px',
    border: '1px solid #e4e4e7',
    borderRadius: '12px',
    padding: '24px',
    backgroundColor: '#ffffff',
    boxShadow: '0 1px 3px rgba(0, 0, 0, 0.04)',
  },
  resultsHeader: {
    display: 'flex',
    alignItems: 'flex-start',
    justifyContent: 'space-between',
    marginBottom: '20px',
    borderBottom: '1px solid #f4f4f5',
    paddingBottom: '16px',
    flexWrap: 'wrap',
    gap: '12px',
  },
  resultsPill: {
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
    marginBottom: '8px',
  },
  resultsTitle: {
    fontSize: '20px',
    fontWeight: '800',
    color: '#09090b',
    margin: '0 0 4px 0',
  },
  resultsSubtitle: {
    fontSize: '13px',
    color: '#71717a',
    margin: 0,
  },
  rerunBtn: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '8px',
    padding: '8px 14px',
    fontSize: '13px',
    fontWeight: '600',
    color: '#09090b',
    backgroundColor: '#ffffff',
    border: '1px solid #e4e4e7',
    borderRadius: '6px',
    cursor: 'pointer',
  },
  verdictHeroCard: {
    backgroundColor: '#fafafa',
    border: '1.5px solid #e4e4e7',
    borderRadius: '10px',
    padding: '20px',
    marginBottom: '20px',
  },
  verdictHeroTop: {
    display: 'flex',
    alignItems: 'flex-start',
    gap: '24px',
    flexWrap: 'wrap',
    marginBottom: '18px',
  },
  overallScoreLeft: {
    display: 'flex',
    flexDirection: 'column',
    borderRight: '1px solid #e4e4e7',
    paddingRight: '24px',
    minWidth: '140px',
  },
  overallScoreLabel: {
    fontSize: '10.5px',
    fontWeight: '800',
    letterSpacing: '0.8px',
    color: '#71717a',
  },
  overallScoreValue: {
    display: 'flex',
    alignItems: 'baseline',
    gap: '4px',
    marginTop: '4px',
  },
  overallScoreNumber: {
    fontSize: '34px',
    fontWeight: '900',
    color: '#09090b',
    lineHeight: 1,
  },
  overallScoreMax: {
    fontSize: '14px',
    fontWeight: '600',
    color: '#71717a',
  },
  overallScoreRight: {
    flex: 1,
    minWidth: '240px',
  },
  verdictBadgeRow: {
    display: 'flex',
    alignItems: 'center',
    gap: '10px',
    marginBottom: '8px',
    flexWrap: 'wrap',
  },
  verdictStatusPill: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '6px',
    padding: '4px 12px',
    borderRadius: '100px',
    fontSize: '12px',
    fontWeight: '800',
    letterSpacing: '0.6px',
  },
  verdictText: {
    fontSize: '14px',
    fontWeight: '500',
    color: '#18181b',
    lineHeight: '1.55',
    margin: 0,
  },
  dimensionStripGrid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))',
    gap: '12px',
  },
  dimTile: {
    backgroundColor: '#ffffff',
    border: '1px solid #e4e4e7',
    borderRadius: '8px',
    padding: '12px 14px',
  },
  dimTileTop: {
    display: 'flex',
    alignItems: 'baseline',
    justifyContent: 'space-between',
    marginBottom: '6px',
  },
  dimTileTitle: {
    fontSize: '11.5px',
    fontWeight: '700',
    color: '#52525b',
  },
  dimTileScore: {
    fontSize: '18px',
    fontWeight: '800',
  },
  progressTrack: {
    height: '5px',
    borderRadius: '999px',
    backgroundColor: '#f4f4f5',
    overflow: 'hidden',
    marginBottom: '6px',
  },
  progressFill: {
    height: '100%',
    borderRadius: '999px',
    transition: 'width 0.3s ease',
  },
  dimTileSub: {
    fontSize: '11px',
    color: '#71717a',
    textTransform: 'capitalize',
    display: 'block',
  },
  synthesisGrid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fit, minmax(230px, 1fr))',
    gap: '12px',
    marginTop: '14px',
  },
  criticalBox: {
    backgroundColor: '#fef2f2',
    border: '1px solid #fecaca',
    borderRadius: '8px',
    padding: '12px 14px',
  },
  strengthBox: {
    backgroundColor: '#f0fdf4',
    border: '1px solid #bbf7d0',
    borderRadius: '8px',
    padding: '12px 14px',
  },
  weaknessBox: {
    backgroundColor: '#fffbeb',
    border: '1px solid #fde68a',
    borderRadius: '8px',
    padding: '12px 14px',
  },
  synthHeading: {
    display: 'flex',
    alignItems: 'center',
    gap: '6px',
    fontSize: '11px',
    fontWeight: '800',
    letterSpacing: '0.6px',
    marginBottom: '6px',
  },
  synthList: {
    margin: 0,
    paddingLeft: '16px',
    fontSize: '12.5px',
    color: '#18181b',
    lineHeight: '1.5',
  },
  card: {
    border: '1px solid #e4e4e7',
    borderRadius: '10px',
    padding: '20px',
    backgroundColor: '#fafafa',
    marginBottom: '18px',
  },
  cardHeader: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginBottom: '14px',
    flexWrap: 'wrap',
    gap: '10px',
  },
  cardBadgeGroup: {
    display: 'flex',
    alignItems: 'center',
    gap: '10px',
    flexWrap: 'wrap',
  },
  cardTypeTag: {
    fontSize: '11px',
    fontWeight: '800',
    letterSpacing: '0.8px',
    color: '#09090b',
  },
  classificationBadge: {
    fontSize: '11px',
    fontWeight: '700',
    padding: '3px 9px',
    borderRadius: '100px',
    letterSpacing: '0.5px',
  },
  scoreBox: {
    display: 'flex',
    alignItems: 'baseline',
    gap: '4px',
  },
  scoreNumber: {
    fontSize: '26px',
    fontWeight: '900',
    color: '#09090b',
    lineHeight: 1,
  },
  scoreMax: {
    fontSize: '13px',
    fontWeight: '600',
    color: '#71717a',
  },
  metaInfoRow: {
    display: 'flex',
    gap: '8px',
    marginBottom: '14px',
    flexWrap: 'wrap',
  },
  metaPill: {
    fontSize: '11px',
    color: '#52525b',
    backgroundColor: '#ffffff',
    border: '1px solid #e4e4e7',
    padding: '3px 8px',
    borderRadius: '4px',
    fontWeight: '500',
  },
  reasoningBox: {
    backgroundColor: '#ffffff',
    border: '1px solid #e4e4e7',
    borderRadius: '8px',
    padding: '14px 16px',
    marginBottom: '14px',
  },
  sectionSubtitle: {
    fontSize: '11.5px',
    fontWeight: '700',
    textTransform: 'uppercase',
    letterSpacing: '0.5px',
    color: '#09090b',
    margin: '0 0 6px 0',
  },
  reasoningText: {
    fontSize: '14px',
    color: '#18181b',
    lineHeight: '1.6',
    margin: 0,
  },
  pointsGrid: {
    display: 'flex',
    flexDirection: 'column',
    gap: '12px',
    marginTop: '12px',
  },
  pointGroupLabel: {
    fontSize: '12px',
    fontWeight: '700',
    color: '#09090b',
    display: 'block',
    marginBottom: '6px',
  },
  tagRow: {
    display: 'flex',
    flexWrap: 'wrap',
    gap: '6px',
  },
  tagAddressed: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '5px',
    fontSize: '12px',
    fontWeight: '600',
    backgroundColor: '#ffffff',
    color: '#09090b',
    border: '1px solid #d4d4d8',
    padding: '4px 10px',
    borderRadius: '6px',
  },
  tagMissed: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '5px',
    fontSize: '12px',
    fontWeight: '500',
    backgroundColor: '#ffffff',
    color: '#71717a',
    border: '1px solid #e4e4e7',
    padding: '4px 10px',
    borderRadius: '6px',
  },
  contradictionAlertBox: {
    backgroundColor: '#fef2f2',
    border: '1.5px solid #fecaca',
    borderLeft: '4px solid #b91c1c',
    borderRadius: '8px',
    padding: '14px 16px',
    marginTop: '12px',
  },
  contradictionHeader: {
    display: 'flex',
    alignItems: 'center',
    gap: '8px',
    marginBottom: '6px',
  },
  contradictionTitle: {
    fontSize: '12px',
    fontWeight: '800',
    letterSpacing: '0.6px',
  },
  contradictionDesc: {
    fontSize: '13px',
    color: '#52525b',
    margin: '0 0 10px 0',
    lineHeight: '1.4',
  },
  tagContradiction: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '6px',
    fontSize: '12px',
    fontWeight: '700',
    backgroundColor: '#b91c1c',
    color: '#ffffff',
    padding: '4px 10px',
    borderRadius: '6px',
  },
  citationList: {
    display: 'flex',
    flexDirection: 'column',
    gap: '10px',
    marginTop: '8px',
  },
  citationCard: {
    backgroundColor: '#ffffff',
    border: '1px solid #e4e4e7',
    borderRadius: '6px',
    padding: '12px 14px',
  },
  citationHeader: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginBottom: '6px',
    flexWrap: 'wrap',
    gap: '6px',
  },
  citationRelationSupports: {
    fontSize: '11px',
    fontWeight: '800',
    letterSpacing: '0.5px',
    backgroundColor: '#f0fdf4',
    color: '#15803d',
    border: '1px solid #bbf7d0',
    padding: '2px 8px',
    borderRadius: '4px',
  },
  citationRelationContradicts: {
    fontSize: '11px',
    fontWeight: '800',
    letterSpacing: '0.5px',
    backgroundColor: '#fef2f2',
    color: '#b91c1c',
    border: '1px solid #fecaca',
    padding: '2px 8px',
    borderRadius: '4px',
  },
  citationSourceId: {
    fontSize: '11px',
    color: '#71717a',
    fontWeight: '500',
  },
  citationExcerpt: {
    fontSize: '13px',
    lineHeight: '1.5',
    color: '#27272a',
    fontStyle: 'italic',
    borderLeft: '2px solid #e4e4e7',
    paddingLeft: '10px',
  },
  detectedAlertBadge: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '4px',
    fontSize: '11px',
    fontWeight: '800',
    letterSpacing: '0.5px',
    backgroundColor: '#b91c1c',
    color: '#ffffff',
    padding: '3px 8px',
    borderRadius: '100px',
  },
  detectedCleanBadge: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '4px',
    fontSize: '11px',
    fontWeight: '700',
    letterSpacing: '0.5px',
    backgroundColor: '#f0fdf4',
    color: '#15803d',
    border: '1px solid #bbf7d0',
    padding: '3px 8px',
    borderRadius: '100px',
  },
  claimCountsSummary: {
    display: 'flex',
    gap: '10px',
    marginBottom: '14px',
    flexWrap: 'wrap',
  },
  claimCountPill: {
    fontSize: '11px',
    fontWeight: '700',
    letterSpacing: '0.5px',
    padding: '4px 10px',
    borderRadius: '6px',
    backgroundColor: '#ffffff',
    border: '1px solid #e4e4e7',
    color: '#09090b',
    display: 'inline-flex',
    alignItems: 'center',
    gap: '6px',
  },
  claimVerificationList: {
    display: 'flex',
    flexDirection: 'column',
    gap: '10px',
    marginTop: '8px',
  },
  claimCard: {
    backgroundColor: '#ffffff',
    border: '1px solid #e4e4e7',
    borderRadius: '8px',
    padding: '12px 14px',
  },
  claimCardContradicted: {
    backgroundColor: '#fef2f2',
    border: '1.5px solid #fecaca',
    borderRadius: '8px',
    padding: '12px 14px',
  },
  claimCardUnsupported: {
    backgroundColor: '#fffbeb',
    border: '1px dashed #fbbf24',
    borderRadius: '8px',
    padding: '12px 14px',
  },
  claimHeader: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginBottom: '6px',
    flexWrap: 'wrap',
    gap: '8px',
  },
  claimStatusSupported: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '5px',
    fontSize: '10.5px',
    fontWeight: '800',
    letterSpacing: '0.5px',
    backgroundColor: '#f0fdf4',
    color: '#15803d',
    border: '1px solid #bbf7d0',
    padding: '2px 8px',
    borderRadius: '4px',
  },
  claimStatusUnsupported: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '5px',
    fontSize: '10.5px',
    fontWeight: '700',
    letterSpacing: '0.5px',
    backgroundColor: '#ffffff',
    color: '#b45309',
    border: '1px solid #fde68a',
    padding: '2px 8px',
    borderRadius: '4px',
  },
  claimStatusContradicted: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '5px',
    fontSize: '10.5px',
    fontWeight: '800',
    letterSpacing: '0.5px',
    backgroundColor: '#b91c1c',
    color: '#ffffff',
    padding: '2px 8px',
    borderRadius: '4px',
  },
  claimText: {
    fontSize: '13.5px',
    fontWeight: '600',
    color: '#09090b',
    margin: '0 0 4px 0',
    lineHeight: '1.5',
  },
  claimExplanation: {
    fontSize: '12.5px',
    color: '#52525b',
    margin: '0 0 8px 0',
    lineHeight: '1.5',
  },
  claimEvidenceExcerpt: {
    fontSize: '12px',
    lineHeight: '1.5',
    color: '#27272a',
    fontStyle: 'italic',
    borderLeft: '2.5px solid #09090b',
    backgroundColor: '#ffffff',
    padding: '6px 10px',
    borderRadius: '0 4px 4px 0',
  },
  evidenceIntro: {
    fontSize: '13px',
    color: '#71717a',
    marginBottom: '12px',
    marginTop: 0,
  },
  evidenceCountBadge: {
    fontSize: '12px',
    fontWeight: '600',
    color: '#52525b',
    backgroundColor: '#ffffff',
    border: '1px solid #e4e4e7',
    padding: '3px 8px',
    borderRadius: '100px',
  },
  noEvidenceText: {
    fontSize: '13px',
    color: '#71717a',
    fontStyle: 'italic',
    padding: '12px',
    backgroundColor: '#ffffff',
    border: '1px dashed #d4d4d8',
    borderRadius: '6px',
    margin: 0,
  },
  evidenceList: {
    display: 'flex',
    flexDirection: 'column',
    gap: '10px',
  },
  evidenceItem: {
    backgroundColor: '#ffffff',
    border: '1px solid #e4e4e7',
    borderRadius: '8px',
    padding: '12px 14px',
  },
  evidenceItemHeader: {
    display: 'flex',
    alignItems: 'center',
    gap: '8px',
    marginBottom: '8px',
    flexWrap: 'wrap',
  },
  similarityBadge: {
    fontSize: '11.5px',
    fontWeight: '800',
    color: '#09090b',
    backgroundColor: '#f4f4f5',
    padding: '2px 8px',
    borderRadius: '4px',
  },
  datasetBadge: {
    fontSize: '10.5px',
    fontWeight: '700',
    letterSpacing: '0.5px',
    color: '#ffffff',
    backgroundColor: '#09090b',
    padding: '2px 7px',
    borderRadius: '4px',
  },
  evidenceTopicBadge: {
    fontSize: '11px',
    fontWeight: '600',
    color: '#52525b',
    backgroundColor: '#f4f4f5',
    padding: '2px 7px',
    borderRadius: '4px',
  },
  sourceIdBadge: {
    fontSize: '11px',
    fontWeight: '500',
    color: '#71717a',
    marginLeft: 'auto',
  },
  evidenceTextQuote: {
    fontSize: '13px',
    lineHeight: '1.55',
    color: '#18181b',
    borderLeft: '3px solid #09090b',
    backgroundColor: '#fafafa',
    padding: '8px 12px',
    borderRadius: '0 6px 6px 0',
  },
  freshnessBadge: {
    fontSize: '11px',
    fontWeight: '700',
    letterSpacing: '0.4px',
    padding: '2px 8px',
    borderRadius: '100px',
    border: '1px solid #e4e4e7',
  },
  dynamicAuditBox: {
    backgroundColor: '#fafafa',
    border: '1px solid #e4e4e7',
    borderRadius: '8px',
    padding: '12px 14px',
    marginBottom: '14px',
    display: 'flex',
    flexDirection: 'column',
    gap: '8px',
  },
  dynamicAuditRow: {
    display: 'flex',
    flexWrap: 'wrap',
    gap: '8px',
  },
  dynamicTagChip: {
    fontSize: '11.5px',
    color: '#3f3f46',
    backgroundColor: '#ffffff',
    border: '1px solid #e4e4e7',
    borderRadius: '6px',
    padding: '3px 9px',
  },
  dynamicWarningLine: {
    display: 'flex',
    alignItems: 'center',
    gap: '6px',
    fontSize: '12.5px',
    color: '#b45309',
    backgroundColor: '#fffbeb',
    border: '1px solid #fde68a',
    borderRadius: '6px',
    padding: '6px 10px',
  },
  dynamicMetaLine: {
    fontSize: '12.5px',
    color: '#3f3f46',
    lineHeight: '1.45',
  },
  counterQueryList: {
    display: 'flex',
    flexWrap: 'wrap',
    gap: '6px',
    marginTop: '6px',
  },
  counterQueryChip: {
    fontSize: '11px',
    fontFamily: "'JetBrains Mono', monospace",
    color: '#52525b',
    backgroundColor: '#ffffff',
    border: '1px solid #e4e4e7',
    borderRadius: '4px',
    padding: '2px 7px',
  },
  counterRoleBadge: {
    fontSize: '10.5px',
    fontWeight: '700',
    letterSpacing: '0.4px',
    color: '#b91c1c',
    backgroundColor: '#fef2f2',
    border: '1px solid #fecaca',
    padding: '2px 7px',
    borderRadius: '4px',
  },
  liveRoleBadge: {
    fontSize: '10.5px',
    fontWeight: '700',
    letterSpacing: '0.4px',
    color: '#1d4ed8',
    backgroundColor: '#eff6ff',
    border: '1px solid #bfdbfe',
    padding: '2px 7px',
    borderRadius: '4px',
  },
  sourceUrlLink: {
    fontSize: '11.5px',
    fontWeight: '600',
    color: '#1d4ed8',
    textDecoration: 'none',
  },
};

export default EvaluationResultsView;
