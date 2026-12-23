import { BACKEND_ORIGIN } from '../services/api';

/** A Teams live connection that reconnects by itself, waiting longer each time up to 30 s.
 * opened: read again, on the first connection too. A change saved between the caller's first read and this moment
 * was sent to nobody here. dropped's retried is true once an attempt has failed as well. Returns its close. */
export function openTeamSocket(path: string, { opened, received, dropped }: {
  opened: () => void;
  received: (event: MessageEvent) => void;
  dropped: (retried: boolean) => void;
}) {
  let stopped = false;
  let retry = 0;
  let attempts = 0;
  let socket: WebSocket | undefined;
  function connect() {
    const token = localStorage.getItem('token');
    if (!token) return;
    const url = new URL(`${BACKEND_ORIGIN}/api/ws/teams/${path}`, window.location.origin);
    url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:';
    url.searchParams.set('token', token);
    socket = new WebSocket(url);
    socket.onopen = () => {
      if (stopped) return;
      opened();
      attempts = 0;
    };
    socket.onmessage = event => { if (!stopped) received(event); };
    socket.onclose = () => {
      if (stopped) return;
      dropped(attempts > 0);
      retry = window.setTimeout(connect, Math.min(30000, 1000 * 2 ** attempts++));
    };
  }
  connect();
  return () => {
    stopped = true;
    window.clearTimeout(retry);
    socket?.close();
  };
}
