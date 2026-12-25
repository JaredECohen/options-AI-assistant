// OptionsCoach shell: runtime config -> auth gate -> tabbed tools (P8).
// Tabs follow the WAI-ARIA tabs pattern (arrow keys move between tabs).
import { useEffect, useRef, useState } from 'react';
import { AuthGate, useRuntimeConfig } from './auth.jsx';
import Analytics from './components/Analytics.jsx';
import Backtests from './components/Backtests.jsx';
import Builder from './components/Builder.jsx';
import ChainViewer from './components/ChainViewer.jsx';
import Coach from './components/Coach.jsx';
import Compare from './components/Compare.jsx';
import Screener from './components/Screener.jsx';
import StrategyFinder from './components/StrategyFinder.jsx';
import { DataStatus, ErrorNote } from './components/common.jsx';
import './index.css';

const TABS = [
  ['coach', 'Coach'],
  ['finder', 'Find a strategy'],
  ['chain', 'Chains'],
  ['builder', 'Builder & payoff'],
  ['compare', 'Compare'],
  ['analytics', 'Analytics'],
  ['screener', 'Screener'],
  ['backtests', 'Backtests'],
];

const TAB_IDS = new Set(TABS.map(([id]) => id));

export function pathForTab(id) {
  return id === 'coach' ? '/' : `/${id}`;
}

export function tabFromPath(pathname) {
  const path = (pathname || '/').replace(/\/+$/, '') || '/';
  if (path === '/' || path === '/coach' || path === '/index.html') return 'coach';
  const id = path.replace(/^\//, '');
  return TAB_IDS.has(id) ? id : 'coach';
}

const TAB_TITLES = {
  coach: 'Options Coach · MarketMosaic',
  finder: 'Find an options strategy · Options Coach',
  chain: 'Options chains · Options Coach',
  builder: 'Builder and payoff · Options Coach',
  compare: 'Compare implied volatility · Options Coach',
  analytics: 'Volatility analytics · Options Coach',
  screener: 'Options screener · Options Coach',
  backtests: 'Options backtests · Options Coach',
};

const TAB_DESCRIPTIONS = {
  coach: 'Options Coach: options strategies explained, priced from live chains, and backtested. Education only; not investment advice.',
  finder: 'Describe a market view and get defined-risk options strategy candidates with payoff, breakevens, and fit notes. Education only; not investment advice.',
  chain: 'Browse listed options chains with quotes, implied volatility, and liquidity. Education only; not investment advice.',
  builder: 'Build a multi-leg options position and see expiration payoff, max loss, and breakevens. Education only; not investment advice.',
  compare: 'Compare 30-day at-the-money implied volatility across tickers. Education only; not investment advice.',
  analytics: 'Review implied volatility, historical volatility, IV rank, skew, and term structure. Education only; not investment advice.',
  screener: 'Screen option contracts by IV rank, IV versus HV, skew, and liquidity. Education only; not investment advice.',
  backtests: 'Backtest options strategies on historical end-of-day data. Education only; not investment advice.',
};

export function canonicalOrigin() {
  const href = document.querySelector('link[rel="canonical"]')?.getAttribute('href');
  if (href) {
    try {
      return new URL(href, window.location.origin).origin;
    } catch {
      // Fall through to the page origin when the server tag is not a usable URL.
    }
  }
  return window.location.origin;
}

function canonicalHref(tab) {
  const origin = canonicalOrigin();
  const path = pathForTab(tab);
  return path === '/' ? `${origin}/` : `${origin}${path}`;
}

function upsertHeadTag(selector, create) {
  let el = document.head.querySelector(selector);
  if (!el) {
    el = create();
    document.head.appendChild(el);
  }
  return el;
}

export function applyTabMetadata(tab) {
  const id = TAB_TITLES[tab] ? tab : 'coach';
  document.title = TAB_TITLES[id];
  const canonical = upsertHeadTag('link[rel="canonical"]', () => {
    const link = document.createElement('link');
    link.setAttribute('rel', 'canonical');
    return link;
  });
  canonical.setAttribute('href', canonicalHref(id));
  const description = upsertHeadTag('meta[name="description"]', () => {
    const meta = document.createElement('meta');
    meta.setAttribute('name', 'description');
    return meta;
  });
  description.setAttribute('content', TAB_DESCRIPTIONS[id]);
}

export function Shell({ config, signOut }) {
  const [tab, setTab] = useState(() => tabFromPath(window.location.pathname));
  const [seed, setSeed] = useState(null);
  const [position, setPosition] = useState(null); // a whole structure for the builder
  const [incoming, setIncoming] = useState(null); // a backtest request
  const [focus, setFocus] = useState(null); // a chain to open
  const openFromFinder = (kind, c) => {
    const nonce = Date.now();
    if (kind === 'builder') { setPosition({ ...c.links.builder, label: c.name, nonce }); selectTab('builder'); }
    if (kind === 'backtest') { setIncoming({ request: c.links.backtest, label: c.name, nonce }); selectTab('backtests'); }
    if (kind === 'chain') {
      setFocus({ ...c.links.chain, strikes: c.legs.filter((l) => l.strike).map((l) => l.strike), label: c.name, nonce });
      selectTab('chain');
    }
    window.scrollTo?.({ top: 0, behavior: 'smooth' });
  };
  const refs = useRef({});
  const selectTab = (id) => {
    setTab(id);
    applyTabMetadata(id);
    const nextPath = pathForTab(id);
    if (window.location.pathname !== nextPath) window.history.pushState({ tab: id }, '', nextPath);
  };
  useEffect(() => {
    applyTabMetadata(tab);
  }, [tab]);
  useEffect(() => {
    const onPop = () => setTab(tabFromPath(window.location.pathname));
    window.addEventListener('popstate', onPop);
    return () => window.removeEventListener('popstate', onPop);
  }, []);
  const onKey = (e, i) => {
    const dir = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0;
    if (!dir) return;
    const next = TABS[(i + dir + TABS.length) % TABS.length][0];
    selectTab(next);
    refs.current[next]?.focus();
  };
  return (
    <div>
      <header className="app-header">
        <div className="header-content">
          <div className="brand">
            <span className="brand-mark" aria-hidden="true">
              <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2"
                   strokeLinecap="round" strokeLinejoin="round"><path d="M3 17l5-5 4 4 8-9" /><path d="M14 7h6v6" /></svg>
            </span>
            <div>
              <h1>Options Coach</h1>
              <p className="brand-kicker">by MarketMosaic</p>
            </div>
          </div>
          <div className="header-actions">
            <DataStatus status={config.market_data.data_status} label={config.market_data.label} provider={config.market_data.provider} />
            {config.llm.labelled_demo ? <span className="status status-danger">Demo answers (no AI model)</span> : null}
            {signOut ? <button type="button" className="secondary inline-button" onClick={signOut}>Sign out</button> : null}
          </div>
        </div>
        <nav role="tablist" aria-label="Tools" className="tabs">
          {TABS.map(([id, label], i) => (
            <button key={id} role="tab" id={`tab-${id}`} aria-selected={tab === id} aria-controls={`panel-${id}`}
                    tabIndex={tab === id ? 0 : -1} ref={(el) => { refs.current[id] = el; }}
                    className={tab === id ? 'tab active' : 'tab'} onClick={() => selectTab(id)} onKeyDown={(e) => onKey(e, i)}>
              {label}
            </button>
          ))}
        </nav>
      </header>
      <main className="container">
        {TABS.map(([id]) => (
          <div key={id} role="tabpanel" id={`panel-${id}`} aria-labelledby={`tab-${id}`} hidden={tab !== id}
               className={id === 'coach' ? '' : 'card'}>
            {id === 'coach' && <Coach />}
            {id === 'finder' && <StrategyFinder onOpen={openFromFinder} />}
            {id === 'chain' && tab === id && <ChainViewer focus={focus} onPick={(s) => { setSeed(s); selectTab('builder'); }} />}
            {id === 'builder' && <Builder seed={seed} position={position} />}
            {id === 'compare' && tab === id && <Compare />}
            {id === 'analytics' && tab === id && <Analytics />}
            {id === 'screener' && tab === id && <Screener />}
            {id === 'backtests' && tab === id && <Backtests incoming={incoming} />}
          </div>
        ))}
      </main>
      <footer className="app-footer">
        <p>Options Coach is for education and research only. Prices, payoffs and probabilities are calculations from
          market data and stated assumptions, not recommendations or personalised investment advice.</p>
      </footer>
    </div>
  );
}

export default function App() {
  const { config, error } = useRuntimeConfig();
  if (error) return <div className="container"><ErrorNote error={error} /></div>;
  if (!config) return <p className="muted container">Loading…</p>;
  return <AuthGate config={config}>{({ signOut }) => <Shell config={config} signOut={signOut} />}</AuthGate>;
}
