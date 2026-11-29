import { PlusIcon, TrashIcon } from './Icons';
import './EditableTable.css';

export interface TwoColumnRow {
  first: string;
  second: string;
}

interface EditableTableProps {
  firstColumnTitle: string;
  secondColumnTitle: string;
  firstPlaceholder?: string;
  secondPlaceholder?: string;
  rows: TwoColumnRow[];
  onChangeRows: (nextRows: TwoColumnRow[]) => void;
  canEditExisting?: boolean;
  canAddRows?: boolean;
  allowDeleteRows?: boolean;
  lockedRowCount?: number;
}

/**
 * Reusable 2-column editable table with automatic row appending and optional deletion.
 */
export function EditableTable({
  firstColumnTitle,
  secondColumnTitle,
  firstPlaceholder = 'Енгізіңіз...',
  secondPlaceholder = 'https://...',
  rows,
  onChangeRows,
  canEditExisting = true,
  canAddRows = true,
  allowDeleteRows = false,
  lockedRowCount = 0,
}: EditableTableProps) {
  const handleCellChange = (idx: number, field: 'first' | 'second', value: string) => {
    const next = rows.map((row, i) => (i === idx ? { ...row, [field]: value } : row));
    onChangeRows(next);
  };

  const handleAddRow = () => {
    onChangeRows([...rows, { first: '', second: '' }]);
  };

  const handleDeleteRow = (idx: number) => {
    onChangeRows(rows.filter((_, i) => i !== idx));
  };

  return (
    <div>
      <div className="editable-table-wrap">
        <table className="editable-table">
          <thead>
            <tr>
              <th>#</th>
              <th>{firstColumnTitle}</th>
              <th>{secondColumnTitle}</th>
              {allowDeleteRows && <th style={{ width: '42px' }} aria-label="Өшіру" />}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, idx) => {
              const isExistingLocked = !canEditExisting && idx < lockedRowCount;
              const firstDisabled = isExistingLocked && row.first !== '';
              const secondDisabled = !canEditExisting && idx < lockedRowCount;

              return (
                <tr key={idx}>
                  <td className="editable-table-index">{idx + 1}</td>
                  <td>
                    <input
                      type="text"
                      className="editable-table-cell-input"
                      value={row.first}
                      placeholder={firstPlaceholder}
                      disabled={firstDisabled || (!canEditExisting && !canAddRows)}
                      onChange={(e) => handleCellChange(idx, 'first', e.target.value)}
                    />
                  </td>
                  <td>
                    <input
                      type="text"
                      className="editable-table-cell-input"
                      value={row.second}
                      placeholder={secondPlaceholder}
                      disabled={secondDisabled || (!canEditExisting && !canAddRows)}
                      onChange={(e) => handleCellChange(idx, 'second', e.target.value)}
                    />
                  </td>
                  {allowDeleteRows && (
                    <td>
                      {canEditExisting && (
                        <button
                          type="button"
                          className="editable-table-del-btn"
                          onClick={() => handleDeleteRow(idx)}
                          title="Жолды өшіру"
                          aria-label="Жолды өшіру"
                        >
                          <TrashIcon width={15} height={15} />
                        </button>
                      )}
                    </td>
                  )}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {canAddRows && (
        <div className="editable-table-actions">
          <button type="button" className="cp-btn cp-btn--secondary" onClick={handleAddRow}>
            <PlusIcon width={15} height={15} />
            <span>Жол қосу</span>
          </button>
        </div>
      )}
    </div>
  );
}
