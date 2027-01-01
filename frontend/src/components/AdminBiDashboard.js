import React, { useState, useEffect, useMemo, useCallback } from 'https://esm.sh/react@18.3.1';
import { html } from '../utils/html.js';
import { api } from '../api/client.js';
import { formatRupiah } from '../utils/format.js';
import {
  KpiCard,
  ChartCard,
  SvgLineChart,
  HorizontalRankChart,
  SvgDonutChart,
  ActivityHeatmap,
  CohortHeatmap,
  RfmScatterPlot,
} from './BiCharts.js';

const DEFAULT_FILTERS = {
  dateRange: 'all',
  serviceType: 'all',
  specialty: 'all',
  status: 'all',
  search: '',
};

export function AdminBiDashboard({ showToast }) {
  const [biTab, setBiTab] = useState('executive');
  const [filters, setFilters] = useState(DEFAULT_FILTERS);
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [drillDown, setDrillDown] = useState(null);
  const [tableSort, setTableSort] = useState({ key: 'date', dir: 'desc' });
  const [tablePage, setTablePage] = useState(1);

  const loadReport = useCallback(async (f) => {
    setLoading(true);
    setError('');
    try {
      const qs = new URLSearchParams(f).toString();
      const data = await api.get(`/api/admin/bi/report?${qs}`);
      setReport(data);
    } catch (err) {
      setError(err.message || 'Gagal memuat laporan BI dari database.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadReport(filters);
  }, [filters, loadReport]);

  const updateFilter = (key, val) => {
    setFilters((prev) => ({ ...prev, [key]: val }));
    setTablePage(1);
  };

  const resetFilters = () => {
    setFilters(DEFAULT_FILTERS);
    setTablePage(1);
    showToast && showToast('Filter analitik direset ke semua periode');
  };

  const openDrillDown = (title, predicate) => {
    setDrillDown({ title, predicate });
    setTablePage(1);
  };

  const drillRows = useMemo(() => {
    if (!drillDown || !report) return [];
    const base = report.filteredTransactions.filter(drillDown.predicate);
    return [...base].sort((a, b) => {
      const av = a[tableSort.key] ?? '';
      const bv = b[tableSort.key] ?? '';
      if (av === bv) return 0;
      const cmp = av > bv ? 1 : -1;
      return tableSort.dir === 'asc' ? cmp : -cmp;
    });
  }, [drillDown, report, tableSort]);

  const pageSize = 8;
  const totalPages = Math.max(1, Math.ceil(drillRows.length / pageSize));
  const pagedRows = drillRows.slice((tablePage - 1) * pageSize, tablePage * pageSize);

  const handleExportCsv = () => {
    const qs = new URLSearchParams(filters).toString();
    window.open(`/api/admin/bi/export.csv?${qs}`, '_blank');
    showToast && showToast('Mengunduh laporan BI dalam format CSV...');
  };

  const handleExportPdf = () => {
    const qs = new URLSearchParams(filters).toString();
    window.open(`/api/admin/bi/export.pdf?${qs}`, '_blank');
    showToast && showToast('Mengunduh laporan operasional bulanan dalam format PDF (FR-12.10)...');
  };

  if (loading && !report) {
    return html`<div className="bg-white rounded-2xl p-10 text-center text-sm text-gray-500 border border-gray-200">Menghitung analitik Business Intelligence dari database...</div>`;
  }
  if (error) {
    return html`<div className="bg-red-50 border border-red-200 text-red-700 p-5 rounded-2xl text-sm font-semibold">${error}</div>`;
  }
  if (!report) return null;

  const topSpec = report.specialtyBreakdown[0];
  const topProd = report.productRanking[0];
  const periodLabel = filters.dateRange === 'all' ? 'Seluruh Periode DB' : filters.dateRange === '3m' ? '3 Bulan Terakhir' : filters.dateRange === 'latest' ? 'Bulan Terbaru' : 'Bulan Sebelumnya';

  return html`
    <div className="space-y-6">
      <!-- Header -->
      <div className="bg-white rounded-2xl p-5 border border-gray-200 shadow-halo-card flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <span className="px-2.5 py-0.5 rounded-full bg-halo-primarySoft text-halo-primary text-[11px] font-bold">Live SQL Healthcare BI</span>
            <span className="text-xs text-gray-400">Diperbarui: ${report.metadata.lastUpdated}</span>
          </div>
          <h2 className="text-xl font-extrabold text-gray-900 mt-1">Halodoc MMIS Business Intelligence Dashboard</h2>
          <p className="text-xs text-gray-500 mt-0.5">${report.metadata.sourceNote}</p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button onClick=${handleExportPdf} className="px-3.5 py-2 rounded-xl bg-halo-primary text-white hover:bg-halo-primaryHover text-xs font-bold">
            📄 Export PDF (FR-12.10)
          </button>
          <button onClick=${handleExportCsv} className="px-3.5 py-2 rounded-xl border border-gray-300 bg-white hover:bg-gray-50 text-xs font-bold text-gray-700">
            ⬇ Export CSV (${report.filteredTransactions.length})
          </button>
          <button onClick=${resetFilters} className="px-3.5 py-2 rounded-xl bg-halo-primarySoft text-halo-primary hover:bg-pink-100 text-xs font-bold">
            ↺ Reset Filter
          </button>
        </div>
      </div>

      <!-- Filter Bar -->
      <div className="bg-white rounded-2xl p-4 border border-gray-200 shadow-halo-card grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-2.5">
        <select aria-label="Periode" value=${filters.dateRange} onChange=${(e) => updateFilter('dateRange', e.target.value)} className="border border-gray-200 rounded-xl px-2.5 py-2 text-xs font-semibold bg-gray-50">
          <option value="all">Semua Periode</option>
          <option value="3m">3 Bulan Terakhir</option>
          <option value="latest">Bulan Terbaru</option>
          <option value="prev">Bulan Sebelumnya</option>
        </select>

        <select aria-label="Kategori Layanan" value=${filters.serviceType} onChange=${(e) => updateFilter('serviceType', e.target.value)} className="border border-gray-200 rounded-xl px-2.5 py-2 text-xs font-semibold bg-gray-50">
          <option value="all">Semua Layanan</option>
          <option value="Konsultasi">Konsultasi</option>
          <option value="Obat">Obat (Toko Kesehatan)</option>
          <option value="Lab & Homecare">Lab & Homecare</option>
        </select>

        <select aria-label="Spesialisasi" value=${filters.specialty} onChange=${(e) => updateFilter('specialty', e.target.value)} className="border border-gray-200 rounded-xl px-2.5 py-2 text-xs font-semibold bg-gray-50">
          <option value="all">Semua Spesialisasi</option>
          ${(report.metadata.specialties || []).map((sp) => html`<option key=${sp} value=${sp}>${sp}</option>`)}
        </select>

        <select aria-label="Status" value=${filters.status} onChange=${(e) => updateFilter('status', e.target.value)} className="border border-gray-200 rounded-xl px-2.5 py-2 text-xs font-semibold bg-gray-50">
          <option value="all">Semua Status</option>
          <option value="Selesai">Selesai</option>
          <option value="Refund">Refund</option>
          <option value="Gagal Bayar">Gagal Bayar</option>
        </select>

        <input
          type="text"
          value=${filters.search}
          onChange=${(e) => updateFilter('search', e.target.value)}
          placeholder="Cari pasien / dokter / apotek..."
          className="border border-gray-200 rounded-xl px-3 py-2 text-xs bg-white focus:outline-none focus:ring-2 focus:ring-halo-primary"
        />
      </div>

      <!-- BI Sub-tabs -->
      <div className="flex gap-2 overflow-x-auto no-scrollbar pb-1">
        ${[
          { id: 'executive', label: '📊 Executive & Revenue' },
          { id: 'behavior', label: '👥 User Behavior & RFM' },
          { id: 'doctor', label: '🩺 Doctor & Consultation' },
          { id: 'pharmacy', label: '💊 Pharmacy & Inventory' },
          { id: 'retention', label: '🔄 Retention, Cohort & Forecast' },
        ].map(
          (t) => html`
            <button
              key=${t.id}
              onClick=${() => setBiTab(t.id)}
              className=${`px-4 py-2 rounded-xl text-xs font-bold whitespace-nowrap border transition-colors ${
                biTab === t.id ? 'border-halo-primary bg-halo-primary text-white shadow-sm' : 'border-gray-200 bg-white text-gray-700 hover:bg-gray-50'
              }`}
            >
              ${t.label}
            </button>
          `
        )}
      </div>

      ${biTab === 'executive' &&
      html`
        <div className="space-y-6">
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <${KpiCard} title="Total Registered Patients" value=${report.kpis.totalRegisteredUsers} subtitle="Terdaftar di tabel pasien" onClick=${() => setBiTab('behavior')} />
            <${KpiCard} title="Active Patients" value=${report.kpis.activeUsers} subtitle="Bertransaksi sukses" onClick=${() => setBiTab('behavior')} />
            <${KpiCard} title="Total Transactions" value=${report.kpis.totalTransactions} subtitle=${`Success rate ${report.kpis.successRate}%`} onClick=${() => openDrillDown('Semua Transaksi Terfilter', () => true)} />
            <${KpiCard} title="Platform Revenue (Net)" value=${formatRupiah(report.kpis.totalRevenue)} subtitle=${`GTV: ${formatRupiah(report.kpis.gtv)}`} onClick=${() => openDrillDown('Transaksi Menghasilkan Revenue', (t) => t.platformRevenue > 0)} />
            <${KpiCard} title="Consultation Bookings" value=${report.kpis.consultationBookings} subtitle="Drill-down konsultasi" onClick=${() => openDrillDown('Detail Konsultasi', (t) => t.serviceType === 'Konsultasi')} />
            <${KpiCard} title="Medicine Orders" value=${report.kpis.medicineOrders} subtitle="Drill-down obat" onClick=${() => openDrillDown('Detail Pesanan Obat', (t) => t.serviceType === 'Obat')} />
            <${KpiCard} title="Avg Transaction Value" value=${formatRupiah(report.kpis.avgTransactionValue)} subtitle="Rata-rata GTV sukses" />
            <${KpiCard} title="Refund / Failure Rate" value=${`${report.kpis.refundRate}% / ${report.kpis.failureRate}%`} subtitle="Pengembalian / Gagal" onClick=${() => openDrillDown('Transaksi Refund / Gagal', (t) => t.status === 'Refund' || t.status === 'Gagal Bayar')} />
          </div>

          <div className="bg-gradient-to-r from-[#FFF5F8] to-[#F0F9FA] rounded-2xl p-5 border border-pink-100 space-y-2">
            <h3 className="font-bold text-sm text-gray-900">📌 Executive Summary (${periodLabel})</h3>
            <p className="text-xs sm:text-sm text-gray-700 leading-relaxed">
              Database mencatat <strong>${report.kpis.totalTransactions} transaksi</strong> dari <strong>${report.kpis.activeUsers} pasien aktif</strong> dengan Gross Transaction Value (GTV) sebesar <strong>${formatRupiah(report.kpis.gtv)}</strong> dan estimasi Net Platform Revenue <strong>${formatRupiah(report.kpis.totalRevenue)}</strong>. Spesialisasi teratas: <strong>${topSpec?.specialty || '-'}</strong>; obat paling banyak diresepkan: <strong>${topProd?.name || '-'}</strong>.
            </p>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <${ChartCard} title="Tren Platform Revenue vs GTV" subtitle="Agregasi langsung dari tabel pembayaran" period=${periodLabel}>
              <${SvgLineChart}
                data=${report.monthlySeries}
                valueFormatter=${formatRupiah}
                series=${[
                  { key: 'gtv', label: 'Gross Transaction Value (GTV)', color: '#6B2172' },
                  { key: 'revenue', label: 'Platform Revenue (Net)', color: '#E0004D' },
                ]}
              />
            <//>

            <${ChartCard} title="Kontribusi Revenue per Kategori Layanan" subtitle="Klik kategori untuk memfilter dashboard" period=${periodLabel}>
              <${SvgDonutChart}
                items=${report.serviceBreakdown}
                labelKey="service"
                valueKey="revenue"
                colors=${['#E0004D', '#6B2172', '#0A7143']}
                valueFormatter=${formatRupiah}
                onSliceClick=${(item) => updateFilter('serviceType', filters.serviceType === item.service ? 'all' : item.service)}
              />
            <//>
          </div>
        </div>
      `}

      ${biTab === 'behavior' &&
      html`
        <div className="space-y-6">
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <${KpiCard} title="Repeat Purchase Rate" value=${`${report.userBehavior.repeatPurchaseRate}%`} subtitle="Pasien ≥ 2 transaksi" />
            <${KpiCard} title="Avg Transaksi / Pasien" value=${report.userBehavior.avgTrxPerUser} subtitle="Intensitas pemakaian" />
            <${KpiCard} title="Affinity (Konsul → Obat)" value=${`${report.userBehavior.consultToMedAffinityPct}%`} subtitle=${`${report.userBehavior.bothConsultAndMed} pasien pakai keduanya`} />
            <${KpiCard} title="High Churn Risk" value=${report.userBehavior.churnHighCount} subtitle="Recency > 45 hari" />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <${ChartCard} title="Segmentasi Pengguna (RFM)" period="Live DB">
              <${SvgDonutChart}
                items=${report.segments}
                labelKey="segment"
                valueKey="count"
                colors=${['#E0004D', '#0A7143', '#2563EB', '#F59E0B', '#9CA3AF']}
                valueFormatter=${(v) => `${v} pasien`}
              />
            <//>

            <${ChartCard} title="RFM Scatter Plot (Frequency vs Monetary)" subtitle="Arahkan kursor pada titik untuk melihat detail pasien">
              <${RfmScatterPlot} points=${report.userBehavior.rfmPoints} />
            <//>
          </div>
        </div>
      `}

      ${biTab === 'doctor' &&
      html`
        <div className="space-y-6">
          <div className="grid grid-cols-2 lg:grid-cols-3 gap-4">
            <${KpiCard} title="Total Consultations" value=${report.consultStats.total} subtitle=${`Rata-rata ${report.consultStats.avgPerDoctor} / dokter`} />
            <${KpiCard} title="Completion Rate" value=${`${report.consultStats.completionRate}%`} subtitle="Sesi tuntas ke RME" />
            <${KpiCard} title="Cancellation Rate" value=${`${report.consultStats.cancellationRate}%`} subtitle="Dibatalkan" />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <${ChartCard} title="Permintaan Berdasarkan Spesialisasi" period=${periodLabel}>
              <${HorizontalRankChart}
                items=${report.specialtyBreakdown}
                labelKey="specialty"
                valueKey="count"
                secondaryKey="sharePct"
                valueFormatter=${(v) => `${v} sesi`}
                onItemClick=${(item) => openDrillDown(`Konsultasi: ${item.specialty}`, (t) => t.specialty === item.specialty)}
              />
            <//>

            <${ChartCard} title="Ranking Performa Dokter" period=${periodLabel}>
              <${HorizontalRankChart}
                items=${report.docRanking}
                labelKey="name"
                valueKey="bookings"
                secondaryKey="specialty"
                color="#6B2172"
                valueFormatter=${(v) => `${v} sesi`}
                onItemClick=${(item) => openDrillDown(`Konsultasi: ${item.name}`, (t) => t.doctorId === item.id)}
              />
            <//>
          </div>

          <${ChartCard} title="Heatmap Aktivitas Berdasarkan Hari & Jam" period=${periodLabel}>
            <${ActivityHeatmap} heatmap=${report.heatmap} />
          <//>
        </div>
      `}

      ${biTab === 'pharmacy' &&
      html`
        <div className="space-y-6">
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <${KpiCard} title="Medicine Orders" value=${report.pharmacyStats.totalOrders} subtitle=${`${report.pharmacyStats.totalUnitsSold} unit diresepkan`} />
            <${KpiCard} title="Medicine Sales (GTV)" value=${formatRupiah(report.pharmacyStats.medGtv)} subtitle=${`Net: ${formatRupiah(report.pharmacyStats.medRevenue)}`} />
            <${KpiCard} title="Average Order Value" value=${formatRupiah(report.pharmacyStats.aov)} subtitle="Rata-rata order obat" />
            <${KpiCard} title="Low / Out of Stock" value=${`${report.pharmacyStats.lowStockCount} / ${report.pharmacyStats.outOfStockCount}`} subtitle="Dari tabel produk_farmasi" />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <${ChartCard} title="Top Obat Diresepkan (item_resep)" period="Live DB">
              <${HorizontalRankChart} items=${report.productRanking} labelKey="name" valueKey="unitsSold" color="#0A7143" valueFormatter=${(v) => `${v} unit`} />
            <//>

            <${ChartCard} title="Performa Apotek Mitra (pesanan_obat)" period="Live DB">
              <${HorizontalRankChart} items=${report.apotekRanking} labelKey="name" valueKey="orders" color="#6B2172" valueFormatter=${(v) => `${v} pesanan`} />
            <//>
          </div>

          <${ChartCard} title="Status Persediaan Produk Farmasi (Real-Time Stok)">
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="bg-gray-50 text-gray-600">
                  <tr>
                    <th className="p-2">Produk</th>
                    <th className="p-2">Stok</th>
                    <th className="p-2">Turnover</th>
                    <th className="p-2">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100">
                  ${report.inventorySnapshot.map(
                    (inv) => html`
                      <tr key=${inv.id}>
                        <td className="p-2 font-semibold text-gray-800">${inv.name}</td>
                        <td className="p-2 font-bold">${inv.currentStock}</td>
                        <td className="p-2">${inv.turnoverRate}x</td>
                        <td className="p-2">
                          <span className=${`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                            inv.stockStatus === 'Out of Stock' ? 'bg-red-100 text-red-700' : inv.stockStatus === 'Low Stock' ? 'bg-amber-100 text-amber-800' : 'bg-emerald-50 text-emerald-700'
                          }`}>
                            ${inv.stockStatus}
                          </span>
                        </td>
                      </tr>
                    `
                  )}
                </tbody>
              </table>
            </div>
          <//>
        </div>
      `}

      ${biTab === 'retention' &&
      html`
        <div className="space-y-6">
          <${ChartCard} title="Cohort Retention Analysis" subtitle="Persentase pasien yang kembali bertransaksi pada bulan-bulan berikutnya">
            <${CohortHeatmap} cohorts=${report.cohorts} />
          <//>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <${ChartCard} title="Deteksi Anomali & Peringatan Operasional">
              ${report.anomalies.length === 0
                ? html`<div className="text-xs text-gray-500 py-4">Tidak ada anomali terdeteksi.</div>`
                : html`
                    <div className="space-y-2.5">
                      ${report.anomalies.map(
                        (a, i) => html`
                          <div key=${i} className=${`p-3 rounded-xl border text-xs ${a.severity === 'Warning' ? 'bg-red-50 border-red-200 text-red-900' : 'bg-amber-50 border-amber-200 text-amber-900'}`}>
                            <div className="font-bold">${a.type} • ${a.date}</div>
                            <div className="mt-0.5">${a.detail}</div>
                          </div>
                        `
                      )}
                    </div>
                  `}
            <//>

            <${ChartCard} title="Demand Forecasting (Estimated)">
              ${report.forecastNextMonth
                ? html`
                    <div className="space-y-3">
                      <div className="p-4 rounded-xl bg-purple-50 border border-purple-200 flex items-center justify-between">
                        <div>
                          <div className="text-xs font-bold text-halo-plum">${report.forecastNextMonth.label}</div>
                          <div className="text-2xl font-extrabold text-gray-900">${report.forecastNextMonth.estimatedTotal} Transaksi</div>
                          <div className="text-xs text-gray-600 mt-1">
                            Estimasi Konsultasi: ~${report.forecastNextMonth.estimatedConsult} • Obat: ~${report.forecastNextMonth.estimatedMed}
                          </div>
                        </div>
                        <span className="px-2.5 py-1 rounded-lg bg-white text-halo-plum text-[11px] font-bold border border-purple-200">Estimated</span>
                      </div>
                      <p className="text-[11px] text-gray-500">⚠️ ${report.forecastNextMonth.limitation}</p>
                    </div>
                  `
                : html`<div className="text-xs text-gray-500">Minimal 2 bulan data diperlukan untuk proyeksi.</div>`}
            <//>
          </div>
        </div>
      `}

      <!-- Drill-Down Modal -->
      ${drillDown &&
      html`
        <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4" role="dialog" aria-modal="true">
          <div className="bg-white rounded-2xl max-w-4xl w-full max-h-[85vh] flex flex-col shadow-halo-elevated overflow-hidden">
            <div className="px-5 py-4 border-b border-gray-200 flex items-center justify-between">
              <div>
                <h3 className="font-bold text-base text-gray-900">${drillDown.title}</h3>
                <p className="text-xs text-gray-500">Menampilkan ${drillRows.length} transaksi</p>
              </div>
              <button onClick=${() => setDrillDown(null)} className="w-8 h-8 rounded-full hover:bg-gray-100 font-bold">✕</button>
            </div>
            <div className="flex-1 overflow-auto p-4">
              <table className="w-full text-xs text-left">
                <thead className="bg-gray-50 text-gray-600 sticky top-0">
                  <tr>
                    ${[
                      { k: 'id', l: 'Ref' },
                      { k: 'date', l: 'Tanggal' },
                      { k: 'patientName', l: 'Pasien' },
                      { k: 'serviceType', l: 'Layanan' },
                      { k: 'itemTitle', l: 'Detail' },
                      { k: 'status', l: 'Status' },
                      { k: 'realizedGtv', l: 'GTV' },
                    ].map(
                      (col) => html`
                        <th key=${col.k} onClick=${() => setTableSort((s) => ({ key: col.k, dir: s.key === col.k && s.dir === 'desc' ? 'asc' : 'desc' }))} className="p-2.5 cursor-pointer hover:text-halo-primary select-none">
                          ${col.l} ${tableSort.key === col.k ? (tableSort.dir === 'asc' ? '↑' : '↓') : ''}
                        </th>
                      `
                    )}
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100">
                  ${pagedRows.map(
                    (r) => html`
                      <tr key=${r.id} className="hover:bg-gray-50">
                        <td className="p-2.5 font-mono text-[11px]">${r.id}</td>
                        <td className="p-2.5 whitespace-nowrap">${r.date}</td>
                        <td className="p-2.5">${r.patientName}</td>
                        <td className="p-2.5">${r.serviceType}</td>
                        <td className="p-2.5 font-semibold text-gray-800">${r.itemTitle}</td>
                        <td className="p-2.5">${r.status}</td>
                        <td className="p-2.5 font-bold text-halo-primary">${formatRupiah(r.realizedGtv)}</td>
                      </tr>
                    `
                  )}
                </tbody>
              </table>
            </div>
            <div className="px-5 py-3 border-t border-gray-200 flex items-center justify-between text-xs">
              <span>Halaman ${tablePage} dari ${totalPages}</span>
              <div className="flex gap-2">
                <button disabled=${tablePage <= 1} onClick=${() => setTablePage((p) => p - 1)} className="px-3 py-1 rounded-lg border disabled:opacity-40">Prev</button>
                <button disabled=${tablePage >= totalPages} onClick=${() => setTablePage((p) => p + 1)} className="px-3 py-1 rounded-lg border disabled:opacity-40">Next</button>
              </div>
            </div>
          </div>
        </div>
      `}
    </div>
  `;
}
