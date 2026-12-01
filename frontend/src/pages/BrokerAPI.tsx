import { useMemo } from 'react';
import {
  Activity,
  CheckCircle2,
  Database,
  KeyRound,
  Lock,
  LogIn,
  Radio,
  RefreshCw,
  ShieldCheck,
  Square,
  XCircle,
} from 'lucide-react';
import {
  useBrokerLogin,
  useBrokerStatus,
  useStartBrokerSocket,
  useStopBrokerSocket,
  useSyncScripMaster,
} from '../hooks/useApi';
import { useStore } from '../store/useStore';
import { cn, formatCurrency, formatNumber } from '../lib/utils';
import { KPICard } from '../components/common/KPICard';
import { StatusBadge } from '../components/common/StatusBadge';

export function BrokerAPI() {
  const { data: status, isLoading, isFetching, refetch, error } = useBrokerStatus();
  const ticksMap = useStore((s) => s.ticks);
  const brokerLogin = useBrokerLogin();
  const syncScrip = useSyncScripMaster();
  const startSocket = useStartBrokerSocket();
  const stopSocket = useStopBrokerSocket();

  const liveTickRows = useMemo(() => {
    return Object.entries(ticksMap)
      .map(([token, t]) => ({
        token,
        symbol: String(t.symbol ?? token),
        exchange: String(t.exchange ?? '-'),
        ltp: Number(t.ltp ?? t.price ?? 0),
        volume: Number(t.volume ?? 0),
        oi: Number(t.oi ?? 0),
        received_at: String(t.received_at ?? t.timestamp ?? '-'),
      }))
      .sort((a, b) => a.symbol.localeCompare(b.symbol));
  }, [ticksMap]);

  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <div className="rounded-xl border border-[#2d3748] bg-gradient-to-r from-[#1a1f2e] to-[#111827] p-5 shadow-lg">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3.5">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl border border-[#4ecdc4]/35 bg-[#4ecdc4]/15 text-[#4ecdc4]">
              <ShieldCheck className="h-6 w-6" />
            </div>
            <div>
              <div className="flex items-center gap-2.5">
                <h2 className="text-base sm:text-lg font-bold text-[#f8fafc]">
                  {status?.broker ?? 'Angel One SmartAPI'}
                </h2>
                <StatusBadge
                  label={status?.logged_in ? 'CONNECTED' : 'DISCONNECTED'}
                  variant={status?.logged_in ? 'profit' : 'loss'}
                  pulse={Boolean(status?.logged_in)}
                  size="sm"
                />
              </div>
              <p className="text-xs text-[#94a3b8] mt-0.5">
                Real-time market data & SmartWebSocket V2 status monitor
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={!status?.has_credentials || brokerLogin.isPending}
              onClick={() => brokerLogin.mutate()}
              className="inline-flex items-center gap-2 rounded-xl border border-[#00d4aa]/45 bg-[#00d4aa]/15 px-4 py-2 text-xs font-bold text-[#00d4aa] hover:bg-[#00d4aa]/25 disabled:opacity-50 transition-colors cursor-pointer"
            >
              <LogIn className="h-3.5 w-3.5" />
              {brokerLogin.isPending ? 'Authenticating...' : 'Login via Saved Vault'}
            </button>
            {status?.ws_connected ? (
              <button
                type="button"
                disabled={stopSocket.isPending}
                onClick={() => stopSocket.mutate()}
                className="inline-flex items-center gap-2 rounded-xl border border-[#ff6b6b]/45 bg-[#ff6b6b]/15 px-4 py-2 text-xs font-bold text-[#ff6b6b] hover:bg-[#ff6b6b]/25 disabled:opacity-50 transition-colors cursor-pointer"
              >
                <Square className="h-3.5 w-3.5" />
                {stopSocket.isPending ? 'Stopping...' : 'Stop Live Socket'}
              </button>
            ) : (
              <button
                type="button"
                disabled={!status?.has_credentials || startSocket.isPending}
                onClick={() => startSocket.mutate()}
                className="inline-flex items-center gap-2 rounded-xl border border-[#00d4aa]/45 bg-[#00d4aa]/15 px-4 py-2 text-xs font-bold text-[#00d4aa] hover:bg-[#00d4aa]/25 disabled:opacity-50 transition-colors cursor-pointer"
              >
                <Radio className="h-3.5 w-3.5" />
                {startSocket.isPending ? 'Connecting...' : 'Start Live Socket'}
              </button>
            )}
            <button
              type="button"
              disabled={syncScrip.isPending}
              onClick={() => syncScrip.mutate()}
              className="inline-flex items-center gap-2 rounded-xl border border-[#4ecdc4]/45 bg-[#4ecdc4]/15 px-4 py-2 text-xs font-bold text-[#4ecdc4] hover:bg-[#4ecdc4]/25 disabled:opacity-50 transition-colors cursor-pointer"
            >
              <Database className={cn('h-3.5 w-3.5', syncScrip.isPending && 'animate-pulse')} />
              {syncScrip.isPending ? 'Syncing...' : 'Sync Scrip Master'}
            </button>
            <button
              type="button"
              onClick={() => void refetch()}
              className="inline-flex items-center gap-2 rounded-xl border border-[#2d3748] bg-[#111827] px-4 py-2 text-xs font-semibold text-[#f8fafc] hover:border-[#4ecdc4]/50 transition-colors cursor-pointer"
            >
              <RefreshCw className={cn('h-3.5 w-3.5 text-[#4ecdc4]', isFetching && 'animate-spin')} />
              Refresh Status
            </button>
          </div>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-[#ff6b6b]/45 bg-[#ff6b6b]/10 p-4 text-xs text-[#ff6b6b]">
          Failed to retrieve broker status: {error.message}
        </div>
      )}

      {/* Status KPI Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <KPICard
          title="Local Credential Vault"
          value={status?.has_credentials ? 'Configured' : 'Not Configured'}
          loading={isLoading}
          subtitle="Stored locally (gitignored)"
          icon={<KeyRound className="h-4 w-4" />}
          accent={status?.has_credentials ? 'profit' : 'warning'}
        />

        <KPICard
          title="SmartAPI Session"
          value={status?.logged_in ? 'Authenticated' : 'Disconnected'}
          loading={isLoading}
          subtitle={`Mode: ${status?.trading_mode ?? 'PAPER'}`}
          icon={
            status?.logged_in ? (
              <CheckCircle2 className="h-4 w-4" />
            ) : (
              <XCircle className="h-4 w-4" />
            )
          }
          accent={status?.logged_in ? 'profit' : 'loss'}
        />

        <KPICard
          title="WebSocket V2 Stream"
          value={status?.ws_connected ? 'Streaming' : 'Idle'}
          loading={isLoading}
          subtitle={`Live ticks: ${formatNumber(status?.live_ticks_count ?? 0)}`}
          icon={<Radio className="h-4 w-4" />}
          accent={status?.ws_connected ? 'profit' : 'neutral'}
        />

        <KPICard
          title="Scrip Master Cache"
          value={status?.scrip_master_synced ? 'Synced' : 'Not Synced'}
          loading={isLoading}
          subtitle={`${formatNumber(status?.scrip_master_count ?? 0)} tokens cached`}
          icon={<Database className="h-4 w-4" />}
          accent={status?.scrip_master_synced ? 'accent' : 'warning'}
        />
      </div>

      {/* Session Info & Local Credentials Security Card */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="rounded-xl border border-[#2d3748] bg-[#1a1f2e] p-5 shadow-lg space-y-4">
          <div className="flex items-center gap-2">
            <Activity className="h-4 w-4 text-[#4ecdc4]" />
            <h3 className="text-sm font-bold text-[#f8fafc]">Session Telemetry</h3>
          </div>

          <div className="divide-y divide-[#2d3748]/60 text-xs">
            <div className="flex items-center justify-between py-2.5">
              <span className="text-[#94a3b8]">Broker Provider</span>
              <span className="font-semibold text-[#f8fafc]">
                {status?.broker ?? 'Angel One SmartAPI'}
              </span>
            </div>
            <div className="flex items-center justify-between py-2.5">
              <span className="text-[#94a3b8]">Execution Mode</span>
              <StatusBadge
                label={status?.trading_mode ?? 'PAPER'}
                variant={status?.trading_mode === 'LIVE' ? 'warning' : 'accent'}
              />
            </div>
            <div className="flex items-center justify-between py-2.5">
              <span className="text-[#94a3b8]">Last Login Timestamp</span>
              <span className="font-mono-tabular text-[#f8fafc]">
                {status?.last_login_at ?? 'Not logged in this session'}
              </span>
            </div>
            <div className="flex items-center justify-between py-2.5">
              <span className="text-[#94a3b8]">SmartWebSocket V2</span>
              <StatusBadge
                label={status?.ws_connected ? 'ACTIVE' : 'INACTIVE'}
                variant={status?.ws_connected ? 'profit' : 'neutral'}
              />
            </div>
            <div className="flex items-center justify-between py-2.5">
              <span className="text-[#94a3b8]">Cached Live Ticks</span>
              <span className="font-bold text-[#00d4aa] tabular-nums">
                {formatNumber(status?.live_ticks_count ?? 0)}
              </span>
            </div>
            {status?.ws_last_error && (
              <div className="pt-3">
                <span className="block text-[11px] font-semibold text-[#ff6b6b] mb-1">
                  Last WebSocket Notice
                </span>
                <p className="rounded-lg border border-[#ff6b6b]/35 bg-[#ff6b6b]/10 p-2.5 text-[11px] text-[#ff6b6b] break-words">
                  {status.ws_last_error}
                </p>
              </div>
            )}
          </div>
        </div>

        {/* Security Notice */}
        <div className="rounded-xl border border-[#4ecdc4]/30 bg-[#1a1f2e] p-5 shadow-lg space-y-4">
          <div className="flex items-center gap-2">
            <Lock className="h-4 w-4 text-[#00d4aa]" />
            <h3 className="text-sm font-bold text-[#f8fafc]">
              Local-Only Credential Vault Notice
            </h3>
          </div>

          <div className="rounded-xl border border-[#2d3748] bg-[#111827] p-4 space-y-3 text-xs text-[#94a3b8] leading-relaxed">
            <p>
              <strong className="text-[#f8fafc]">Zero-Exposure Architecture:</strong> Your Angel One SmartAPI credentials (API Key, Client Code, MPIN, and TOTP Secret) are stored{' '}
              <span className="text-[#00d4aa] font-semibold">strictly locally on disk</span> in the gitignored file{' '}
              <code className="rounded bg-[#0a0e17] px-1.5 py-0.5 text-[#4ecdc4]">
                data/angelone_credentials.json
              </code>.
            </p>
            <p>
              The FastAPI backend intentionally exposes only sanitized boolean & session metadata via{' '}
              <code className="rounded bg-[#0a0e17] px-1.5 py-0.5 text-[#4ecdc4]">
                GET /api/broker/status
              </code>{' '}
              and masks any secret tokens in error messages.
            </p>
            <p>
              To update credentials, TOTP login, or sync{' '}
              <code className="rounded bg-[#0a0e17] px-1.5 py-0.5 text-[#4ecdc4]">
                OpenAPIScripMaster.json
              </code>
              , manage the local vault directly via the local Streamlit Broker API page or edit{' '}
              <code className="rounded bg-[#0a0e17] px-1.5 py-0.5 text-[#4ecdc4]">
                data/angelone_credentials.json
              </code>{' '}
              on your workstation.
            </p>
          </div>
        </div>
      </div>

      {/* Live WebSocket V2 Tick Stream Monitor */}
      <div className="rounded-xl border border-[#2d3748] bg-[#1a1f2e] p-5 shadow-lg space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-bold text-[#f8fafc] flex items-center gap-2">
              <Radio
                className={cn(
                  'h-4 w-4',
                  status?.ws_connected ? 'text-[#00d4aa] animate-pulse' : 'text-[#64748b]'
                )}
              />
              Live Angel One SmartWebSocket V2 Ticks ({liveTickRows.length})
            </h3>
            <p className="text-xs text-[#94a3b8]">
              Real-time read-only exchange feed powering 2s Paper Mode SL / Target / Trailing execution
            </p>
          </div>
          <StatusBadge
            label={status?.ws_connected ? 'STREAMING LIVE (PAPER)' : 'SOCKET IDLE'}
            variant={status?.ws_connected ? 'profit' : 'warning'}
            pulse={Boolean(status?.ws_connected)}
          />
        </div>

        <div className="overflow-x-auto rounded-xl border border-[#2d3748] bg-[#111827]">
          <table className="w-full border-collapse text-xs tabular-nums">
            <thead>
              <tr className="border-b border-[#2d3748] bg-[#0a0e17]/90 text-[10px] font-bold uppercase tracking-wider text-[#94a3b8]">
                <th className="px-3.5 py-2.5 text-left">Symbol</th>
                <th className="px-3.5 py-2.5 text-left">Exchange</th>
                <th className="px-3.5 py-2.5 text-left">Token</th>
                <th className="px-3.5 py-2.5 text-right">Live LTP</th>
                <th className="px-3.5 py-2.5 text-right">Volume</th>
                <th className="px-3.5 py-2.5 text-right">OI</th>
                <th className="px-3.5 py-2.5 text-right">Last Tick</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#2d3748]/50">
              {liveTickRows.length === 0 ? (
                <tr>
                  <td colSpan={7} className="p-6 text-center text-[#94a3b8]">
                    {status?.ws_connected
                      ? 'Waiting for exchange ticks (indices & subscribed symbols)...'
                      : 'Exchange WebSocket idle — click Start Live Socket above to stream live ticks.'}
                  </td>
                </tr>
              ) : (
                liveTickRows.map((row) => (
                  <tr key={row.token} className="hover:bg-[#242b3d]/60 transition-colors">
                    <td className="px-3.5 py-2.5 font-bold text-[#f8fafc]">{row.symbol}</td>
                    <td className="px-3.5 py-2.5">
                      <StatusBadge label={row.exchange} variant="accent" />
                    </td>
                    <td className="px-3.5 py-2.5 font-mono text-[#94a3b8]">{row.token}</td>
                    <td className="px-3.5 py-2.5 text-right font-bold text-[#00d4aa]">
                      {row.ltp > 0 ? formatCurrency(row.ltp) : '—'}
                    </td>
                    <td className="px-3.5 py-2.5 text-right text-[#f8fafc]">
                      {row.volume > 0 ? formatNumber(row.volume) : '—'}
                    </td>
                    <td className="px-3.5 py-2.5 text-right text-[#94a3b8]">
                      {row.oi > 0 ? formatNumber(row.oi) : '—'}
                    </td>
                    <td className="px-3.5 py-2.5 text-right text-[#94a3b8]">{row.received_at}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
