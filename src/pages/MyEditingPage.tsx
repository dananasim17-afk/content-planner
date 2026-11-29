import { PageHeader } from '../components/ui/PageHeader';
import { SurfaceCard } from '../components/ui/SurfaceCard';
import type { AppSettings } from '../types';
import { buildWhatsAppUrl } from './ServicePage';
import './ServicePage.css';

interface MyEditingPageProps {
  settings: AppSettings;
  onBack: () => void;
}

export function MyEditingPage({ settings, onBack }: MyEditingPageProps) {
  const price = '3,990 ₸';
  const whatsappUrl = buildWhatsAppUrl(settings.whatsapp_phone, 'Менің монтаж', price);

  return (
    <div>
      <PageHeader title="Менің монтаж" onBack={onBack} />

      <div className="service-sections">
        <SurfaceCard accented>
          <h2 className="service-subsection-title">Монтаж для новичков</h2>
          <p className="service-description">
            Видео монтажды жаңадан бастап жатқандарға арналған базалық бөлім. Мұнда
            артық кадрларды таза кесу, динамикалық ырғақ қою, түсінікті субтитр жазу,
            фондық музыканы теңестіру және видеоны сапалы форматта экспорттау
            қадам-қадаммен түсіндіріледі.
          </p>
        </SurfaceCard>

        <SurfaceCard accented>
          <h2 className="service-subsection-title">Монтаж сложный</h2>
          <p className="service-description">
            Жоғары деңгейдегі креативті Reels видеоларын жасауға арналған тереңдетілген
            бөлім. Күрделі өтулер (переходтар), кейфреймдермен анимация жасау, дыбыстық
            дизайн (SFX), түс коррекциясы және көрермен назарын соңына дейін ұстап
            тұратын визуалды тәсілдер қамтылған.
          </p>
        </SurfaceCard>
      </div>

      <SurfaceCard>
        <div className="service-footer" style={{ borderTop: 'none', paddingTop: 0 }}>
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
