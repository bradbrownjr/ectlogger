import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { BACKEND_ORIGIN } from '../services/api';
import { tagBoards, type Board, type Header, type Update, type Visit } from '../services/teamTagBoards';
import { applyUpdate, changesPicker, hasTimer } from '../utils/tagBoard';
import { getErrorMessage } from '../utils/apiErrors';

// Mounted for one board only. A header-only viewer never requests the people list.
export function useTagBoard(team: number, initial: Header) {
  const api = useMemo(() => tagBoards(team), [team]);
  const [view, setView] = useState<Header | Board>(initial);
  const [error, setError] = useState('');
  const [offline, setOffline] = useState(false);
  const connected = useRef(false);
  const pickerDirty = useRef(false);
  // Keep messages that arrive while an earlier REST snapshot is in flight.
  const pending = useRef<Update[] | null>(null);
  const request = useRef(0);
  const { id, actions: { see_people: people } } = view;
  // A roll call starting or ending changes every row, not only the header.
  const rollCall = useRef(view.roll_call_started_at);
  rollCall.current = view.roll_call_started_at;
  // At a meeting, tagging in or out changes what the viewer may do on every row.
  const attending = useRef(view.actions.tag_out_attendees);
  attending.current = view.actions.tag_out_attendees;
  const refresh = useCallback(async (background = true, checkHeader = false) => {
    const next = ++request.current;
    const updates: Update[] = [];
    pending.current = updates;
    try {
      const header = checkHeader ? (await api.header(id)).data : undefined;
      if (request.current !== next) return;
      const data = header && !header.actions.see_people ? header : (await api.read(id, background)).data;
      if (request.current === next) {
        pickerDirty.current = updates.some(item => item.type === 'member_tag_changed' && changesPicker(item.data));
        setView('tags' in data ? updates.reduce(applyUpdate, data as Board) : data);
        setError('');
      }
    } catch (err) {
      if (request.current === next) setError(getErrorMessage(err, 'Could not refresh the board.'));
    } finally {
      if (request.current === next) pending.current = null;
    }
  }, [api, id]);

  useEffect(() => {
    if (!people) {
      const timer = window.setInterval(() => void refresh(true, true), 30000);
      return () => {
        window.clearInterval(timer);
        request.current++;
      };
    }
    // A successful self tag or header poll can already have loaded the detail.
    if (initial.actions.see_people) void refresh(false);
    let stopped = false;
    let retry = 0;
    let attempts = 0;
    let socket: WebSocket;
    function connect() {
      const token = localStorage.getItem('token');
      if (!token) return;
      const url = new URL(`${BACKEND_ORIGIN}/api/ws/teams/tag-boards/${id}`, window.location.origin);
      url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:';
      url.searchParams.set('token', token);
      socket = new WebSocket(url);
      socket.onopen = () => {
        if (stopped) return;
        connected.current = true;
        if (attempts) void refresh();
        attempts = 0;
        setOffline(false);
      };
      socket.onmessage = event => {
        if (stopped) return;
        const message: Update = JSON.parse(event.data);
        if (message.type !== 'tag_board_changed' && message.type !== 'member_tag_changed') return;
        pending.current?.push(message);
        if (message.type === 'member_tag_changed' && changesPicker(message.data)) pickerDirty.current = true;
        const attended = message.type === 'member_tag_changed'
          && message.header.actions.tag_out_attendees !== attending.current;
        const called = message.type === 'tag_board_changed'
          && (message.data.roll_call_started_at ?? null) !== (rollCall.current ?? null);
        setView(current => 'tags' in current ? applyUpdate(current, message) : current);
        // Guest additions, keeper transfers and closing can replace pickers
        // or permissions on every row. A visit message carries its own row.
        if (attended) void refresh();
        if (message.type === 'tag_board_changed' &&
          (called || message.reload || message.data.closed_at || message.handover || message.data.actions.tag_others)) void refresh();
      };
      socket.onclose = () => {
        if (stopped) return;
        connected.current = false;
        setOffline(true);
        // A reconnect can be refused after a grant or participation ends.
        if (attempts) void refresh(true, true);
        retry = window.setTimeout(connect, Math.min(30000, 1000 * 2 ** attempts++));
      };
    }
    connect();
    return () => {
      connected.current = false;
      stopped = true;
      request.current++;
      window.clearTimeout(retry);
      socket?.close();
    };
  }, [id, initial, people, refresh]);

  // Someone becomes overdue with nobody touching the board, and the linked net
  // never tells the board about a check-in, so read it again each minute.
  const timed = 'tags' in view && hasTimer(view);
  useEffect(() => {
    if (!timed) return;
    const timer = window.setInterval(() => void refresh(), 60000);
    return () => window.clearInterval(timer);
  }, [timed, refresh]);

  // Use the write response even if the socket is temporarily unavailable.
  const saved = (result: Header | Visit) => {
    if ('state' in result) {
      if (changesPicker(result)) pickerDirty.current = true;
      if (!people || !connected.current) void refresh(false, true);
      else setView(current => 'tags' in current ? applyUpdate(current, {
        type: 'member_tag_changed', header: current, data: result,
      }) : current);
    } else {
      if (!result.actions.see_people) request.current++;
      setView(current => result.actions.see_people ? { ...current, ...result } : result);
      if (result.actions.see_people && !connected.current) void refresh(false);
    }
  };
  const guestAdded = () => {
    if (!connected.current) void refresh(false);
  };
  return { pickerDirty, guestAdded, view, error, offline: people && offline, refresh, saved };
}
