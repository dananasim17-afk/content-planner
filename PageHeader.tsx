import { ArrowLeftIcon } from './Icons';
import './PageHeader.css';

export type SaveState = 'idle' | 'saving' | 'saved' | 'error';

interface PageHeaderProps {
  title: string;
  onBack?: () => void;
  saveState?: SaveState;
}

export function PageHeader({ title, onBack, saveState = 'idle' }: PageHeaderProps) {
  return (
    <div className="page-header">
      <div className="page-header-left">
        {onBack && (
          <button type="button" className="page-back-btn" onClick={onBack}>
            <ArrowLeftIcon width={16} height={16} />
            <span>Артқа</span>
          </button>
        )}
        <h1 className="page-title">{title}</h1>
      </div>

      {saveState === 'saving' && (
        <span className="cp-status-pill cp-status-pill--saving">Сақталуда...</span>
      )}
      {saveState === 'saved' && (
        <span className="cp-status-pill cp-status-pill--saved">Автоматты сақталды</span>
      )}
      {saveState === 'error' && (
        <span className="cp-status-pill" style={{ color: '#991b1b', borderColor: '#fecaca', backgroundColor: '#fef2f2' }}>
          Сақтау қатесі
        </span>
      )}
    </div>
  );
}
