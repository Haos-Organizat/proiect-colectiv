import '@testing-library/jest-dom/vitest';
import { cleanup, configure } from '@testing-library/react';
import { afterEach, beforeEach } from 'vitest';

// Pe calculatoare lente sau ocupate, căutările cu debounce și paginile lazy pot depăși
// pragul implicit de 1 s al findBy*/waitFor; 5 s elimină testele instabile fără să încetinească
// testele care reușesc repede.
configure({ asyncUtilTimeout: 5000 });

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
  // Backend-ul simulat răspunde aproape instant în teste.
  localStorage.setItem('uc-mock-latency', '1');
  window.history.pushState({}, '', '/');
});

afterEach(() => {
  cleanup();
});

// jsdom nu implementează aceste API-uri, iar componentele le apelează.
window.scrollTo = () => undefined;
window.matchMedia ??= (query: string) =>
  ({
    matches: false,
    media: query,
    onchange: null,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
    addListener: () => undefined,
    removeListener: () => undefined,
    dispatchEvent: () => false,
  }) as MediaQueryList;

class NoopObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= NoopObserver as unknown as typeof ResizeObserver;
globalThis.IntersectionObserver ??= NoopObserver as unknown as typeof IntersectionObserver;
