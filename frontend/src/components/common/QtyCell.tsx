const FALLBACK_FNO_LOT_SIZES: Record<string, number> = {
  NIFTY: 65,
  BANKNIFTY: 30,
  FINNIFTY: 60,
  SENSEX: 20,
  CRUDEOIL: 100,
  GOLD: 100,
  SILVER: 30,
  NATURALGAS: 1250,
};

export function resolveLotSize(
  symbol: string,
  isFno?: boolean,
  apiLotSize?: number | null
): number | null {
  if (apiLotSize && apiLotSize > 0) return apiLotSize;
  const underlying = String(symbol || '').trim().toUpperCase().split(/\s+/)[0];
  if (isFno || underlying in FALLBACK_FNO_LOT_SIZES) {
    return FALLBACK_FNO_LOT_SIZES[underlying] ?? null;
  }
  return null;
}

export function formatLotBreakdown(
  quantity: number,
  symbol: string,
  isFno?: boolean,
  apiLotSize?: number | null
): string | null {
  const lotSize = resolveLotSize(symbol, isFno, apiLotSize);
  if (!lotSize || lotSize <= 1 || quantity <= 0) return null;
  if (quantity % lotSize !== 0) return null;
  const wholeLots = quantity / lotSize;
  const lotWord = wholeLots === 1 ? 'lot' : 'lots';
  return `(${wholeLots} ${lotWord} × ${lotSize.toLocaleString('en-IN')})`;
}

interface QtyCellProps {
  quantity: number;
  symbol: string;
  isFno?: boolean;
  lotSize?: number | null;
  inline?: boolean;
}

export function QtyCell({ quantity, symbol, isFno, lotSize, inline = false }: QtyCellProps) {
  const qtyText = `${quantity.toLocaleString('en-IN')} qty`;
  const breakdown = formatLotBreakdown(quantity, symbol, isFno, lotSize);

  if (inline) {
    return (
      <span className="tabular-nums">
        <span className="font-semibold text-text-primary">{qtyText}</span>
        {breakdown && <span className="ml-1 text-[11px] text-text-secondary">{breakdown}</span>}
      </span>
    );
  }

  return (
    <div className="flex flex-col items-end leading-tight tabular-nums">
      <span className="font-semibold text-text-primary whitespace-nowrap">{qtyText}</span>
      {breakdown && (
        <span className="mt-0.5 text-[10px] text-text-secondary whitespace-nowrap">{breakdown}</span>
      )}
    </div>
  );
}
