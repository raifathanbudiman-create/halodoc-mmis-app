import React, { useState } from 'https://esm.sh/react@18.3.1';
import { html } from '../utils/html.js';

export function KpiCard({ title, value, subtitle, onClick, active }) {
  return html`
    <button
      type="button"
      onClick=${onClick}
      className=${`text-left bg-white rounded-2xl p-4 border transition-all shadow-halo-card hover:shadow-halo-elevated ${
        active ? 'border-halo-primary ring-2 ring-halo-primary/20' : 'border-gray-200 hover:border-halo-primary/40'
      }`}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-semibold text-gray-500">${title}</span>
      </div>
      <div className="text-xl sm:text-2xl font-extrabold text-gray-900 mt-1.5">${value}</div>
      <div className="text-[11px] text-gray-500 mt-1 flex items-center justify-between">
        <span>${subtitle || 'Klik untuk detail'}</span>
        ${onClick && html`<span className="text-halo-primary font-semibold">Detail →</span>`}
      </div>
    </button>
  `;
}

export function ChartCard({ title, subtitle, period, rightSlot, children }) {
  return html`
    <div className="bg-white rounded-2xl p-5 border border-gray-200 shadow-halo-card space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="font-bold text-sm sm:text-base text-gray-900">${title}</h3>
          ${subtitle && html`<p className="text-xs text-gray-500 mt-0.5">${subtitle}</p>`}
        </div>
        <div className="flex items-center gap-2">
          ${period && html`<span className="text-[11px] px-2.5 py-1 rounded-lg bg-gray-100 text-gray-600 font-semibold">${period}</span>`}
          ${rightSlot}
        </div>
      </div>
      ${children}
    </div>
  `;
}

export function SvgLineChart({ data, series, valueFormatter = (v) => v, height = 210 }) {
  const [hoverIdx, setHoverIdx] = useState(null);

  if (!data || data.length === 0) {
    return html`<div className="py-12 text-center text-xs text-gray-400">Tidak ada data pada filter ini.</div>`;
  }

  const width = 560;
  const padL = 52;
  const padR = 20;
  const padT = 18;
  const padB = 28;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;

  const allVals = data.flatMap((d) => series.map((s) => Number(d[s.key] || 0)));
  const maxVal = Math.max(...allVals, 1);

  const getX = (i) => padL + (data.length === 1 ? plotW / 2 : (i / (data.length - 1)) * plotW);
  const getY = (v) => padT + plotH - (v / maxVal) * plotH;

  return html`
    <div className="space-y-3">
      <div className="relative w-full overflow-x-auto">
        <svg viewBox=${`0 0 ${width} ${height}`} className="w-full min-w-[420px] h-auto">
          ${[0, 0.25, 0.5, 0.75, 1].map((ratio) => {
            const y = padT + plotH - ratio * plotH;
            const val = Math.round(maxVal * ratio);
            return html`
              <g key=${ratio}>
                <line x1=${padL} y1=${y} x2=${width - padR} y2=${y} stroke="#E5E7EB" strokeDasharray="3 3" />
                <text x=${padL - 8} y=${y + 4} textAnchor="end" fontSize="10" fill="#6B7280">
                  ${val >= 1000000 ? (val / 1000000).toFixed(1) + 'jt' : val >= 1000 ? (val / 1000).toFixed(0) + 'rb' : val}
                </text>
              </g>
            `;
          })}

          ${data.map(
            (d, i) => html`
              <text key=${d.label} x=${getX(i)} y=${height - 6} textAnchor="middle" fontSize="10" fill="#6B7280">
                ${d.label}
              </text>
            `
          )}

          ${series.map((s) => {
            const pts = data.map((d, i) => `${getX(i)},${getY(Number(d[s.key] || 0))}`).join(' ');
            return html`
              <g key=${s.key}>
                <polyline fill="none" stroke=${s.color} strokeWidth="2.5" points=${pts} />
                ${data.map((d, i) => {
                  const cx = getX(i);
                  const cy = getY(Number(d[s.key] || 0));
                  return html`
                    <circle
                      key=${i}
                      cx=${cx}
                      cy=${cy}
                      r=${hoverIdx === i ? 5.5 : 3.5}
                      fill=${s.color}
                      stroke="#FFFFFF"
                      strokeWidth="1.5"
                      className="cursor-pointer"
                      onMouseEnter=${() => setHoverIdx(i)}
                      onMouseLeave=${() => setHoverIdx(null)}
                    />
                  `;
                })}
              </g>
            `;
          })}
        </svg>

        ${hoverIdx !== null &&
        data[hoverIdx] &&
        html`
          <div className="mt-1 px-3 py-2 rounded-xl bg-gray-900 text-white text-xs flex flex-wrap items-center justify-between gap-2">
            <span className="font-bold">${data[hoverIdx].label}</span>
            <div className="flex flex-wrap gap-3">
              ${series.map(
                (s) => html`<span key=${s.key}>
                  <span className="inline-block w-2 h-2 rounded-full mr-1" style=${{ backgroundColor: s.color }}></span>
                  ${s.label}: <strong>${valueFormatter(data[hoverIdx][s.key] || 0)}</strong>
                </span>`
              )}
            </div>
          </div>
        `}
      </div>

      <div className="flex flex-wrap gap-4 text-xs text-gray-600">
        ${series.map(
          (s) => html`
            <div key=${s.key} className="flex items-center gap-1.5">
              <span className="w-3 h-1.5 rounded-full" style=${{ backgroundColor: s.color }}></span>
              <span>${s.label}</span>
            </div>
          `
        )}
      </div>
    </div>
  `;
}

export function HorizontalRankChart({ items, labelKey, valueKey, secondaryKey, valueFormatter = (v) => v, color = '#E0004D', onItemClick }) {
  if (!items || items.length === 0) {
    return html`<div className="py-8 text-center text-xs text-gray-400">Tidak ada data untuk ditampilkan.</div>`;
  }
  const maxVal = Math.max(...items.map((i) => Number(i[valueKey] || 0)), 1);

  return html`
    <div className="space-y-2.5">
      ${items.map((item, idx) => {
        const val = Number(item[valueKey] || 0);
        const pct = Math.max(4, Math.round((val / maxVal) * 100));
        return html`
          <button
            key=${idx}
            type="button"
            onClick=${() => onItemClick && onItemClick(item)}
            className="w-full text-left group space-y-1 p-1.5 -mx-1.5 rounded-xl hover:bg-gray-50 transition-colors"
          >
            <div className="flex items-center justify-between text-xs gap-2">
              <span className="font-semibold text-gray-800 truncate group-hover:text-halo-primary">
                ${idx + 1}. ${item[labelKey]}
              </span>
              <span className="font-bold text-gray-900 shrink-0">
                ${valueFormatter(val)}
                ${secondaryKey && item[secondaryKey] !== undefined ? html`<span className="text-gray-400 font-normal ml-1">(${item[secondaryKey]})</span>` : ''}
              </span>
            </div>
            <div className="w-full h-2.5 bg-gray-100 rounded-full overflow-hidden">
              <div className="h-full rounded-full transition-all duration-300" style=${{ width: `${pct}%`, backgroundColor: color }}></div>
            </div>
          </button>
        `;
      })}
    </div>
  `;
}

export function SvgDonutChart({ items, labelKey, valueKey, colors, valueFormatter = (v) => v, onSliceClick }) {
  const total = (items || []).reduce((s, i) => s + Number(i[valueKey] || 0), 0);
  if (total === 0) {
    return html`<div className="py-8 text-center text-xs text-gray-400">Tidak ada data komposisi.</div>`;
  }

  let acc = 0;
  const radius = 54;
  const circ = 2 * Math.PI * radius;

  return html`
    <div className="flex flex-col sm:flex-row items-center gap-6">
      <div className="relative w-36 h-36 shrink-0">
        <svg viewBox="0 0 140 140" className="w-full h-full -rotate-90">
          ${items.map((item, idx) => {
            const val = Number(item[valueKey] || 0);
            const frac = val / total;
            const dash = frac * circ;
            const offset = -acc * circ;
            acc += frac;
            return html`
              <circle
                key=${idx}
                cx="70"
                cy="70"
                r=${radius}
                fill="none"
                stroke=${colors[idx % colors.length]}
                strokeWidth="20"
                strokeDasharray=${`${dash} ${circ}`}
                strokeDashoffset=${offset}
                className="cursor-pointer hover:opacity-80 transition-opacity"
                onClick=${() => onSliceClick && onSliceClick(item)}
              />
            `;
          })}
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center text-center pointer-events-none">
          <span className="text-[10px] text-gray-400 font-semibold">Total</span>
          <span className="text-xs font-extrabold text-gray-900 px-2">${valueFormatter(total)}</span>
        </div>
      </div>

      <div className="flex-1 w-full space-y-2">
        ${items.map((item, idx) => {
          const val = Number(item[valueKey] || 0);
          const pct = ((val / total) * 100).toFixed(1);
          return html`
            <button
              key=${idx}
              type="button"
              onClick=${() => onSliceClick && onSliceClick(item)}
              className="w-full flex items-center justify-between text-xs p-1.5 rounded-lg hover:bg-gray-50"
            >
              <div className="flex items-center gap-2">
                <span className="w-3 h-3 rounded-full shrink-0" style=${{ backgroundColor: colors[idx % colors.length] }}></span>
                <span className="font-semibold text-gray-800">${item[labelKey]}</span>
              </div>
              <span className="font-bold text-gray-900">${valueFormatter(val)} <span className="text-gray-400 font-normal">(${pct}%)</span></span>
            </button>
          `;
        })}
      </div>
    </div>
  `;
}

export function ActivityHeatmap({ heatmap }) {
  const maxCount = Math.max(...(heatmap || []).flatMap((d) => d.buckets.map((b) => b.count)), 1);
  const buckets = heatmap?.[0]?.buckets.map((b) => b.label) || [];

  const getBg = (c) => {
    const ratio = c / maxCount;
    if (c === 0) return 'bg-gray-50 text-gray-300';
    if (ratio < 0.25) return 'bg-pink-50 text-pink-800';
    if (ratio < 0.5) return 'bg-pink-200 text-pink-900';
    if (ratio < 0.75) return 'bg-pink-400 text-white';
    return 'bg-halo-primary text-white font-bold';
  };

  return html`
    <div className="overflow-x-auto">
      <table className="w-full text-[11px] border-separate border-spacing-1">
        <thead>
          <tr>
            <th className="text-left text-gray-500 font-semibold px-1">Hari</th>
            ${buckets.map((b) => html`<th key=${b} className="text-center text-gray-500 font-semibold">${b}</th>`)}
          </tr>
        </thead>
        <tbody>
          ${(heatmap || []).map(
            (row) => html`
              <tr key=${row.day}>
                <td className="font-bold text-gray-700 px-1">${row.day}</td>
                ${row.buckets.map(
                  (cell, idx) => html`
                    <td
                      key=${idx}
                      title=${`${row.day} ${cell.label}: ${cell.count} aktivitas`}
                      className=${`text-center py-1.5 rounded-md ${getBg(cell.count)}`}
                    >
                      ${cell.count}
                    </td>
                  `
                )}
              </tr>
            `
          )}
        </tbody>
      </table>
    </div>
  `;
}

export function CohortHeatmap({ cohorts }) {
  const getBg = (pct) => {
    if (pct >= 80) return 'bg-halo-emerald text-white font-bold';
    if (pct >= 50) return 'bg-emerald-500 text-white font-semibold';
    if (pct >= 30) return 'bg-emerald-200 text-emerald-950';
    if (pct >= 15) return 'bg-emerald-100 text-emerald-900';
    return 'bg-gray-100 text-gray-600';
  };

  return html`
    <div className="overflow-x-auto">
      <table className="w-full text-xs border-separate border-spacing-1">
        <thead>
          <tr className="text-gray-500">
            <th className="text-left px-2 py-1">Cohort</th>
            <th className="text-center px-2 py-1">Users</th>
            ${[0, 1, 2, 3, 4, 5].map((m) => html`<th key=${m} className="text-center px-2 py-1">Bulan +${m}</th>`)}
          </tr>
        </thead>
        <tbody>
          ${(cohorts || []).map(
            (c) => html`
              <tr key=${c.cohortMonth}>
                <td className="font-bold text-gray-800 px-2 py-1 whitespace-nowrap">${c.cohortMonth}</td>
                <td className="text-center text-gray-600 font-semibold">${c.size}</td>
                ${[0, 1, 2, 3, 4, 5].map((idx) => {
                  const cell = c.retention[idx];
                  if (!cell) return html`<td key=${idx} className="bg-gray-50 rounded-md"></td>`;
                  return html`
                    <td key=${idx} title=${`${cell.count} dari ${c.size} user aktif`} className=${`text-center py-1.5 px-2 rounded-md ${getBg(cell.pct)}`}>
                      ${cell.pct}%
                    </td>
                  `;
                })}
              </tr>
            `
          )}
        </tbody>
      </table>
    </div>
  `;
}

export function RfmScatterPlot({ points }) {
  const width = 460;
  const height = 200;
  const padL = 48;
  const padB = 26;
  const padT = 14;
  const padR = 16;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;

  const list = points || [];
  const maxFreq = Math.max(...list.map((p) => p.frequency), 5);
  const maxMon = Math.max(...list.map((p) => p.monetary), 100000);

  const colorMap = {
    'High-Frequency Users': '#E0004D',
    'Active Users': '#0A7143',
    'Returning Users': '#2563EB',
    'New Users': '#F59E0B',
    'Inactive Users': '#9CA3AF',
  };

  return html`
    <svg viewBox=${`0 0 ${width} ${height}`} className="w-full h-auto">
      <line x1=${padL} y1=${padT} x2=${padL} y2=${height - padB} stroke="#D1D5DB" />
      <line x1=${padL} y1=${height - padB} x2=${width - padR} y2=${height - padB} stroke="#D1D5DB" />
      <text x=${padL + plotW / 2} y=${height - 5} textAnchor="middle" fontSize="10" fill="#6B7280">Frequency (Jumlah Transaksi)</text>
      <text x="12" y=${padT + plotH / 2} textAnchor="middle" fontSize="10" fill="#6B7280" transform=${`rotate(-90 12 ${padT + plotH / 2})`}>Monetary (Rp)</text>

      ${list.map((p, idx) => {
        const cx = padL + (p.frequency / maxFreq) * plotW;
        const cy = padT + plotH - (p.monetary / maxMon) * plotH;
        return html`
          <circle
            key=${idx}
            cx=${cx}
            cy=${cy}
            r="5"
            fill=${colorMap[p.segment] || '#6B7280'}
            opacity="0.85"
          >
            <title>${`${p.id} (${p.segment}): ${p.frequency}x transaksi, Rp${Number(p.monetary).toLocaleString('id-ID')}, Recency ${p.recency} hari`}</title>
          </circle>
        `;
      })}
    </svg>
  `;
}

export function HealthGauge({ score = 0, label = 'Skor Kesehatan', subtitle = '', color = '#E0004D' }) {
  const clamped = Math.max(0, Math.min(100, Number(score || 0)));
  const radius = 56;
  const halfCirc = Math.PI * radius;
  const dash = (clamped / 100) * halfCirc;

  return html`
    <div className="flex flex-col items-center justify-center">
      <div className="relative w-44 h-24 overflow-hidden">
        <svg viewBox="0 0 140 80" className="w-full h-full">
          <path d="M 14 70 A 56 56 0 0 1 126 70" fill="none" stroke="#E5E7EB" strokeWidth="14" strokeLinecap="round" />
          <path
            d="M 14 70 A 56 56 0 0 1 126 70"
            fill="none"
            stroke=${color}
            strokeWidth="14"
            strokeLinecap="round"
            strokeDasharray=${`${dash} ${halfCirc}`}
          />
        </svg>
        <div className="absolute inset-x-0 bottom-0 flex flex-col items-center">
          <span className="text-2xl font-extrabold text-gray-900 leading-none">${clamped}</span>
          <span className="text-[10px] font-bold text-gray-400 uppercase mt-0.5">/ 100</span>
        </div>
      </div>
      <div className="text-xs font-bold text-gray-800 mt-2 text-center">${label}</div>
      ${subtitle && html`<div className="text-[11px] text-gray-500 text-center mt-0.5">${subtitle}</div>`}
    </div>
  `;
}

export function BmiZoneMeter({ bmi = 21.0, category = 'Ideal', heightCm = 165, weightKg = 60 }) {
  const clamped = Math.max(14, Math.min(36, Number(bmi || 21)));
  const pct = ((clamped - 14) / (36 - 14)) * 100;

  return html`
    <div className="space-y-3">
      <div className="flex items-end justify-between">
        <div>
          <div className="text-2xl font-extrabold text-halo-primary">${bmi} <span className="text-xs font-bold text-gray-500">kg/m²</span></div>
          <div className="text-xs text-gray-500">${heightCm} cm • ${weightKg} kg</div>
        </div>
        <span className=${`px-3 py-1 rounded-full text-xs font-bold ${
          category === 'Ideal' ? 'bg-emerald-50 text-emerald-700' : category === 'Kurang' ? 'bg-blue-50 text-blue-700' : 'bg-amber-50 text-amber-800'
        }`}>
          ${category}
        </span>
      </div>

      <div className="relative pt-3 pb-1">
        <div className="h-3 rounded-full overflow-hidden flex">
          <div className="bg-sky-400" style=${{ width: '20.5%' }} title="Kurang (<18.5)"></div>
          <div className="bg-emerald-500" style=${{ width: '29.5%' }} title="Ideal (18.5–24.9)"></div>
          <div className="bg-amber-400" style=${{ width: '22.7%' }} title="Berlebih (25–29.9)"></div>
          <div className="bg-red-500" style=${{ width: '27.3%' }} title="Obesitas (>=30)"></div>
        </div>
        <div
          className="absolute top-1 -translate-x-1/2 flex flex-col items-center transition-all"
          style=${{ left: `${pct}%` }}
        >
          <span className="w-3.5 h-3.5 rounded-full bg-gray-900 border-2 border-white shadow"></span>
        </div>
      </div>

      <div className="flex justify-between text-[10px] font-semibold text-gray-400">
        <span>&lt;18.5 Kurang</span>
        <span className="text-emerald-700">18.5–24.9 Ideal</span>
        <span>25–29.9 Berlebih</span>
        <span>30+ Obesitas</span>
      </div>
    </div>
  `;
}

export function SvgBarChart({ data, labelKey = 'label', valueKey = 'value', color = '#E0004D', valueFormatter = (v) => v, height = 200 }) {
  const [hoverIdx, setHoverIdx] = useState(null);
  if (!data || data.length === 0) {
    return html`<div className="py-10 text-center text-xs text-gray-400">Belum ada data pada periode ini.</div>`;
  }

  const width = 520;
  const padL = 52;
  const padR = 16;
  const padT = 18;
  const padB = 30;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;

  const maxVal = Math.max(...data.map((d) => Number(d[valueKey] || 0)), 1);
  const slotW = plotW / data.length;
  const barW = Math.min(42, Math.max(14, slotW * 0.58));

  return html`
    <div className="space-y-2">
      <div className="w-full overflow-x-auto">
        <svg viewBox=${`0 0 ${width} ${height}`} className="w-full min-w-[360px] h-auto">
          ${[0, 0.5, 1].map((ratio) => {
            const y = padT + plotH - ratio * plotH;
            const val = Math.round(maxVal * ratio);
            return html`
              <g key=${ratio}>
                <line x1=${padL} y1=${y} x2=${width - padR} y2=${y} stroke="#E5E7EB" strokeDasharray="3 3" />
                <text x=${padL - 8} y=${y + 4} textAnchor="end" fontSize="10" fill="#6B7280">
                  ${val >= 1000000 ? (val / 1000000).toFixed(1) + 'jt' : val >= 1000 ? (val / 1000).toFixed(0) + 'rb' : val}
                </text>
              </g>
            `;
          })}

          ${data.map((d, i) => {
            const val = Number(d[valueKey] || 0);
            const h = Math.max(3, (val / maxVal) * plotH);
            const x = padL + i * slotW + (slotW - barW) / 2;
            const y = padT + plotH - h;
            return html`
              <g
                key=${i}
                className="cursor-pointer"
                onMouseEnter=${() => setHoverIdx(i)}
                onMouseLeave=${() => setHoverIdx(null)}
              >
                <rect
                  x=${x}
                  y=${y}
                  width=${barW}
                  height=${h}
                  rx="6"
                  fill=${color}
                  opacity=${hoverIdx === null || hoverIdx === i ? 0.92 : 0.45}
                />
                <text x=${x + barW / 2} y=${height - 8} textAnchor="middle" fontSize="10" fill="#6B7280">
                  ${d[labelKey]}
                </text>
              </g>
            `;
          })}
        </svg>
      </div>

      ${hoverIdx !== null && data[hoverIdx] &&
      html`
        <div className="px-3 py-1.5 rounded-xl bg-gray-900 text-white text-xs flex items-center justify-between">
          <span className="font-bold">${data[hoverIdx][labelKey]}</span>
          <span><strong>${valueFormatter(data[hoverIdx][valueKey] || 0)}</strong></span>
        </div>
      `}
    </div>
  `;
}
