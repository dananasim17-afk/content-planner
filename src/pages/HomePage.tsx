import type { AppRoute } from '../types';
import {
  BulbIcon,
  CalendarIcon,
  CompassIcon,
  FilmIcon,
  LayersIcon,
  ScissorsIcon,
  ScriptIcon,
  SparkIcon,
  StoriesIcon,
} from '../components/ui/Icons';
import './HomePage.css';

interface HomePageProps {
  onNavigate: (route: AppRoute) => void;
}

const CORE_CARDS: { title: string; route: AppRoute; Icon: typeof CalendarIcon }[] = [
  { title: 'Контент-план', route: { name: 'content-plan' }, Icon: CalendarIcon },
  { title: 'Рилс', route: { name: 'reels' }, Icon: FilmIcon },
  { title: 'Сторис', route: { name: 'stories' }, Icon: StoriesIcon },
];

const SERVICE_AND_PRODUCT_CARDS: {
  title: string;
  price?: string;
  variant?: 'service' | 'channel';
  route: AppRoute;
  Icon: typeof ScriptIcon;
}[] = [
  {
    title: 'Рилс сценарий',
    price: '5 000 тг',
    variant: 'service',
    route: { name: 'service', serviceId: 'reels-script' },
    Icon: ScriptIcon,
  },
  {
    title: 'Монтаж',
    price: '5 000 тг',
    variant: 'service',
    route: { name: 'service', serviceId: 'editing' },
    Icon: ScissorsIcon,
  },
  {
    title: 'Контент-стратегия',
    price: '30 000 тг',
    variant: 'service',
    route: { name: 'service', serviceId: 'strategy' },
    Icon: CompassIcon,
  },
  {
    title: 'Рилс 30',
    price: '200 000 тг',
    variant: 'service',
    route: { name: 'service', serviceId: 'reels-30' },
    Icon: LayersIcon,
  },
  {
    title: 'Рилс под ключ',
    price: '300 000 тг',
    variant: 'service',
    route: { name: 'service', serviceId: 'reels-turnkey' },
    Icon: SparkIcon,
  },
  {
    title: 'Монтаж каналы',
    price: '3,990 ₸',
    variant: 'channel',
    route: { name: 'my-editing' },
    Icon: FilmIcon,
  },
  {
    title: 'Идеялар каналы',
    price: '4,990 ₸',
    variant: 'channel',
    route: { name: 'ideas-channel' },
    Icon: BulbIcon,
  },
];

export function HomePage({ onNavigate }: HomePageProps) {
  return (
    <div className="home-stack">
      <section className="home-banner" aria-label="Мотивациялық баннер">
        <h1 className="home-banner-phrase">Аз-аздан, үздіксіз әрекет ет</h1>
      </section>

      <section className="home-grid-3" aria-label="Негізгі бөлімдер">
        {CORE_CARDS.map(({ title, route, Icon }) => (
          <button
            key={title}
            type="button"
            className="home-card home-card--primary"
            onClick={() => onNavigate(route)}
          >
            <span className="home-card-icon" aria-hidden="true">
              <Icon />
            </span>
            <span className="home-card-body">
              <span className="home-card-title">{title}</span>
            </span>
          </button>
        ))}
      </section>

      <section className="home-grid-services" aria-label="Қызметтер мен өнімдер">
        {SERVICE_AND_PRODUCT_CARDS.map(({ title, price, variant, route, Icon }) => (
          <button
            key={title}
            type="button"
            className={`home-card ${variant ? `home-card--${variant}` : ''}`}
            onClick={() => onNavigate(route)}
          >
            <span className="home-card-icon" aria-hidden="true">
              <Icon />
            </span>
            <span className="home-card-body">
              <span className="home-card-title">{title}</span>
              {price && <span className="home-card-price">{price}</span>}
            </span>
          </button>
        ))}
      </section>
    </div>
  );
}
