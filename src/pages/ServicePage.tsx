import { PageHeader } from '../components/ui/PageHeader';
import { SurfaceCard } from '../components/ui/SurfaceCard';
import type { AppSettings } from '../types';
import './ServicePage.css';

export type ServiceId = 'reels-script' | 'editing' | 'strategy' | 'reels-30' | 'reels-turnkey';

const REELS_TURNKEY_WHATSAPP_URL =
  'https://wa.me/87079750160?text=%D2%9A%D0%B0%D0%B9%D1%8B%D1%80%D0%BB%D1%8B%20%D0%BA%D2%AF%D0%BD!%20%D0%9C%D0%B5%D0%BD%20%D1%81%D1%96%D0%B7%D0%B4%D0%B5%D0%BD%20%D0%9A%D0%BE%D0%BD%D1%82%D0%B5%D0%BD%D1%82%20%D0%B1%D0%BE%D0%B%D0%BD%D1%88%D0%B0%20%D0%BA%D0%BE%D0%BD%D1%83%D0%BB%D1%8C%D1%82%D0%B0%D1%86%D0%B8%D1%8F%20%D0%B0%D0%BB%D0%B0%D0%B9%D1%8B%D0%BD%20%D0%B4%D0%B5%D0%B3%D0%B5%D0%BD%20%D0%B5%D0%B4%D1%96%D0%BC.';

interface ServiceConfig {
  title: string;
  description?: string;
  includesTitle?: string;
  includes?: string[];
  fixedPrice: string;
  customWhatsappUrl?: string;
}

const SERVICE_CONFIGS: Record<ServiceId, ServiceConfig> = {
  'reels-script': {
    title: 'Рилс сценарий',
    description:
      'Клиенттерді тартуға және сатылым жасауға бағытталған бір сараптамалық Reels сценарийін жазу.',
    includesTitle: 'Құрамына кіреді:',
    includes: ['Ілмек (Hook)', 'Негізгі бөлім', 'Әрекетке шақыру (CTA)'],
    fixedPrice: '5,000 ₸',
  },
  editing: {
    title: 'Монтаж',
    description: 'Бір Reels видеосын толық монтаж жасау.',
    fixedPrice: '5,000 ₸',
  },
  strategy: {
    title: 'Контент-стратегия',
    description:
      'Нишаны талдау, мақсатты аудиторияны зерттеу, сарапшының тұлғасы мен өнімін ашу (распаковка), дайын тақырыптар мен ұзақ мерзімді контент-жоспары бар контент-стратегия құру.',
    fixedPrice: '30,000 ₸',
  },
  'reels-30': {
    title: 'Рилс 30',
    includesTitle: 'Құрамына кіреді:',
    includes: [
      'Нишаны талдау',
      'Бәсекелестерді талдау',
      'Өнімді талдау',
      'Сарапшыны ашу (распаковка)',
      'Контент-стратегия',
      '30 Reels сценарийі',
      'Сатылым воронкасы',
    ],
    fixedPrice: '200,000 ₸',
  },
  'reels-turnkey': {
    title: 'Рилс под ключ',
    description: '«Рилс 30» пакетіндегі барлық қызметтер кіреді, сонымен қатар:',
    includes: [
      'Нишаны талдау',
      'Бәсекелестерді талдау',
      'Өнімді талдау',
      'Сарапшыны ашу (распаковка)',
      'Контент-стратегия',
      '30 Reels сценарийі',
      'Сатылым воронкасы',
      'Reels түсірілімі',
      'Видео монтаж',
    ],
    fixedPrice: '300 000 тг',
    customWhatsappUrl: REELS_TURNKEY_WHATSAPP_URL,
  },
};

export function buildWhatsAppUrl(phone: string, serviceTitle: string, price?: string): string {
  const digits = phone.replace(/[^\d]/g, '');
  const text = price
    ? `Сәлеметсіз бе! «${serviceTitle}» (${price}) қызметін сатып алғым келеді.`
    : `Сәлеметсіз бе! «${serviceTitle}» қызметі бойынша кеңес алып, сатып алғым келеді.`;
  const encoded = encodeURIComponent(text);
  return digits
    ? `https://wa.me/${digits}?text=${encoded}`
    : `https://api.whatsapp.com/send?text=${encoded}`;
}

interface ServicePageProps {
  serviceId: ServiceId;
  settings: AppSettings;
  onBack: () => void;
}

export function ServicePage({
  serviceId,
  settings,
  onBack,
}: ServicePageProps) {
  const config = SERVICE_CONFIGS[serviceId];
  const whatsappUrl =
    config.customWhatsappUrl ??
    buildWhatsAppUrl(settings.whatsapp_phone, config.title, config.fixedPrice);

  return (
    <div>
      <PageHeader title={config.title} onBack={onBack} />

      <SurfaceCard accented className="service-card">
        {config.description && <p className="service-description">{config.description}</p>}

        {config.includes && config.includes.length > 0 && (
          <div>
            {config.includesTitle && (
              <p className="service-includes-title">{config.includesTitle}</p>
            )}
            <ul className="service-includes-list">
              {config.includes.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </div>
        )}

        <div className="service-footer">
          <div className="service-price-block">
            <span className="service-price-label">Құны</span>
            <span className="service-price-value">{config.fixedPrice}</span>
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
