import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it } from 'vitest';
import { Shell } from '../App.jsx';
import { mockFetch } from './fetchMock.js';

const ORIGIN = 'https://options.marketmosaic.ai';
const config = {
  market_data: { data_status: 'synthetic', label: 'Synthetic demo data', provider: 'mock' },
  llm: { labelled_demo: true },
};

function setHead({ canonical, description }) {
  document.head.innerHTML = `
    <title>Options Coach · MarketMosaic</title>
    <meta name="description" content="${description}" />
    <link rel="canonical" href="${canonical}" />
  `;
}

function canonicalHref() {
  return document.querySelector('link[rel="canonical"]')?.getAttribute('href');
}

function descriptionContent() {
  return document.querySelector('meta[name="description"]')?.getAttribute('content');
}

describe('SPA canonical and description', () => {
  beforeEach(() => {
    mockFetch([
      ['/api/conversations', { body: { items: [] } }],
      ['/api/positions', { body: { items: [] } }],
      ['/api/screens', { body: { items: [] } }],
      ['/api/screener/presets', { body: { fields: {}, presets: {} } }],
    ]);
    window.history.replaceState({}, '', '/chain');
    setHead({
      canonical: `${ORIGIN}/chain`,
      description: 'Browse listed options chains with quotes, implied volatility, and liquidity. Education only; not investment advice.',
    });
  });

  it('updates canonical and description on tab change and restores them on popstate', async () => {
    const user = userEvent.setup();
    render(<Shell config={config} signOut={null} />);

    await user.click(screen.getByRole('tab', { name: 'Builder & payoff' }));
    expect(window.location.pathname).toBe('/builder');
    expect(canonicalHref()).toBe(`${ORIGIN}/builder`);
    expect(descriptionContent()).toBe(
      'Build a multi-leg options position and see expiration payoff, max loss, and breakevens. Education only; not investment advice.',
    );
    expect(canonicalHref().startsWith(`${ORIGIN}/`)).toBe(true);
    expect(canonicalHref().startsWith(window.location.origin)).toBe(false);

    window.history.replaceState({}, '', '/chain');
    window.dispatchEvent(new PopStateEvent('popstate'));
    await waitFor(() => {
      expect(screen.getByRole('tab', { name: 'Chains' })).toHaveAttribute('aria-selected', 'true');
    });
    expect(canonicalHref()).toBe(`${ORIGIN}/chain`);
    expect(descriptionContent()).toBe(
      'Browse listed options chains with quotes, implied volatility, and liquidity. Education only; not investment advice.',
    );
  });
});
