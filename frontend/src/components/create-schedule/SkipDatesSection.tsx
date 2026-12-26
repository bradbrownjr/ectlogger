import React, { useEffect, useState } from 'react';
import {
  Alert,
  Box,
  Button,
  CircularProgress,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  FormControl,
  IconButton,
  InputLabel,
  MenuItem,
  Paper,
  Select,
  TextField,
  Tooltip,
  Typography,
} from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import ContentCopyIcon from '@mui/icons-material/ContentCopy';
import DeleteIcon from '@mui/icons-material/Delete';
import EditIcon from '@mui/icons-material/Edit';
import { skipDatesApi, templateApi } from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';
import {
  daysInMonth,
  describeSkipRule,
  emptySkipDate,
  isRecurringScheduleType,
  MONTH_NAMES,
  nextSkipLine,
  NTH_OPTIONS,
  RULE_OPTIONS,
  SkipDate,
  SkipDateInput,
  skipDatePayload,
  skipDateProblem,
  SkipRuleKind,
  todayIso,
  WEEKDAY_NAMES,
} from '../../utils/skipDates';

// ========== SKIP DATES (schedule editor, Schedule tab) ==========
// The dates a recurring schedule doesn't meet. Shown only when editing a
// saved schedule: each add, edit, delete or copy is saved as it is made, so
// a schedule that doesn't exist yet has nowhere to save them. The rule
// math is the server's (services/skip_dates.py); the wording is
// utils/skipDates.ts.

interface ScheduleOption {
  id: number;
  name: string;
}

const SkipDatesSection: React.FC<{ templateId: number }> = ({ templateId }) => {
  const [skipDates, setSkipDates] = useState<SkipDate[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Add/edit dialog: editingId null = adding
  const [formOpen, setFormOpen] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [form, setForm] = useState<SkipDateInput>(emptySkipDate());
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  // Copy dialog
  const [copyOpen, setCopyOpen] = useState(false);
  const [copyOptions, setCopyOptions] = useState<ScheduleOption[]>([]);
  const [copyFrom, setCopyFrom] = useState<number | ''>('');

  const load = async () => {
    try {
      const res = await skipDatesApi.list(templateId);
      setSkipDates(res.data.skip_dates);
      setError(null);
    } catch (err) {
      setError(getErrorMessage(err, 'Could not load skip dates'));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [templateId]);

  const today = todayIso();

  const openAdd = () => {
    setEditingId(null);
    setForm(emptySkipDate());
    setFormError(null);
    setFormOpen(true);
  };

  const openEdit = (rule: SkipDate) => {
    setEditingId(rule.id);
    // A rule's unused fields come back null; keep the blank form's values for
    // them so switching "Repeats" in the dialog starts from something valid.
    const filled = Object.fromEntries(Object.entries(rule).filter(([, value]) => value != null));
    setForm({ ...emptySkipDate(), ...filled } as SkipDateInput);
    setFormError(null);
    setFormOpen(true);
  };

  const save = async () => {
    const problem = skipDateProblem(form);
    if (problem) {
      setFormError(problem);
      return;
    }
    setSaving(true);
    try {
      const payload = skipDatePayload(form);
      const res = editingId == null
        ? await skipDatesApi.add(templateId, payload)
        : await skipDatesApi.update(templateId, editingId, payload);
      setSkipDates(res.data.skip_dates);
      setNotice(null);
      setFormOpen(false);
    } catch (err) {
      setFormError(getErrorMessage(err, 'Could not save the skip date'));
    } finally {
      setSaving(false);
    }
  };

  const remove = async (rule: SkipDate) => {
    if (!confirm(`Delete the skip date "${rule.label}"?`)) return;
    try {
      const res = await skipDatesApi.remove(templateId, rule.id);
      setSkipDates(res.data.skip_dates);
      setNotice(null);
    } catch (err) {
      setError(getErrorMessage(err, 'Could not delete the skip date'));
    }
  };

  const openCopy = async () => {
    setCopyFrom('');
    setCopyOpen(true);
    try {
      const res = await templateApi.list();
      setCopyOptions(
        res.data
          .filter((t: any) => t.id !== templateId && t.can_manage && isRecurringScheduleType(t.schedule_type))
          .map((t: any) => ({ id: t.id, name: t.name })),
      );
    } catch (err) {
      setError(getErrorMessage(err, 'Could not load your schedules'));
      setCopyOpen(false);
    }
  };

  const copy = async () => {
    if (copyFrom === '') return;
    setSaving(true);
    try {
      const before = skipDates.length;
      const res = await skipDatesApi.copyFrom(templateId, copyFrom);
      const added = res.data.skip_dates.length - before;
      setSkipDates(res.data.skip_dates);
      setNotice(added > 0 ? `Copied ${added} skip date${added === 1 ? '' : 's'}.` : 'No new skip dates to copy.');
      setCopyOpen(false);
    } catch (err) {
      setError(getErrorMessage(err, 'Could not copy the skip dates'));
      setCopyOpen(false);
    } finally {
      setSaving(false);
    }
  };

  const setRule = (rule: SkipRuleKind) => {
    // Keep the day valid for the month when switching to a rule that uses it.
    const max = daysInMonth(form.month || 1, rule === 'yearly');
    setForm({ ...form, rule, day: Math.min(form.day || 1, max) });
  };
  const setMonth = (month: number) => {
    const max = daysInMonth(month, form.rule === 'yearly');
    setForm({ ...form, month, day: Math.min(form.day || 1, max) });
  };

  const usesMonth = form.rule !== 'date';
  const usesDay = form.rule === 'yearly' || form.rule === 'weekday_before';
  const usesWeekday = form.rule === 'nth_weekday' || form.rule === 'weekday_before';
  const dayCount = daysInMonth(form.month || 1, form.rule === 'yearly');

  return (
    <Box sx={{ mt: 3 }}>
      <Typography variant="subtitle1" sx={{ fontWeight: 500 }}>Skip dates</Typography>
      <Typography
        variant="caption"
        sx={{
          color: "text.secondary",
          display: "block",
          mb: 1.5
        }}>
        Dates this net doesn't meet, such as holidays. On a skipped date no net is created and no
        reminders go out. Staff &gt; Rotation sets what it does to the NCS rotation. Changes here are
        saved right away.
      </Typography>

      {error && <Alert severity="error" sx={{ mb: 1.5 }} onClose={() => setError(null)}>{error}</Alert>}
      {notice && <Alert severity="info" sx={{ mb: 1.5 }} onClose={() => setNotice(null)}>{notice}</Alert>}

      {/* ========== SKIP DATE LIST ========== */}
      {loading ? (
        <CircularProgress size={24} />
      ) : skipDates.length === 0 ? (
        <Typography
          variant="body2"
          sx={{
            color: "text.secondary",
            mb: 1.5
          }}>No skip dates.</Typography>
      ) : (
        <Box sx={{ display: 'flex', flexDirection: 'column', gap: 1, mb: 1.5 }}>
          {skipDates.map((rule) => (
            <Paper key={rule.id} variant="outlined" sx={{ display: 'flex', alignItems: 'center', gap: 1, p: 1, pl: 1.5 }}>
              <Box sx={{ flex: 1, minWidth: 0 }}>
                <Typography variant="body2" sx={{ fontWeight: 500, wordBreak: 'break-word' }}>{rule.label}</Typography>
                <Typography variant="body2" sx={{
                  color: "text.secondary"
                }}>{describeSkipRule(rule)}</Typography>
                <Typography variant="caption" sx={{
                  color: "text.secondary"
                }}>{nextSkipLine(rule, today)}</Typography>
              </Box>
              <Tooltip title="Edit">
                <IconButton onClick={() => openEdit(rule)} aria-label={`Edit ${rule.label}`}>
                  <EditIcon />
                </IconButton>
              </Tooltip>
              <Tooltip title="Delete">
                <IconButton color="error" onClick={() => void remove(rule)} aria-label={`Delete ${rule.label}`}>
                  <DeleteIcon />
                </IconButton>
              </Tooltip>
            </Paper>
          ))}
        </Box>
      )}

      <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1 }}>
        <Button variant="outlined" startIcon={<ContentCopyIcon />} onClick={() => void openCopy()}>
          Copy from another schedule
        </Button>
        <Button variant="contained" startIcon={<AddIcon />} onClick={openAdd}>
          Add skip date
        </Button>
      </Box>

      {/* ========== ADD / EDIT DIALOG ========== */}
      <Dialog open={formOpen} onClose={() => !saving && setFormOpen(false)} maxWidth="xs" fullWidth>
        <DialogTitle>{editingId == null ? 'Add skip date' : 'Edit skip date'}</DialogTitle>
        <DialogContent>
          <TextField
            label="Name"
            value={form.label}
            onChange={(e) => setForm({ ...form, label: e.target.value })}
            placeholder="Memorial Day"
            fullWidth
            margin="normal"
            slotProps={{
              htmlInput: { maxLength: 100 }
            }}
          />
          <FormControl fullWidth margin="normal">
            <InputLabel>Repeats</InputLabel>
            <Select value={form.rule} label="Repeats" onChange={(e) => setRule(e.target.value as SkipRuleKind)}>
              {RULE_OPTIONS.map((o) => <MenuItem key={o.value} value={o.value}>{o.label}</MenuItem>)}
            </Select>
          </FormControl>

          {/* One date */}
          {form.rule === 'date' && (
            <TextField
              type="date"
              label="Date"
              value={form.on_date || ''}
              onChange={(e) => setForm({ ...form, on_date: e.target.value || null })}
              fullWidth
              margin="normal"
              slotProps={{
                inputLabel: { shrink: true }
              }}
            />
          )}

          {/* Which week (nth weekday only) and the weekday */}
          {form.rule === 'nth_weekday' && (
            <FormControl fullWidth margin="normal">
              <InputLabel>Week</InputLabel>
              <Select value={form.nth ?? 1} label="Week" onChange={(e) => setForm({ ...form, nth: Number(e.target.value) })}>
                {NTH_OPTIONS.map((o) => <MenuItem key={o.value} value={o.value}>{o.label}</MenuItem>)}
              </Select>
            </FormControl>
          )}
          {usesWeekday && (
            <FormControl fullWidth margin="normal">
              <InputLabel>Day of week</InputLabel>
              <Select value={form.weekday ?? 0} label="Day of week" onChange={(e) => setForm({ ...form, weekday: Number(e.target.value) })}>
                {WEEKDAY_NAMES.map((name, i) => <MenuItem key={name} value={i}>{name}</MenuItem>)}
              </Select>
            </FormControl>
          )}

          {/* Month and day */}
          {usesMonth && (
            <Box sx={{ display: 'flex', gap: 2 }}>
              <FormControl fullWidth margin="normal">
                <InputLabel>{form.rule === 'weekday_before' ? 'On or before' : 'Month'}</InputLabel>
                <Select
                  value={form.month ?? 1}
                  label={form.rule === 'weekday_before' ? 'On or before' : 'Month'}
                  onChange={(e) => setMonth(Number(e.target.value))}
                >
                  {MONTH_NAMES.map((name, i) => <MenuItem key={name} value={i + 1}>{name}</MenuItem>)}
                </Select>
              </FormControl>
              {usesDay && (
                <FormControl margin="normal" sx={{ minWidth: 90 }}>
                  <InputLabel>Day</InputLabel>
                  <Select value={form.day ?? 1} label="Day" onChange={(e) => setForm({ ...form, day: Number(e.target.value) })}>
                    {Array.from({ length: dayCount }, (_, i) => i + 1).map((d) => <MenuItem key={d} value={d}>{d}</MenuItem>)}
                  </Select>
                </FormControl>
              )}
            </Box>
          )}

          {/* The rule as it will read in the list */}
          {!skipDateProblem({ ...form, label: form.label || 'x' }) && (
            <Typography
              variant="body2"
              sx={{
                color: "text.secondary",
                mt: 1
              }}>
              {describeSkipRule(form)}
            </Typography>
          )}
          {formError && <Alert severity="error" sx={{ mt: 2 }}>{formError}</Alert>}
        </DialogContent>
        <DialogActions sx={{ flexWrap: 'wrap' }}>
          <Button variant="outlined" color="inherit" onClick={() => setFormOpen(false)} disabled={saving}>Cancel</Button>
          <Button
            variant="contained"
            color="primary"
            onClick={() => void save()}
            disabled={saving}
            startIcon={saving ? <CircularProgress size={20} /> : undefined}
          >
            Save
          </Button>
        </DialogActions>
      </Dialog>

      {/* ========== COPY DIALOG ========== */}
      <Dialog open={copyOpen} onClose={() => !saving && setCopyOpen(false)} maxWidth="xs" fullWidth>
        <DialogTitle>Copy skip dates</DialogTitle>
        <DialogContent>
          {copyOptions.length === 0 ? (
            <Typography
              variant="body2"
              sx={{
                color: "text.secondary",
                mt: 1
              }}>
              You have no other repeating schedule to copy from.
            </Typography>
          ) : (
            <FormControl fullWidth margin="normal">
              <InputLabel>From schedule</InputLabel>
              <Select value={copyFrom} label="From schedule" onChange={(e) => setCopyFrom(Number(e.target.value))}>
                {copyOptions.map((o) => <MenuItem key={o.id} value={o.id}>{o.name}</MenuItem>)}
              </Select>
            </FormControl>
          )}
          <Typography
            variant="caption"
            sx={{
              color: "text.secondary",
              display: "block",
              mt: 1
            }}>
            Dates this schedule already has are left out.
          </Typography>
        </DialogContent>
        <DialogActions sx={{ flexWrap: 'wrap' }}>
          <Button variant="outlined" color="inherit" onClick={() => setCopyOpen(false)} disabled={saving}>Cancel</Button>
          <Button
            variant="contained"
            color="primary"
            onClick={() => void copy()}
            disabled={saving || copyFrom === ''}
            startIcon={saving ? <CircularProgress size={20} /> : undefined}
          >
            Copy
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
};

export default SkipDatesSection;
