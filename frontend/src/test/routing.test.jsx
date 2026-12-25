import { describe, expect, it } from 'vitest';
import { pathForTab, tabFromPath } from '../App.jsx';

describe('public tool paths', () => {
  it('maps each tab to a stable URL and back', () => {
    expect(pathForTab('coach')).toBe('/');
    expect(pathForTab('chain')).toBe('/chain');
    expect(tabFromPath('/')).toBe('coach');
    expect(tabFromPath('/coach')).toBe('coach');
    expect(tabFromPath('/finder')).toBe('finder');
    expect(tabFromPath('/backtests/')).toBe('backtests');
    expect(tabFromPath('/not-a-tool')).toBe('coach');
  });
});
