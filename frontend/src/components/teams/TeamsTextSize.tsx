import { GlobalStyles } from '@mui/material';
import { useLocation } from 'react-router-dom';

// The help text under a form field is 12px in MUI. The Teams pages use 14px, dialogs included, which is
// why this is a page-wide style: a dialog is drawn outside the page. See docs/DESIGN.md "Usability Rules".
export default function TeamsTextSize() {
  const { pathname } = useLocation();
  return pathname.startsWith('/teams') ? <GlobalStyles styles={{ '.MuiFormHelperText-root.MuiFormHelperText-root': { fontSize: '0.875rem' } }} /> : null;
}
