import React, { useEffect } from 'react';
import { useAuth } from '../contexts/AuthContext';
import {
  QUEUE_SEND_EVENT, QUEUE_SENT_EVENT, sendSummary, sendWaiting, waitingCheckIns,
} from '../utils/checkInQueue';
import { showFlashNotice } from '../utils/flashNotice';

const RETRY_MS = 15000;
const LOCK = 'ectlogger-check-in-queue';
let sending = false;

// ========== CHECK-IN QUEUE SENDER ==========
// Sends the check-ins waiting on this device (utils/checkInQueue.ts), from
// whatever page is open, for every net. Mounted once, above the routes, and
// draws nothing. One window sends at a time where the browser has Web Locks;
// without them the server still logs each entry once.
const CheckInQueueSender: React.FC = () => {
  const { user } = useAuth();
  const userId = user?.id;

  useEffect(() => {
    if (userId == null) return;

    const round = async () => {
      const result = await sendWaiting(userId);
      if (result.sent.length) {
        const netIds = [...new Set(result.sent.map((entry) => entry.netId))];
        window.dispatchEvent(new CustomEvent(QUEUE_SENT_EVENT, { detail: { netIds } }));
      }
      const summary = sendSummary(result);
      if (summary) showFlashNotice(summary);
    };
    const send = async () => {
      if (sending || waitingCheckIns(userId).length === 0) return;
      sending = true;
      try {
        if (navigator.locks) await navigator.locks.request(LOCK, { ifAvailable: true }, (lock) => (lock ? round() : undefined));
        else await round();
      } catch (error) {
        console.error('Could not send the check-ins waiting on this device:', error);
      } finally {
        sending = false;
      }
    };

    send();
    const timer = setInterval(send, RETRY_MS);
    // 'netResync': the net's live connection is back (hooks/useNetWebSocket.ts)
    const signals = ['online', 'netResync', QUEUE_SEND_EVENT];
    signals.forEach((name) => window.addEventListener(name, send));
    return () => {
      clearInterval(timer);
      signals.forEach((name) => window.removeEventListener(name, send));
    };
  }, [userId]);

  return null;
};

export default CheckInQueueSender;
