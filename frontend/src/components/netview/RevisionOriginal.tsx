import React from 'react';
import { revisionPair, RevisionRow } from '../../utils/logRevision';

// The current value remains owned by the existing view, preserving its controls.
export default function RevisionOriginal({ row, path, enabled, format = String }: {
  row: RevisionRow;
  path: string[];
  enabled: boolean;
  format?: (value: any) => React.ReactNode;
}) {
  if (!enabled) return null;
  const { original } = revisionPair(row, path);
  return original === undefined ? null : <><del>{format(original) || '\u00a0'}</del>{' '}</>;
}
