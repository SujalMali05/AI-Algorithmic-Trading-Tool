import { Suspense, lazy, useEffect, useRef, useState } from 'react';
import { Route, Routes, useLocation, useSearchParams } from 'react-router-dom';
import { useWebSocket } from './hooks/useWebSocket';
import { useStore } from './store/useStore';
import { getEnvBadgeTitle, parseTradingEnvId } from './lib/utils';
import { Sidebar } from './components/layout/Sidebar';
import { Header } from './components/layout/Header';
import { ToastContainer } from './components/common/ToastContainer';
import { Dashboard } from './pages/Dashboard';

const AutoTrader = lazy(() =>
  import('./pages/AutoTrader').then((m) => ({ default: m.AutoTrader }))
);
const PaperTrading = lazy(() =>
  import('./pages/PaperTrading').then((m) => ({ default: m.PaperTrading }))
);
const Portfolio = lazy(() =>
  import('./pages/Portfolio').then((m) => ({ default: m.Portfolio }))
);
const StockAnalysis = lazy(() =>
  import('./pages/StockAnalysis').then((m) => ({ default: m.StockAnalysis }))
);
const Backtesting = lazy(() =>
  import('./pages/Backtesting').then((m) => ({ default: m.Backtesting }))
);
const FnOOptions = lazy(() =>
  import('./pages/FnOOptions').then((m) => ({ default: m.FnOOptions }))
);
const BrokerAPI = lazy(() =>
  import('./pages/BrokerAPI').then((m) => ({ default: m.BrokerAPI }))
);

function RouteSkeleton() {
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {Array.from({ length: 4 }).map((_, i) => (
          <div key={i} className="skeleton h-28 rounded-xl border border-border" />
        ))}
      </div>
      <div className="skeleton h-72 rounded-xl border border-border" />
      <div className="skeleton h-64 rounded-xl border border-border" />
    </div>
  );
}

const ROUTE_META: Record<string, { title: string; subtitle: string }> = {
  '/': {
    title: 'Dashboard',
    subtitle: 'Real-time portfolio valuation, allocation & execution feed',
  },
  '/auto-trader': {
    title: 'AutoTrader Terminal',
    subtitle: 'Autonomous multi-asset scanner, configuration & live engine console',
  },
  '/paper-trading': {
    title: 'Paper Trading',
    subtitle: 'Manual virtual order execution & position tracking',
  },
  '/portfolio': {
    title: 'Portfolio Analytics',
    subtitle: 'Performance metrics, drawdown analysis & trade history',
  },
  '/stock-analysis': {
    title: 'Stock Analysis',
    subtitle: 'Interactive TradingView candlestick charts & live quotes',
  },
  '/backtesting': {
    title: 'Backtesting Studio',
    subtitle: 'Historical simulation & strategy optimization',
  },
  '/fno-options': {
    title: 'F&O Options Desk',
    subtitle: 'Option chain analytics, Greeks & payoff modeling',
  },
  '/broker': {
    title: 'Broker API',
    subtitle: 'Angel One SmartAPI session & WebSocket V2 diagnostics',
  },
};

export function App() {
  useWebSocket();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const location = useLocation();
  const [searchParams, setSearchParams] = useSearchParams();
  const activeEnv = useStore((s) => s.activeEnv);
  const setActiveEnv = useStore((s) => s.setActiveEnv);
  const meta = ROUTE_META[location.pathname] ?? ROUTE_META['/'];

  // Keep per-tab URL ?env=... and Zustand activeEnv synchronized without fighting each other
  const rawUrlEnv = searchParams.get('env');
  const parsedUrlEnv = parseTradingEnvId(rawUrlEnv);
  const prevUrlEnvRef = useRef(parsedUrlEnv);
  const prevActiveEnvRef = useRef(activeEnv);

  useEffect(() => {
    const urlChanged = parsedUrlEnv !== prevUrlEnvRef.current;
    const storeChanged = activeEnv !== prevActiveEnvRef.current;

    if (!parsedUrlEnv) {
      prevUrlEnvRef.current = activeEnv;
      prevActiveEnvRef.current = activeEnv;
      const next = new URLSearchParams(searchParams);
      next.set('env', activeEnv);
      setSearchParams(next, { replace: true });
      return;
    }

    if (storeChanged && !urlChanged) {
      prevActiveEnvRef.current = activeEnv;
      if (parsedUrlEnv !== activeEnv) {
        prevUrlEnvRef.current = activeEnv;
        const next = new URLSearchParams(searchParams);
        next.set('env', activeEnv);
        setSearchParams(next, { replace: true });
      }
      return;
    }

    prevUrlEnvRef.current = parsedUrlEnv;
    if (parsedUrlEnv !== activeEnv) {
      prevActiveEnvRef.current = parsedUrlEnv;
      setActiveEnv(parsedUrlEnv);
    } else {
      prevActiveEnvRef.current = activeEnv;
    }
  }, [activeEnv, parsedUrlEnv, searchParams, setActiveEnv, setSearchParams]);

  // Distinct per-tab browser title so multi-tab environments are easy to identify
  useEffect(() => {
    document.title = `[${getEnvBadgeTitle(activeEnv)}] ${meta.title} · AlgoTrade AI`;
  }, [activeEnv, meta.title]);

  return (
    <div className="flex min-h-screen bg-bg-primary text-text-primary">
      <Sidebar
        mobileOpen={mobileMenuOpen}
        onCloseMobile={() => setMobileMenuOpen(false)}
      />

      <div className="flex flex-1 flex-col min-w-0">
        <Header
          title={meta.title}
          subtitle={meta.subtitle}
          onOpenMobileMenu={() => setMobileMenuOpen(true)}
        />

        <main className="flex-1 p-4 sm:p-6 max-w-[1600px] w-full mx-auto">
          <Suspense fallback={<RouteSkeleton />}>
            <Routes>
              <Route path="/" element={<Dashboard />} />
              <Route path="/auto-trader" element={<AutoTrader />} />
              <Route path="/paper-trading" element={<PaperTrading />} />
              <Route path="/portfolio" element={<Portfolio />} />
              <Route path="/stock-analysis" element={<StockAnalysis />} />
              <Route path="/backtesting" element={<Backtesting />} />
              <Route path="/broker" element={<BrokerAPI />} />
              <Route path="/fno-options" element={<FnOOptions />} />
            </Routes>
          </Suspense>
        </main>
      </div>

      <ToastContainer />
    </div>
  );
}

export default App;
