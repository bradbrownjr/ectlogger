import { useEffect, useState } from 'react';
import { Link as RouterLink, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import axios from 'axios';
import { Alert, Box, Button, CircularProgress, Container, Paper, Stack, Typography } from '@mui/material';
import BackArrow from '../../components/teams/BackArrow';
import TeamTrail from '../../components/teams/TeamTrail';
import ImportBatchFacts from '../../components/teams/imports/ImportBatchFacts';
import ImportUploadCard from '../../components/teams/imports/ImportUploadCard';
import { useAuth } from '../../contexts/AuthContext';
import { teamApi, teamImportApi, type TeamDetail, type TeamImportSummary } from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';
import { usePageName } from '../../utils/pageTitle';
import { teamViewKey } from '../../utils/teams';

// ========== TEAM IMPORTS: UPLOAD AND LIST ==========
// Remounted (key) for each team, account and admin mode, like the roster, so a list loaded for one viewer
// is never shown to the next. The list holds counts and names of files, never a value from a file.
export default function TeamImports() {
  const { teamId } = useParams();
  const { user, adminModeOpen } = useAuth();
  return <TeamImportsPage key={teamViewKey({ teamId, userId: user?.id, adminMode: adminModeOpen })} />;
}

function TeamImportsPage() {
  const { teamId } = useParams();
  const navigate = useNavigate();
  // Set by the page that sent the viewer here, such as Radio plans.
  const wanted = useSearchParams()[0].get('kind');
  const { user } = useAuth();
  const id = Number(teamId);
  const validId = Number.isSafeInteger(id) && id >= 1;
  const [team, setTeam] = useState<TeamDetail | null>(null);
  usePageName(team?.name);
  const [batches, setBatches] = useState<TeamImportSummary[] | null>(null);
  const [error, setError] = useState('');
  const [unavailable, setUnavailable] = useState(!validId);

  useEffect(() => {
    if (!validId) return undefined;
    let active = true;
    (async () => {
      try {
        const [teamResponse, list] = await Promise.all([teamApi.get(id), teamImportApi.list(id)]);
        if (!active) return;
        setTeam(teamResponse.data); setBatches(list.data); setError('');
      } catch (err) {
        if (!active) return;
        setTeam(null); setBatches(null);
        // A 404 covers a hidden team and a viewer who may not import.
        if (axios.isAxiosError(err) && err.response?.status === 404) setUnavailable(true);
        else setError(getErrorMessage(err, 'Could not load the imports.'));
      }
    })();
    return () => { active = false; };
  }, [id, validId]);

  const loading = !batches && !error && !unavailable;

  return (
    <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12 }}>
      <TeamTrail />
      <Stack spacing={2}>
      {unavailable && <Paper sx={{ p: { xs: 2, sm: 3 } }}><Typography variant="h5" component="h1" sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
        <BackArrow to={`/teams/${teamId}/roster`} label="Back to the roster" />Imports unavailable</Typography></Paper>}
      {error && <Alert severity="error">{error}</Alert>}
      {loading && <CircularProgress aria-label="Loading imports" />}
      {batches && team && <>
        {/* ========== PAGE HEADER ========== */}
        <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1, overflowWrap: 'anywhere' }}>
          {/* Back to the radio plans when that is where the viewer came from, or all they may import. */}
          {team.may_import_kinds?.includes('radio_plans') && (wanted === 'radio_plans' || team.may_import_kinds.length === 1)
            ? <BackArrow to={`/teams/${id}/radio-plans`} label="Back to the radio plans" />
            : team.may_import_kinds?.includes('members')
              ? <BackArrow to={`/teams/${id}/roster`} label="Back to the roster" />
              : <BackArrow to={`/teams/${id}/equipment`} label="Back to equipment" />}Imports
        </Typography>

        {/* ========== UPLOAD ========== */}
        {!team.archived && !!team.may_import_kinds?.length && <ImportUploadCard allowed={team.may_import_kinds} initial={wanted} teamId={id} onUploaded={(batchId) => navigate(`/teams/${id}/roster/import/${batchId}`)} />}
        {team.archived && <Alert severity="info">This team is archived, so it cannot import files.</Alert>}

        {/* ========== IMPORTS, NEWEST FIRST ========== */}
        {batches.length === 0 && <Typography sx={{
          color: "text.secondary"
        }}>No imports yet.</Typography>}
        {batches.length > 0 && <Stack spacing={1} component="ul" aria-label="Imports" sx={{ listStyle: 'none', p: 0, m: 0 }}>
          {batches.map((batch) => <Paper key={batch.id} component="li" variant="outlined" sx={{ p: 2, '&:nth-of-type(even)': { bgcolor: 'action.hover' } }}>
            <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, justifyContent: 'space-between', alignItems: 'flex-start' }}>
              <Box sx={{ minWidth: 0, flex: '1 1 260px' }}><ImportBatchFacts batch={batch} preferUtc={user?.prefer_utc} showFile to={`/teams/${id}/roster/import/${batch.id}`} /></Box>
              <Button component={RouterLink} to={`/teams/${id}/roster/import/${batch.id}`} variant="outlined" color="inherit" sx={{ minHeight: 44 }}
                aria-label={`${batch.status === 'draft' ? 'Continue' : 'Open'} ${batch.source_name}`}>
                {batch.status === 'draft' ? 'Continue' : 'Open'}
              </Button>
            </Box>
          </Paper>)}
        </Stack>}
      </>}
    </Stack></Container>
  );
}
