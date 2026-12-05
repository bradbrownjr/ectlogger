import { revisionProjection, RevisionRow } from '../../utils/logRevision';

export default function RevisionProjected({ row, enabled, project }: {
  row: RevisionRow;
  enabled: boolean;
  project: (value: RevisionRow) => string;
}) {
  if (!enabled) return null;
  const { original } = revisionProjection(row, project);
  return original === undefined ? null : <><del>{original || '\u00a0'}</del>{' '}</>;
}
