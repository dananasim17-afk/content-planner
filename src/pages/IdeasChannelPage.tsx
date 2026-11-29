import { PageHeader } from '../components/ui/PageHeader';
import { SurfaceCard } from '../components/ui/SurfaceCard';
import type { AppSettings } from '../types';
import { buildWhatsAppUrl } from './ServicePage';
import './ServicePage.css';

interface IdeasChannelPageProps {
  settings: AppSettings;
  onBack: () => void;
}

export function IdeasChannelPage({ settings, onBack }: IdeasChannelPageProps) {
  const price = '4,990 ₸';
  const whatsappUrl = buildWhatsAppUrl(settings.whatsapp_phone, 'Идеялар каналы', price);

  return (
    <div>
      <PageHeader title="Идеялар каналы" onBack={onBack} />

      <SurfaceCard accented className="service-card">
        <p className="service-description">
          Тақырыптары мен мақсаттарына қарай бөлінген 100-ден аса идея жинақталған.
          Өзіңе қажетті идеяны оңай тауып, контентіңе қолдана аласың.
        </p>

        <div className="service-footer">
          <div className="service-price-block">
            <span className="service-price-label">Бағасы</span>
            <span className="service-price-value">{price}</span>
          </div>

          <a
            href={whatsappUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="cp-btn cp-btn--primary"
          >
            Сатып алу
          </a>
        </div>
      </SurfaceCard>
    </div>
  );
}
