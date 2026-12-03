import React from 'react';
import { Alert, Button } from '@mui/material';
import { Link as RouterLink } from 'react-router-dom';
import { looksLikeThrowawayName } from '../../utils/demoNet';

interface DemoNudgeProps {
  name: string;
  // Schedule form: switch this form's type to Demo
  onUseDemo?: () => void;
  // Net form: go to a new schedule form with Demo chosen
  to?: string;
}

// ========== DEMO NUDGE ==========
// Shown under the name field while the name looks like a test (starts with z,
// test, demo or dev). People try the app with throwaway nets named like that;
// a demo net deletes itself, so it stays out of history and statistics. The
// parent decides whether Demo is on offer (utils/demoNet.ts::demoOffered).
const DemoNudge: React.FC<DemoNudgeProps> = ({ name, onUseDemo, to }) => {
  if (!looksLikeThrowawayName(name)) return null;
  return (
    <Alert
      severity="info"
      sx={{ mt: 1 }}
      action={to ? (
        <Button color="inherit" size="small" component={RouterLink} to={to} sx={{ whiteSpace: 'nowrap' }}>
          Use Demo
        </Button>
      ) : (
        <Button color="inherit" size="small" onClick={onUseDemo} sx={{ whiteSpace: 'nowrap' }}>
          Use Demo
        </Button>
      )}
      data-testid="demo-nudge"
    >
      Trying things out? Use a demo net.
    </Alert>
  );
};

export default DemoNudge;
