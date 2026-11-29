import type { ReactNode } from 'react';
import './SurfaceCard.css';

interface SurfaceCardProps {
  children: ReactNode;
  accented?: boolean;
  className?: string;
}

/**
 * Clean, bordered surface card used as the core visual building block.
 */
export function SurfaceCard({
  children,
  accented = false,
  className = '',
}: SurfaceCardProps) {
  const classes = [
    'surface-card',
    accented ? 'surface-card--accented' : '',
    className,
  ]
    .filter(Boolean)
    .join(' ');

  return <section className={classes}>{children}</section>;
}
