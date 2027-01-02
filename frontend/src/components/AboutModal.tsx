import React, { useEffect, useState } from 'react';
import {
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  Button,
  Box,
  Typography,
  Divider,
  Link,
  Chip,
} from '@mui/material';
import OpenInNewIcon from '@mui/icons-material/OpenInNew';
import AppLogo from './AppLogo';
import AppWordmark from './AppWordmark';
import changelogData from '../changelog.json';
import creditsData from '../credits.json';
import { docsLink } from '../utils/docsLinks';
import { SUPPORT_PAGE } from '../utils/support';
import api, { supportApi } from '../services/api';

interface AboutModalProps {
  open: boolean;
  onClose: () => void;
}

const AboutModal: React.FC<AboutModalProps> = ({ open, onClose }) => {
  const version = changelogData.version;
  const honorableMentions = creditsData.honorable_mentions;

  // The Support page is linked only where the site takes donations. If this can't be read, there is no link.
  const [supportOpen, setSupportOpen] = useState(false);
  useEffect(() => {
    if (!open) return undefined;
    let active = true;
    supportApi.about().then(({ data }) => { if (active) setSupportOpen(data.open); }).catch(() => undefined);
    return () => { active = false; };
  }, [open]);

  // HamDB.org is credited while this site looks callsigns up there
  // (Admin > Security). If this can't be read, there is no credit line.
  const [usesHamDb, setUsesHamDb] = useState(false);
  useEffect(() => {
    if (!open) return;
    api.get('/settings/theme')
      .then((r) => setUsesHamDb(!!r.data?.hamdb_lookup_enabled))
      .catch(() => {});
  }, [open]);

  return (
    <Dialog open={open} onClose={onClose} maxWidth="xs" fullWidth>
      <DialogTitle sx={{ pb: 1 }}>About ECTLogger</DialogTitle>
      <DialogContent>
        <Box sx={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 2, py: 1 }}>
          <AppLogo size={72} />
          <Box sx={{ textAlign: 'center' }}>
            <Box sx={{ display: 'flex', justifyContent: 'center', mb: 0.5 }}><AppWordmark height={26} /></Box>
            <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>
              Modern Radio Net Logging
            </Typography>
            <Chip label={`v${version}`} size="small" sx={{ mt: 0.5 }} />
          </Box>

          <Typography
            variant="body2"
            sx={{
              color: "text.secondary",
              textAlign: "center"
            }}>
            ECTLogger is free, open-source net logging software for amateur radio operators and
            emergency communications teams. It will always remain free.
          </Typography>

          <Divider flexItem />

          <Box sx={{ width: '100%', display: 'flex', flexDirection: 'column', gap: 1 }}>
            <Link
              href="https://github.com/bradbrownjr/ectlogger"
              target="_blank"
              rel="noopener noreferrer"
              sx={{ display: 'flex', alignItems: 'center', gap: 0.5 }}
              underline="hover"
            >
              GitHub Repository
              <OpenInNewIcon sx={{ fontSize: 14 }} />
            </Link>
            <Link
              href={docsLink('https://ectlogger.us/docs/PRIVACY/')}
              target="_blank"
              rel="noopener noreferrer"
              sx={{ display: 'flex', alignItems: 'center', gap: 0.5 }}
              underline="hover"
            >
              Privacy Policy
              <OpenInNewIcon sx={{ fontSize: 14 }} />
            </Link>
            {supportOpen && (
              <Link
                href={SUPPORT_PAGE}
                target="_blank"
                rel="noopener noreferrer"
                sx={{ display: 'flex', alignItems: 'center', gap: 0.5 }}
                underline="hover"
              >
                Support ECTLogger
                <OpenInNewIcon sx={{ fontSize: 14 }} />
              </Link>
            )}
          </Box>

          {/* ========== HONORABLE MENTIONS ========== */}
          {honorableMentions.length > 0 && (
            <>
              <Divider flexItem />
              <Box sx={{ width: '100%' }}>
                <Typography
                  variant="caption"
                  sx={{
                    fontWeight: "bold",
                    color: "text.secondary",
                    display: "block",
                    mb: 0.75
                  }}>
                  Honorable Mentions
                </Typography>
                <Typography
                  variant="caption"
                  sx={{
                    color: "text.secondary",
                    display: "block",
                    mb: 1
                  }}>
                  Thank you for your invaluable feedback through feature requests and bug reports!
                </Typography>
                <Box sx={{ display: 'flex', flexDirection: 'column', gap: 0.5 }}>
                  {honorableMentions.map((person) => (
                    <Typography key={person.callsign} variant="caption" sx={{
                      color: "text.secondary"
                    }}>
                      {person.callsign} — {person.name}
                    </Typography>
                  ))}
                </Box>
              </Box>
            </>
          )}

          <Divider flexItem />

          <Typography
            variant="caption"
            sx={{
              color: "text.secondary",
              textAlign: "center"
            }}>
            Released under the{' '}
            <Link
              href="https://opensource.org/licenses/MIT"
              target="_blank"
              rel="noopener noreferrer"
              underline="hover"
            >
              MIT License
            </Link>
            {'. '}
            Color palettes from{' '}
            <Link
              href="https://github.com/Jam3/nice-color-palettes"
              target="_blank"
              rel="noopener noreferrer"
              underline="hover"
            >
              Jam3/nice-color-palettes
            </Link>
            {' '}(MIT, © Experience Monks).
            {usesHamDb && (
              <>
                {' '}Callsign data from{' '}
                <Link href="https://hamdb.org" target="_blank" rel="noopener noreferrer" underline="hover">
                  HamDB.org
                </Link>
                .
              </>
            )}
          </Typography>
        </Box>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Close</Button>
      </DialogActions>
    </Dialog>
  );
};

export default AboutModal;
