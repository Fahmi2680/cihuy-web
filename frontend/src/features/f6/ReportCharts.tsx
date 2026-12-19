import type { ReactNode } from 'react'
import type { ReportChartsData, ReportTimelinePoint, ReportTopProduct } from '@/api/client'

function formatRupiahFull(value: number): string {
  return `${value < 0 ? '-' : ''}Rp${Math.abs(Math.round(value)).toLocaleString('id-ID')}`
}

function formatRupiahShort(value: number): string {
  const abs = Math.abs(value)
  if (abs >= 1_000_000_000) return `${value < 0 ? '-' : ''}Rp${(abs / 1_000_000_000).toFixed(1).replace('.', ',')} M`
  if (abs >= 1_000_000) return `${value < 0 ? '-' : ''}Rp${(abs / 1_000_000).toFixed(1).replace('.', ',')} jt`
  if (abs >= 1_000) return `${value < 0 ? '-' : ''}Rp${(abs / 1_000).toFixed(0)} rb`
  return `${value < 0 ? '-' : ''}Rp${abs}`
}

function niceMax(value: number): number {
  if (value <= 0) return 1
  const exponent = Math.floor(Math.log10(value))
  const magnitude = 10 ** exponent
  const fraction = value / magnitude
  const nice = fraction <= 1 ? 1 : fraction <= 2 ? 2 : fraction <= 5 ? 5 : 10
  return nice * magnitude
}

function labelStep(count: number): number {
  if (count <= 12) return 1
  if (count <= 16) return 2
  if (count <= 24) return 3
  return 5
}

function truncate(text: string, max: number): string {
  return text.length > max ? `${text.slice(0, max - 1)}…` : text
}

function Legend({ items }: { items: { label: string; color: string }[] }) {
  return (
    <div className="flex flex-wrap items-center gap-gutter-sm font-body text-body-sm text-on-surface-variant">
      {items.map((item) => (
        <span key={item.label} className="inline-flex items-center gap-1.5">
          <span className="inline-block h-2.5 w-2.5 rounded-sm" style={{ backgroundColor: item.color }} aria-hidden="true" />
          {item.label}
        </span>
      ))}
    </div>
  )
}

function ChartFrame({ title, subtitle, children }: { title: string; subtitle?: string; children: ReactNode }) {
  return (
    <section className="min-w-0 rounded border border-border-outline-variant bg-surface-lowest p-gutter-md flex flex-col gap-gutter-sm" data-testid="report-chart-card">
      <div className="min-w-0">
        <h3 className="font-title text-title-md text-on-surface">{title}</h3>
        {subtitle && <p className="font-body text-body-sm text-on-surface-variant">{subtitle}</p>}
      </div>
      {children}
    </section>
  )
}

function TrendChart({ timeline, granularity }: { timeline: ReportTimelinePoint[]; granularity: 'hour' | 'day' }) {
  const width = 640
  const height = 250
  const left = 64
  const right = 18
  const top = 18
  const bottom = 38
  const plotW = width - left - right
  const plotH = height - top - bottom
  const yMax = niceMax(Math.max(1, ...timeline.map((p) => Math.max(p.gross, p.net))))
  const step = labelStep(timeline.length)
  const noRefund = timeline.every((p) => p.refund === 0)
  const x = (index: number) => (timeline.length <= 1 ? left + plotW / 2 : left + (index / (timeline.length - 1)) * plotW)
  const y = (value: number) => top + plotH - (value / yMax) * plotH
  const grossPath = timeline.map((p, i) => `${i === 0 ? 'M' : 'L'} ${x(i).toFixed(2)} ${y(p.gross).toFixed(2)}`).join(' ')
  const netPath = timeline.map((p, i) => `${i === 0 ? 'M' : 'L'} ${x(i).toFixed(2)} ${y(p.net).toFixed(2)}`).join(' ')
  return (
    <div className="min-w-0 flex flex-col gap-gutter-xs">
      <Legend items={[{ label: 'Bruto', color: '#C0000A' }, { label: 'Net', color: '#15803D' }]} />
      {noRefund && (
        <p className="font-body text-body-sm text-on-surface-variant" data-testid="trend-no-refund-note">
          Refund 0 pada periode ini; garis bruto dan net berimpit dan keduanya tetap ditampilkan di legenda.
        </p>
      )}
      <svg viewBox={`0 0 ${width} ${height}`} className="h-auto w-full" role="img" aria-label={`Tren penjualan per ${granularity === 'hour' ? 'jam' : 'hari'}`}>
        {[0, 0.25, 0.5, 0.75, 1].map((fraction) => {
          const value = yMax * fraction
          const yy = y(value)
          return (
            <g key={fraction}>
              <line x1={left} y1={yy} x2={width - right} y2={yy} stroke="#E4E4E7" strokeWidth="1" />
              <text x={left - 8} y={yy + 4} textAnchor="end" fontSize="11" fill="#52525B">{formatRupiahShort(value)}</text>
            </g>
          )
        })}
        <line x1={left} y1={top + plotH} x2={width - right} y2={top + plotH} stroke="#71717A" strokeWidth="1" />
        {timeline.map((p, i) => (
          i % step === 0 ? (
            <text key={`x-${p.key}`} x={x(i)} y={height - 14} textAnchor="middle" fontSize="11" fill="#52525B">{p.label}</text>
          ) : null
        ))}
        <path d={grossPath} fill="none" stroke="#C0000A" strokeWidth="2.5" strokeLinejoin="round" strokeLinecap="round" />
        <path d={netPath} fill="none" stroke="#15803D" strokeWidth="2.5" strokeLinejoin="round" strokeLinecap="round" />
        {timeline.map((p, i) => (
          <g key={p.key}>
            <circle cx={x(i)} cy={y(p.gross)} r="4" fill="#C0000A">
              <title>{`${p.label} • Bruto ${formatRupiahFull(p.gross)} • Refund ${formatRupiahFull(p.refund)} • Net ${formatRupiahFull(p.net)} • ${p.transactions} transaksi`}</title>
            </circle>
            <circle cx={x(i)} cy={y(p.net)} r="4" fill="#15803D">
              <title>{`${p.label} • Net ${formatRupiahFull(p.net)} • Bruto ${formatRupiahFull(p.gross)} • ${p.transactions} transaksi`}</title>
            </circle>
          </g>
        ))}
      </svg>
    </div>
  )
}

function GrossVsNetChart({ gross, net }: { gross: number; net: number }) {
  const width = 360
  const height = 240
  const left = 56
  const right = 16
  const top = 26
  const bottom = 36
  const plotW = width - left - right
  const plotH = height - top - bottom
  const yMax = niceMax(Math.max(1, gross, net))
  const bars = [
    { label: 'Bruto', value: gross, color: '#C0000A' },
    { label: 'Net', value: net, color: '#15803D' },
  ]
  const barW = plotW / bars.length * 0.52
  return (
    <svg viewBox={`0 0 ${width} ${height}`} className="h-auto w-full" role="img" aria-label="Perbandingan penjualan bruto dan net">
      {[0, 0.25, 0.5, 0.75, 1].map((fraction) => {
        const yy = top + plotH - fraction * plotH
        return (
          <g key={fraction}>
            <line x1={left} y1={yy} x2={width - right} y2={yy} stroke="#E4E4E7" />
            <text x={left - 8} y={yy + 4} textAnchor="end" fontSize="11" fill="#52525B">{formatRupiahShort(yMax * fraction)}</text>
          </g>
        )
      })}
      {bars.map((bar, i) => {
        const h = (bar.value / yMax) * plotH
        const x = left + (i + 0.5) * (plotW / bars.length) - barW / 2
        const yy = top + plotH - h
        return (
          <g key={bar.label}>
            <rect x={x} y={yy} width={barW} height={Math.max(h, 1)} rx="3" fill={bar.color}>
              <title>{`${bar.label}: ${formatRupiahFull(bar.value)}`}</title>
            </rect>
            <text x={x + barW / 2} y={yy - 6} textAnchor="middle" fontSize="11" fill="#18181B">{formatRupiahShort(bar.value)}</text>
            <text x={x + barW / 2} y={height - 12} textAnchor="middle" fontSize="12" fill="#52525B">{bar.label}</text>
          </g>
        )
      })}
    </svg>
  )
}

function PaymentDonut({ tunai, qr }: { tunai: number; qr: number }) {
  const total = Math.max(0, tunai) + Math.max(0, qr)
  const cash = Math.max(0, tunai)
  const qris = Math.max(0, qr)
  const radius = 58
  const stroke = 22
  const circumference = 2 * Math.PI * radius
  const cashLength = total > 0 ? (cash / total) * circumference : 0
  const qrLength = total > 0 ? (qris / total) * circumference : 0
  return (
    <div className="flex min-w-0 flex-col items-center gap-gutter-sm sm:flex-row sm:items-center sm:justify-center">
      <svg viewBox="0 0 180 180" className="h-40 w-40 shrink-0" role="img" aria-label="Komposisi pembayaran tunai dan QRIS">
        <circle cx="90" cy="90" r={radius} fill="none" stroke="#E4E4E7" strokeWidth={stroke} />
        {total > 0 && (
          <>
            <circle cx="90" cy="90" r={radius} fill="none" stroke="#C0000A" strokeWidth={stroke}
              strokeDasharray={`${cashLength} ${circumference - cashLength}`}
              transform="rotate(-90 90 90)" strokeLinecap="butt">
              <title>{`Tunai: ${formatRupiahFull(cash)}`}</title>
            </circle>
            <circle cx="90" cy="90" r={radius} fill="none" stroke="#0369A1" strokeWidth={stroke}
              strokeDasharray={`${qrLength} ${circumference - qrLength}`}
              strokeDashoffset={-cashLength}
              transform="rotate(-90 90 90)" strokeLinecap="butt">
              <title>{`QRIS: ${formatRupiahFull(qris)}`}</title>
            </circle>
          </>
        )}
        <text x="90" y="86" textAnchor="middle" fontSize="13" fill="#52525B">Total</text>
        <text x="90" y="106" textAnchor="middle" fontSize="13" fontWeight="600" fill="#18181B">
          {total > 0 ? formatRupiahShort(total) : 'Rp0'}
        </text>
      </svg>
      <div className="flex min-w-0 flex-col gap-gutter-xs font-body text-body-sm">
        <div className="flex items-center justify-between gap-gutter-md">
          <span className="inline-flex items-center gap-1.5 text-on-surface-variant"><span className="inline-block h-2.5 w-2.5 rounded-sm bg-primary" />Tunai</span>
          <span className="tabular-nums text-on-surface">{formatRupiahFull(cash)}</span>
        </div>
        <div className="flex items-center justify-between gap-gutter-md">
          <span className="inline-flex items-center gap-1.5 text-on-surface-variant"><span className="inline-block h-2.5 w-2.5 rounded-sm bg-info" />QRIS</span>
          <span className="tabular-nums text-on-surface">{formatRupiahFull(qris)}</span>
        </div>
        {total > 0 && (
          <div className="font-body text-xs text-on-surface-variant">
            Tunai {((cash / total) * 100).toFixed(1).replace('.', ',')}% • QRIS {((qris / total) * 100).toFixed(1).replace('.', ',')}%
          </div>
        )}
      </div>
    </div>
  )
}

function TopProductsChart({ products }: { products: ReportTopProduct[] }) {
  const width = 640
  const rowH = 32
  const top = 12
  const height = Math.max(120, top + products.length * rowH + 18)
  const labelWidth = 210
  const valueWidth = 100
  const barMaxW = width - labelWidth - valueWidth - 24
  const maxValue = Math.max(1, ...products.map((p) => p.subtotal))
  return (
    <div className="min-w-0 overflow-hidden">
      <svg viewBox={`0 0 ${width} ${height}`} className="h-auto w-full" role="img" aria-label="Produk terlaris berdasarkan nilai penjualan bruto">
        {products.map((product, i) => {
          const y = top + i * rowH
          const barW = (product.subtotal / maxValue) * barMaxW
          return (
            <g key={product.catalog_id}>
              <text x={labelWidth - 10} y={y + 20} textAnchor="end" fontSize="12" fill="#18181B">
                {truncate(product.name, 26)}
                <title>{product.name}</title>
              </text>
              <rect x={labelWidth} y={y + 6} width={Math.max(2, barW)} height="18" rx="3" fill="#C0000A">
                <title>{`${product.name}: ${formatRupiahFull(product.subtotal)} • ${product.quantity} unit (bruto sebelum retur)`}</title>
              </rect>
              <text x={labelWidth + Math.max(2, barW) + 8} y={y + 20} fontSize="11" fill="#52525B">
                {formatRupiahShort(product.subtotal)} · {product.quantity}
              </text>
            </g>
          )
        })}
      </svg>
    </div>
  )
}

function TransactionsChart({ timeline }: { timeline: ReportTimelinePoint[] }) {
  const width = 640
  const height = 200
  const left = 42
  const right = 16
  const top = 16
  const bottom = 34
  const plotW = width - left - right
  const plotH = height - top - bottom
  const maxCount = Math.max(1, ...timeline.map((p) => p.transactions))
  const tickStep = Math.max(1, Math.ceil(maxCount / 2))
  const axisMax = tickStep * 2
  const step = labelStep(timeline.length)
  const barSlot = plotW / Math.max(1, timeline.length)
  const barW = Math.max(2, Math.min(20, barSlot * 0.62))
  return (
    <svg viewBox={`0 0 ${width} ${height}`} className="h-auto w-full" role="img" aria-label="Jumlah transaksi per bucket waktu">
      {[0, 1, 2].map((index) => {
        const value = index * tickStep
        const yy = top + plotH - (value / axisMax) * plotH
        return (
          <g key={value}>
            <line x1={left} y1={yy} x2={width - right} y2={yy} stroke="#E4E4E7" />
            <text x={left - 8} y={yy + 4} textAnchor="end" fontSize="11" fill="#52525B">{value}</text>
          </g>
        )
      })}
      {timeline.map((p, i) => {
        const h = (p.transactions / axisMax) * plotH
        const x = left + i * barSlot + (barSlot - barW) / 2
        const yy = top + plotH - h
        return (
          <g key={p.key}>
            <rect x={x} y={yy} width={barW} height={Math.max(h, p.transactions > 0 ? 2 : 0)} rx="2" fill="#71717A">
              <title>{`${p.label} • ${p.transactions} transaksi`}</title>
            </rect>
            {i % step === 0 && (
              <text x={x + barW / 2} y={height - 12} textAnchor="middle" fontSize="11" fill="#52525B">{p.label}</text>
            )}
          </g>
        )
      })}
    </svg>
  )
}

export function ReportChartsSection({ charts }: { charts?: ReportChartsData }) {
  if (!charts) return null
  const empty = charts.timeline.every((point) => point.transactions === 0)
  if (empty) {
    return (
      <section className="rounded border border-border-outline-variant bg-surface-lowest p-gutter-md flex flex-col gap-gutter-xs" data-testid="report-charts-empty">
        <h2 className="font-title text-title-lg">Visualisasi laporan</h2>
        <p className="font-body text-body-sm text-on-surface-variant">Belum ada transaksi pada periode ini. Grafik akan tampil setelah ada transaksi.</p>
      </section>
    )
  }
  const granularityLabel = charts.granularity === 'hour' ? 'per jam' : 'per hari'
  return (
    <section className="flex min-w-0 flex-col gap-gutter-md" data-testid="report-charts">
      <div className="flex flex-wrap items-end justify-between gap-gutter-sm">
        <div>
          <h2 className="font-title text-title-lg">Visualisasi laporan</h2>
          <p className="font-body text-body-sm text-on-surface-variant">
            Waktu Asia/Jakarta (WIB) • agregasi {granularityLabel} • sumber perhitungan backend F6
          </p>
        </div>
      </div>
      <div className="grid min-w-0 grid-cols-1 gap-gutter-md lg:grid-cols-2">
        <div className="min-w-0 lg:col-span-2">
          <ChartFrame title="Tren penjualan" subtitle={`Bruto dan net ${granularityLabel}`}>
            <TrendChart timeline={charts.timeline} granularity={charts.granularity} />
          </ChartFrame>
        </div>
        <ChartFrame title="Perbandingan penjualan" subtitle="Bruto dan net pada periode terpilih">
          <GrossVsNetChart gross={charts.gross_vs_net.gross} net={charts.gross_vs_net.net} />
        </ChartFrame>
        <ChartFrame title="Komposisi pembayaran" subtitle="Tunai aktual setelah kembalian dan QRIS; kombinasi dialokasikan per komponen">
          <PaymentDonut tunai={charts.payment_composition.tunai} qr={charts.payment_composition.qr} />
        </ChartFrame>
        <div className="min-w-0 lg:col-span-2">
          <ChartFrame title="Produk terlaris" subtitle="Top 10 berdasarkan nilai penjualan (bruto sebelum retur); kuantitas bruto sebelum retur/koreksi">
            <TopProductsChart products={charts.top_products} />
          </ChartFrame>
        </div>
        <div className="min-w-0 lg:col-span-2">
          <ChartFrame title="Jumlah transaksi" subtitle={`Jumlah transaksi ${granularityLabel}`}>
            <TransactionsChart timeline={charts.timeline} />
          </ChartFrame>
        </div>
      </div>
    </section>
  )
}
