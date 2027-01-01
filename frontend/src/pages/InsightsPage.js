import React, { useState, useEffect, useCallback } from 'https://esm.sh/react@18.3.1';
import { html } from '../utils/html.js';
import { api } from '../api/client.js';
import { useApp } from '../context/AppContext.js';
import { formatRupiah } from '../utils/format.js';
import {
  KpiCard,
  ChartCard,
  SvgLineChart,
  SvgBarChart,
  SvgDonutChart,
  HorizontalRankChart,
  ActivityHeatmap,
  HealthGauge,
  BmiZoneMeter,
} from '../components/BiCharts.js?v=20261225';

function formatKpiVal(kpi) {
  if (kpi.format === 'rupiah') return formatRupiah(kpi.value);
  return kpi.value;
}

export function InsightsPage({ embedded = false }) {
  const { user, navigate, showToast } = useApp();
  const [period, setPeriod] = useState('all'); // all | 6m | 3m
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const loadAnalytics = useCallback(async (p) => {
    setLoading(true);
    setError('');
    try {
      const res = await api.get(`/api/analytics/me?period=${p}`);
      setData(res.analytics);
    } catch (err) {
      setError(err.message || 'Gagal memuat visualisasi data personal.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAnalytics(period);
  }, [period, loadAnalytics]);

  const handleExportJson = () => {
    if (!data) return;
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `halodoc_analitik_${data.role}_${period}.json`;
    a.click();
    URL.revokeObjectURL(url);
    showToast('Ringkasan visualisasi personal berhasil diunduh (JSON).');
  };

  const periodLabel = period === 'all' ? 'Semua Periode' : period === '6m' ? '6 Bulan Terakhir' : '3 Bulan Terakhir';

  const headerTitle =
    user.peran === 'pasien'
      ? `Analitik Kesehatan Personal — ${user.nama}`
      : user.peran === 'dokter'
      ? `Analitik Praktik Klinis — ${user.nama}`
      : user.peran === 'mitra'
      ? `Analitik Kinerja Mitra — ${user.mitra?.nama_mitra || user.nama}`
      : `Analitik Aktivitas Admin — ${user.nama}`;

  return html`
    <div className=${embedded ? 'space-y-6' : 'pb-12 space-y-6'}>
      ${!embedded &&
      html`
        <section className="bg-gradient-to-r from-[#E0004D] via-[#B8004B] to-[#6B2172] text-white pt-7 pb-10 px-4 sm:px-6">
          <div className="max-w-7xl mx-auto flex flex-col md:flex-row md:items-center justify-between gap-4">
            <div className="space-y-1.5">
              <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-white/15 text-xs font-bold">
                📊 Visualisasi Data Terpersonalisasi • Peran: ${user.peran.toUpperCase()}
              </span>
              <h1 className="text-2xl sm:text-3xl font-extrabold">${headerTitle}</h1>
              <p className="text-xs sm:text-sm text-pink-100">
                Seluruh grafik, skor, dan insight dihitung langsung (real-time SQL) khusus dari riwayat akun Anda di database Halodoc MMIS.
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div className="inline-flex bg-white/15 p-1 rounded-xl gap-1">
                ${[
                  { id: 'all', label: 'Semua' },
                  { id: '6m', label: '6 Bln' },
                  { id: '3m', label: '3 Bln' },
                ].map(
                  (p) => html`
                    <button
                      key=${p.id}
                      onClick=${() => setPeriod(p.id)}
                      className=${`px-3 py-1.5 rounded-lg text-xs font-bold transition-colors ${
                        period === p.id ? 'bg-white text-halo-primary' : 'text-white hover:bg-white/10'
                      }`}
                    >
                      ${p.label}
                    </button>
                  `
                )}
              </div>
              <button onClick=${handleExportJson} className="px-3.5 py-2 rounded-xl bg-white/15 hover:bg-white/25 text-white text-xs font-bold">
                ⬇ Ekspor JSON
              </button>
            </div>
          </div>
        </section>
      `}

      <div className=${embedded ? 'space-y-6' : 'max-w-7xl mx-auto px-4 sm:px-6 space-y-6'}>
        ${embedded &&
        html`
          <div className="flex flex-wrap items-center justify-between gap-3 bg-white p-4 rounded-2xl border border-gray-200 shadow-halo-card">
            <div>
              <h2 className="font-extrabold text-base text-gray-900">📊 ${headerTitle}</h2>
              <p className="text-xs text-gray-500">Visualisasi personal real-time khusus data Anda</p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              ${['all', '6m', '3m'].map(
                (p) => html`
                  <button
                    key=${p}
                    onClick=${() => setPeriod(p)}
                    className=${`px-3 py-1.5 rounded-xl text-xs font-bold border ${
                      period === p ? 'border-halo-primary bg-halo-primary text-white' : 'border-gray-200 bg-gray-50 text-gray-700'
                    }`}
                  >
                    ${p === 'all' ? 'Semua' : p === '6m' ? '6 Bulan' : '3 Bulan'}
                  </button>
                `
              )}
              <button onClick=${handleExportJson} className="px-3 py-1.5 rounded-xl border border-gray-200 bg-white hover:bg-gray-50 text-gray-700 text-xs font-bold">
                ⬇ Ekspor JSON
              </button>
            </div>
          </div>
        `}

        ${loading && !data
          ? html`<div className="bg-white rounded-2xl p-12 text-center text-sm text-gray-500 border border-gray-200">Menyusun visualisasi data personal Anda...</div>`
          : error
          ? html`<div className="bg-red-50 border border-red-200 text-red-700 p-5 rounded-2xl text-sm font-semibold">${error}</div>`
          : data &&
            html`
              <!-- KPI Row -->
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
                ${data.kpis.map(
                  (k) => html`<${KpiCard} key=${k.id} title=${k.title} value=${formatKpiVal(k)} subtitle=${k.subtitle} />`
                )}
              </div>

              <!-- Personalized Insights Strip -->
              <div className="bg-gradient-to-r from-[#FFF5F8] to-[#F0F9FA] rounded-2xl p-5 border border-pink-100 space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="font-extrabold text-sm text-gray-900">💡 Ringkasan Insight Khusus untuk Anda (${periodLabel})</h3>
                  ${data.role === 'pasien' &&
                  html`
                    <button onClick=${() => navigate('predictions')} className="text-xs font-bold text-halo-primary hover:underline">
                      Jalankan Prediksi AI →
                    </button>
                  `}
                  ${data.role === 'admin' &&
                  html`
                    <button onClick=${() => navigate('portal')} className="text-xs font-bold text-halo-primary hover:underline">
                      Buka Full BI Platform →
                    </button>
                  `}
                </div>
                <ul className="space-y-1.5 text-xs sm:text-sm text-gray-700 list-disc pl-5">
                  ${data.insights.map((txt, idx) => html`<li key=${idx}>${txt}</li>`)}
                </ul>
              </div>

              <!-- ===================== PASIEN PERSONALIZED VISUALIZATIONS ===================== -->
              ${data.role === 'pasien' &&
              html`
                <div className="space-y-6">
                  <!-- Row 1: Wellness Gauge + BMI Zone Meter + Adherence -->
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
                    <${ChartCard} title="Skor Kesehatan & Kepatuhan" subtitle="Gabungan BMI, obat, preventif & RME">
                      <${HealthGauge}
                        score=${data.wellnessScore}
                        label=${data.wellnessScore >= 75 ? 'Sangat Baik' : data.wellnessScore >= 50 ? 'Cukup Baik' : 'Perlu Perhatian'}
                        subtitle="Dihitung dari profil & aktivitas DB Anda"
                        color=${data.wellnessScore >= 75 ? '#0A7143' : data.wellnessScore >= 50 ? '#E0004D' : '#D97706'}
                      />
                    <//>

                    <${ChartCard} title="Zona BMI Personal" subtitle="Posisi BMI Anda pada skala WHO">
                      <${BmiZoneMeter}
                        bmi=${data.bmi.value}
                        category=${data.bmi.category}
                        heightCm=${data.bmi.heightCm}
                        weightKg=${data.bmi.weightKg}
                      />
                    <//>

                    <${ChartCard} title="Kepatuhan Pengingat Obat" subtitle="Status jadwal minum obat harian">
                      <${HealthGauge}
                        score=${data.adherencePct}
                        label="Tingkat Kepatuhan Obat"
                        subtitle="Kelola jadwal di menu Riwayat & Profil"
                        color="#6B2172"
                      />
                    <//>
                  </div>

                  <!-- Row 2: Monthly Spending Trend + Spending Breakdown Donut -->
                  <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
                    <${ChartCard} title="Tren Pengeluaran Kesehatan Anda" subtitle="Perbandingan bulanan Konsultasi, Obat, dan Lab" period=${periodLabel}>
                      <${SvgBarChart}
                        data=${data.monthlySeries}
                        labelKey="label"
                        valueKey="spend"
                        color="#E0004D"
                        valueFormatter=${formatRupiah}
                      />
                    <//>

                    <${ChartCard} title="Komposisi Pengeluaran per Layanan" subtitle="Proporsi biaya kesehatan Anda" period=${periodLabel}>
                      <${SvgDonutChart}
                        items=${data.spendingBreakdown}
                        labelKey="category"
                        valueKey="amount"
                        colors=${['#E0004D', '#6B2172', '#0A7143']}
                        valueFormatter=${formatRupiah}
                      />
                    <//>
                  </div>

                  <!-- Row 3: Personal Activity Multi-Line + Top Diagnoses & Medicines -->
                  <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
                    <${ChartCard} title="Frekuensi Pemakaian Layanan Anda" subtitle="Jumlah konsultasi, pesanan obat & lab per bulan" period=${periodLabel}>
                      <${SvgLineChart}
                        data=${data.monthlySeries}
                        series=${[
                          { key: 'consult_cnt', label: 'Konsultasi', color: '#E0004D' },
                          { key: 'obat_cnt', label: 'Pesanan Obat', color: '#6B2172' },
                          { key: 'lab_cnt', label: 'Lab & Homecare', color: '#0A7143' },
                        ]}
                      />
                    <//>

                    <${ChartCard} title="Riwayat Obat Diresepkan & Spesialis Favorit" subtitle="Dari entri_rme & item_resep Anda">
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                        <div>
                          <div className="text-xs font-bold text-gray-600 mb-2">Obat Paling Sering Diresepkan</div>
                          <${HorizontalRankChart}
                            items=${data.topMedicines}
                            labelKey="name"
                            valueKey="units"
                            color="#0A7143"
                            valueFormatter=${(v) => `${v} unit`}
                          />
                        </div>
                        <div>
                          <div className="text-xs font-bold text-gray-600 mb-2">Diagnosis RME (ICD-10)</div>
                          <${HorizontalRankChart}
                            items=${data.topDiagnoses}
                            labelKey="code"
                            valueKey="count"
                            color="#6B2172"
                            valueFormatter=${(v) => `${v}x`}
                          />
                        </div>
                      </div>
                    <//>
                  </div>

                  <!-- Row 4: AI Prediction Trend + Personal Activity Heatmap -->
                  <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
                    <${ChartCard}
                      title="Tren Skor Prediksi Kesehatan AI Anda"
                      subtitle="Riwayat skor dari modul Prediksi Gejala & Kardiometabolik"
                      rightSlot=${html`<button onClick=${() => navigate('predictions')} className="text-xs font-bold text-halo-primary hover:underline">+ Analisis Baru</button>`}
                    >
                      ${data.predictionTrend.length === 0
                        ? html`<div className="py-10 text-center text-xs text-gray-400">Belum ada riwayat prediksi AI. Jalankan cek gejala atau risiko kardiometabolik untuk melihat tren.</div>`
                        : html`
                            <${SvgLineChart}
                              data=${data.predictionTrend}
                              valueFormatter=${(v) => `${v}/100`}
                              series=${[{ key: 'score', label: 'Skor Risiko AI', color: '#E0004D' }]}
                            />
                          `}
                    <//>

                    <${ChartCard} title="Pola Jam & Hari Aktivitas Kesehatan Anda" subtitle="Kapan Anda paling sering berkonsultasi atau memesan layanan">
                      <${ActivityHeatmap} heatmap=${data.activityHeatmap} />
                    <//>
                  </div>
                </div>
              `}

              <!-- ===================== DOKTER PERSONALIZED VISUALIZATIONS ===================== -->
              ${data.role === 'dokter' &&
              html`
                <div className="space-y-6">
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
                    <${ChartCard} title="Skor Performa Klinis" subtitle=${data.specialty}>
                      <${HealthGauge} score=${data.performanceScore} label="Indeks Kualitas Layanan" subtitle=${`Rating rata-rata ★ ${data.avgRating}/5`} color="#0A7143" />
                    <//>
                    <${ChartCard} title="Utilisasi Jadwal Praktik" subtitle="Rasio slot terpesan terhadap total slot Anda">
                      <${HealthGauge} score=${data.slotUtilizationPct} label="Okupansi Jadwal" subtitle="Kelola slot 15 menit di Dasbor Dokter" color="#6B2172" />
                    <//>
                    <${ChartCard} title="Distribusi Mode Konsultasi" subtitle="Chat vs Video vs Audio Anda">
                      <${SvgDonutChart} items=${data.modeBreakdown} labelKey="mode" valueKey="count" colors=${['#E0004D', '#2563EB', '#0A7143']} valueFormatter=${(v) => `${v} sesi`} />
                    <//>
                  </div>

                  <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
                    <${ChartCard} title="Tren Pendapatan Praktik Bulanan" period=${periodLabel}>
                      <${SvgBarChart} data=${data.monthlySeries} labelKey="label" valueKey="earnings" color="#E0004D" valueFormatter=${formatRupiah} />
                    <//>
                    <${ChartCard} title="Tren Jumlah Sesi Konsultasi Anda" period=${periodLabel}>
                      <${SvgLineChart} data=${data.monthlySeries} series=${[{ key: 'sessions', label: 'Jumlah Sesi', color: '#6B2172' }]} />
                    <//>
                  </div>

                  <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
                    <${ChartCard} title="Top Diagnosis ICD-10 yang Anda Tangani" subtitle="Dari tabel entri_rme Anda">
                      <${HorizontalRankChart} items=${data.topDiagnoses} labelKey="code" valueKey="count" color="#E0004D" valueFormatter=${(v) => `${v} kasus`} />
                    <//>
                    <${ChartCard} title="Distribusi Rating Pasien Anda" subtitle="Dari tabel ulasan">
                      <${HorizontalRankChart} items=${data.ratingDistribution} labelKey="label" valueKey="count" color="#F59E0B" valueFormatter=${(v) => `${v} ulasan`} />
                    <//>
                  </div>

                  <${ChartCard} title="Heatmap Jam Tersibuk Praktik Anda" subtitle="Membantu Anda menentukan penambahan slot jadwal praktik">
                    <${ActivityHeatmap} heatmap=${data.activityHeatmap} />
                  <//>
                </div>
              `}

              <!-- ===================== MITRA (APOTEK / LAB) PERSONALIZED VISUALIZATIONS ===================== -->
              ${data.role === 'mitra' &&
              html`
                <div className="space-y-6">
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
                    <${ChartCard} title="Skor Kinerja Operasional" subtitle=${data.ownerName}>
                      <${HealthGauge} score=${data.performanceScore} label="Skor SLA Mitra" subtitle=${`Fulfillment: ${data.fulfillmentRatePct}%`} color="#0A7143" />
                    <//>
                    <${ChartCard} title="Komposisi Status Pesanan" subtitle="Distribusi status pesanan Anda">
                      <${SvgDonutChart} items=${data.statusBreakdown} labelKey="status" valueKey="count" colors=${['#0A7143', '#2563EB', '#F59E0B', '#E0004D', '#6B2172']} valueFormatter=${(v) => `${v} order`} />
                    <//>
                    <${ChartCard} title=${data.mitraType === 'apotek' ? 'Obat Terbanyak Diproses' : 'Jenis Tes Lab Terbanyak'} subtitle="Khusus unit mitra Anda">
                      <${HorizontalRankChart} items=${data.topItems} labelKey="name" valueKey="count" color="#6B2172" valueFormatter=${(v) => `${v}`} />
                    <//>
                  </div>

                  <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
                    <${ChartCard} title="Tren Omzet Bulanan (GTV)" period=${periodLabel}>
                      <${SvgBarChart} data=${data.monthlySeries} labelKey="label" valueKey="gtv" color="#6B2172" valueFormatter=${formatRupiah} />
                    <//>
                    <${ChartCard} title="Tren Volume Pesanan Bulanan" period=${periodLabel}>
                      <${SvgLineChart} data=${data.monthlySeries} series=${[{ key: 'orders', label: 'Jumlah Pesanan', color: '#E0004D' }]} />
                    <//>
                  </div>

                  <${ChartCard} title="Heatmap Jam Masuk Pesanan Mitra Anda">
                    <${ActivityHeatmap} heatmap=${data.activityHeatmap} />
                  <//>
                </div>
              `}

              <!-- ===================== ADMIN PERSONALIZED VISUALIZATIONS ===================== -->
              ${data.role === 'admin' &&
              html`
                <div className="space-y-6">
                  <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
                    <${ChartCard} title="Distribusi Aksi Audit Anda" subtitle="Tercatat pada jejak_audit atas nama akun Anda">
                      <${SvgDonutChart} items=${data.actionBreakdown} labelKey="action" valueKey="count" colors=${['#E0004D', '#6B2172', '#0A7143', '#2563EB', '#F59E0B']} valueFormatter=${(v) => `${v} aksi`} />
                    <//>
                    <${ChartCard} title="Ringkasan Tren GTV Platform" period=${periodLabel}>
                      <${SvgBarChart} data=${data.monthlySeries} labelKey="label" valueKey="gtv" color="#E0004D" valueFormatter=${formatRupiah} />
                    <//>
                  </div>
                  <${ChartCard} title="Pola Jam Aktivitas Administrasi Anda">
                    <${ActivityHeatmap} heatmap=${data.activityHeatmap} />
                  <//>
                </div>
              `}
            `}
      </div>
    </div>
  `;
}
