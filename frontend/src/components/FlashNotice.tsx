import React, { useEffect, useState } from 'react';
import { Snackbar } from '@mui/material';
import { FLASH_NOTICE_EVENT } from '../utils/flashNotice';

// ========== FLASH NOTICE ==========
// Shows the message from utils/flashNotice.ts::showFlashNotice, wherever the
// viewer has landed. Mounted once, above the routes.
const FlashNotice: React.FC = () => {
  const [message, setMessage] = useState('');

  useEffect(() => {
    const onNotice = (event: Event) => setMessage(String((event as CustomEvent).detail || ''));
    window.addEventListener(FLASH_NOTICE_EVENT, onNotice);
    return () => window.removeEventListener(FLASH_NOTICE_EVENT, onNotice);
  }, []);

  return (
    <Snackbar
      open={!!message}
      autoHideDuration={6000}
      onClose={() => setMessage('')}
      message={message}
      anchorOrigin={{ vertical: 'bottom', horizontal: 'center' }}
    />
  );
};

export default FlashNotice;
