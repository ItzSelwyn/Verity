/**
 * date.ts — Shared UTC-safe timestamp parsing and formatting utilities.
 *
 * SQLAlchemy / SQLite persists UTC datetimes as naive ISO strings without a
 * trailing 'Z'. JavaScript's `new Date(...)` interprets timezone-less ISO
 * strings as browser local time, shifting timestamps by the user's UTC offset
 * (e.g., +5h30m in IST). Normalizing timezone-less strings to UTC fixes both
 * existing database records and new responses.
 */

const HAS_TIMEZONE_RE = /(?:Z|[+-]\d{2}:?\d{2})$/i;

export function parseApiDate(isoString: string): Date {
  const trimmed = (isoString || '').trim();
  if (!trimmed) {
    return new Date(NaN);
  }
  const normalized = trimmed.includes(' ') && !trimmed.includes('T')
    ? trimmed.replace(' ', 'T')
    : trimmed;

  if (HAS_TIMEZONE_RE.test(normalized)) {
    return new Date(normalized);
  }
  return new Date(`${normalized}Z`);
}

export function formatRelativeTime(isoString: string): string {
  const date = parseApiDate(isoString);
  if (Number.isNaN(date.getTime())) return isoString;

  const now = new Date();
  const diffSeconds = Math.max(0, Math.floor((now.getTime() - date.getTime()) / 1000));

  if (diffSeconds < 60) return 'just now';
  if (diffSeconds < 3600) return `${Math.floor(diffSeconds / 60)}m ago`;
  if (diffSeconds < 86400) return `${Math.floor(diffSeconds / 3600)}h ago`;
  if (diffSeconds < 604800) return `${Math.floor(diffSeconds / 86400)}d ago`;

  return date.toLocaleDateString();
}

export function formatFullDate(isoString: string): string {
  const date = parseApiDate(isoString);
  if (Number.isNaN(date.getTime())) return isoString;

  return date.toLocaleString('en-US', {
    dateStyle: 'medium',
    timeStyle: 'short',
  });
}
