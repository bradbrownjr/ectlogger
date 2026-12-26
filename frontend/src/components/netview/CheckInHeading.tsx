import React from 'react';
import { TableCell, TableSortLabel } from '@mui/material';
import { ListOrder } from '../../hooks/useCheckInListData';

// ========== A COLUMN HEADING THAT SORTS THE CHECK-IN LIST ==========
// Used by the desktop and the phone list. The arrow is drawn on the sorted
// column only, or its reserved space would widen every column. See
// checkInListSort.ts for the orders a heading goes through.
interface CheckInHeadingProps {
  field: string;
  listOrder: ListOrder;
  children: React.ReactNode;
}

const CheckInHeading: React.FC<CheckInHeadingProps> = ({ field, listOrder: { sort, onSort }, children }) => {
  const active = sort?.field === field;
  const direction = active && sort.mode === 'desc' ? 'desc' : 'asc';
  return (
    <TableCell sx={{ whiteSpace: 'nowrap' }} sortDirection={active ? direction : false}>
      <TableSortLabel
        active={active}
        direction={direction}
        hideSortIcon
        onClick={() => onSort(field)}
        sx={active ? { '&.Mui-active, &.Mui-active .MuiTableSortLabel-icon': { color: 'primary.main' } } : undefined}
      >
        {children}{active && sort.mode === 'suffix' && ' (suffix)'}
      </TableSortLabel>
    </TableCell>
  );
};

// The # heading. A row keeps its number from the net's order while the list
// is sorted another way, and a click here puts the list back in that order.
export const RowNumberHeading: React.FC<{ listOrder: ListOrder }> = ({ listOrder: { sort, onSort } }) => (
  <TableCell sx={{ whiteSpace: 'nowrap' }}>
    {sort ? (
      <TableSortLabel hideSortIcon title="Back to the net's order" onClick={() => onSort(null)} sx={{ color: 'primary.main' }}>#</TableSortLabel>
    ) : '#'}
  </TableCell>
);

export default CheckInHeading;
