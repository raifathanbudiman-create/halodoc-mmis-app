import React, { useState, useEffect, useCallback } from 'https://esm.sh/react@18.3.1';
import { html } from '../utils/html.js';
import { api } from '../api/client.js';
import { useApp } from '../context/AppContext.js';
import { formatRupiah } from '../utils/format.js';
import { SvgLineChart } from '../components/BiCharts.js';

const SYMPTOM_CHIPS = [
  'Batuk berdahak',
  'Pilek / hidung tersumbat',
  'Demam ringan',
  'Radang tenggorokan',
  'Nyeri ulu hati / maag',
  'Mual / perut kembung',
  'Diare / BAB cair',
  'Ruam merah / gatal kulit',
  'Sakit kepala / migrain',
  'Sulit tidur / insomnia',
  'Stres / cemas berlebihan',
  'Telinga nyeri / sinusitis',
  'Tengkuk kaku / tekanan darah tinggi',
];

function riskBannerStyle(level) {
  if (level === 'darurat') return 'bg-red-600 text-white border-red-700';
  if (level === 'tinggi') return 'bg-red-50 text-red-900 border-red-200';
  if (level === 'sedang') return 'bg-amber-50 text-amber-900 border-amber-200';
  return 'bg-emerald-50 text-emerald-900 border-emerald-200';
}

function riskPillStyle(level) {
  if (level === 'darurat') return 'bg-red-600 text-white';
  if (level === 'tinggi') return 'bg-red-100 text-red-800';
  if (level === 'sedang') return 'bg-amber-100 text-amber-800';
  return 'bg-emerald-100 text-emerald-800';
}

export function PredictionsPage() {
  const { user, navigate, addToCart, showToast } = useApp();
  const [activeTab, setActiveTab] = useState('symptoms'); // symptoms | cardio | forecast | history

  // 1. Symptom Triage ML State
  const [selectedSymptoms, setSelectedSymptoms] = useState([]);
  const [keluhanTeks, setKeluhanTeks] = useState('');
  const [durasiHari, setDurasiHari] = useState(2);
  const [suhuTubuh, setSuhuTubuh] = useState(37.2);
  const [keparahan, setKeparahan] = useState(4);
  const [symptomResult, setSymptomResult] = useState(null);
  const [loadingSymptom, setLoadingSymptom] = useState(false);

  // 2. Cardiometabolic & 6-Month BMI Projection State (pre-filled from user DB profile!)
  const [usia, setUsia] = useState(user.pasien?.umur || 24);
  const [jk, setJk] = useState(user.pasien?.jenis_kelamin || 'L');
  const [tinggiCm, setTinggiCm] = useState(user.pasien?.tinggi_cm || 165);
  const [beratKg, setBeratKg] = useState(user.pasien?.berat_kg || 62);
  const [sistolik, setSistolik] = useState(120);
  const [gulaPuasa, setGulaPuasa] = useState(95);
  const [olahraga, setOlahraga] = useState(2);
  const [jamTidur, setJamTidur] = useState(7);
  const [merokok, setMerokok] = useState(false);
  const [riwayatKeluarga, setRiwayatKeluarga] = useState(false);
  const [defisitKkal, setDefisitKkal] = useState(300);
  const [cardioResult, setCardioResult] = useState(null);
  const [loadingCardio, setLoadingCardio] = useState(false);

  // 3. Personal Forecast & History State
  const [forecast, setForecast] = useState(null);
  const [loadingForecast, setLoadingForecast] = useState(false);
  const [history, setHistory] = useState([]);

  const loadHistory = useCallback(async () => {
    try {
      const res = await api.get('/api/predictions/history');
      setHistory(res.history || []);
    } catch {
      // ignore
    }
  }, []);

  const loadForecast = useCallback(async (save = false) => {
    setLoadingForecast(true);
    try {
      const res = await api.get(`/api/predictions/personal-forecast${save ? '?save=true' : ''}`);
      setForecast(res.forecast);
      if (save) {
        showToast('Snapshot prediksi biaya & waktu tunggu disimpan ke riwayat!');
        await loadHistory();
      }
    } catch (err) {
      showToast(err.message || 'Gagal memuat prediksi personal.', 'error');
    } finally {
      setLoadingForecast(false);
    }
  }, [loadHistory, showToast]);

  useEffect(() => {
    loadHistory();
    loadForecast(false);
  }, [loadHistory, loadForecast]);

  const toggleSymptom = (sym) => {
    setSelectedSymptoms((prev) => (prev.includes(sym) ? prev.filter((s) => s !== sym) : [...prev, sym]));
  };

  const handlePredictSymptoms = async (e) => {
    e.preventDefault();
    if (selectedSymptoms.length === 0 && !keluhanTeks.trim()) {
      showToast('Pilih minimal 1 gejala atau tuliskan keluhan Anda.', 'error');
      return;
    }
    setLoadingSymptom(true);
    try {
      const res = await api.post('/api/predictions/symptoms', {
        symptoms: selectedSymptoms,
        keluhan_teks: keluhanTeks.trim(),
        durasi_hari: Number(durasiHari),
        suhu_tubuh: Number(suhuTubuh),
        tingkat_keparahan: Number(keparahan),
      });
      setSymptomResult(res.prediction);
      showToast('Analisis prediksi gejala selesai & tersimpan ke riwayat!');
      await loadHistory();
    } catch (err) {
      showToast(err.message || 'Gagal menjalankan prediksi gejala.', 'error');
    } finally {
      setLoadingSymptom(false);
    }
  };

  const handlePredictCardio = async (e) => {
    e.preventDefault();
    setLoadingCardio(true);
    try {
      const res = await api.post('/api/predictions/cardiometabolic', {
        usia: Number(usia),
        jenis_kelamin: jk,
        tinggi_cm: Number(tinggiCm),
        berat_kg: Number(beratKg),
        tekanan_sistolik: Number(sistolik),
        gula_darah_puasa: Number(gulaPuasa),
        olahraga_per_minggu: Number(olahraga),
        jam_tidur: Number(jamTidur),
        merokok,
        riwayat_keluarga: riwayatKeluarga,
        target_defisit_kkal_harian: Number(defisitKkal),
      });
      setCardioResult(res.prediction);
      showToast('Prediksi risiko kardiometabolik & kurva BMI 6 bulan selesai!');
      await loadHistory();
    } catch (err) {
      showToast(err.message || 'Gagal menjalankan prediksi risiko.', 'error');
    } finally {
      setLoadingCardio(false);
    }
  };

  const handleDeleteHistory = async (idPred) => {
    try {
      await api.del(`/api/predictions/history/${idPred}`);
      showToast('Riwayat prediksi dihapus.');
      await loadHistory();
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  return html`
    <div className="pb-12 space-y-6">
      <!-- Header Banner -->
      <section className="bg-gradient-to-r from-[#54185A] via-[#6B2172] to-[#E0004D] text-white pt-7 pb-10 px-4 sm:px-6">
        <div className="max-w-7xl mx-auto space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="space-y-1.5 max-w-2xl">
              <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-white/15 text-xs font-bold">
                ✨ Halodoc AI Health Predictor • Scikit-Learn ML + Data Profil DB
              </span>
              <h1 className="text-2xl sm:text-3xl font-extrabold">Prediksi Kesehatan & Triase Cerdas</h1>
              <p className="text-xs sm:text-sm text-pink-100">
                Prediksi risiko gejala (ICD-10), risiko kardiometabolik & proyeksi BMI 6 bulan, hingga estimasi biaya kesehatan & jam konsultasi tercepat berdasarkan data Anda.
              </p>
            </div>
            <div className="bg-white/15 backdrop-blur rounded-2xl p-3.5 text-xs space-y-1 min-w-[200px]">
              <div className="text-pink-100">Profil Aktif Tersinkron:</div>
              <div className="font-extrabold text-sm">${user.nama}</div>
              ${user.pasien &&
              html`<div className="text-pink-100">Alergi: <strong>${user.pasien.alergi}</strong></div>`}
            </div>
          </div>

          <!-- Module Tabs -->
          <div className="flex gap-2 overflow-x-auto no-scrollbar pt-1">
            ${[
              { id: 'symptoms', label: '🩺 Prediksi Gejala & Triase' },
              { id: 'cardio', label: '❤️ Risiko Kardiometabolik & BMI 6 Bulan' },
              { id: 'forecast', label: '📅 Estimasi Biaya, Refill & Jam Tercepat' },
              { id: 'history', label: `🗂️ Riwayat Prediksi (${history.length})` },
            ].map(
              (t) => html`
                <button
                  key=${t.id}
                  onClick=${() => setActiveTab(t.id)}
                  className=${`px-4 py-2 rounded-xl text-xs font-bold whitespace-nowrap transition-colors ${
                    activeTab === t.id ? 'bg-white text-halo-primary shadow-sm' : 'bg-white/15 text-white hover:bg-white/25'
                  }`}
                >
                  ${t.label}
                </button>
              `
            )}
          </div>
        </div>
      </section>

      <div className="max-w-7xl mx-auto px-4 sm:px-6 space-y-6">
        <!-- TAB 1: SYMPTOM TRIAGE & ICD-10 PREDICTOR -->
        ${activeTab === 'symptoms' &&
        html`
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
            <form onSubmit=${handlePredictSymptoms} className="lg:col-span-6 bg-white rounded-3xl p-6 border border-gray-200 shadow-halo-card space-y-5">
              <div>
                <h2 className="font-extrabold text-lg text-gray-900">Cek & Prediksi Gejala Anda</h2>
                <p className="text-xs text-gray-500 mt-0.5">
                  Pilih gejala yang dirasakan atau ketik keluhan secara bebas. Model ML akan memprediksi kemungkinan kondisi, tingkat urgensi, dan dokter/obat yang tepat.
                </p>
              </div>

              <div className="space-y-2">
                <label className="block text-xs font-bold text-gray-700">Pilih Gejala Umum (bisa lebih dari satu)</label>
                <div className="flex flex-wrap gap-2">
                  ${SYMPTOM_CHIPS.map(
                    (sym) => html`
                      <button
                        key=${sym}
                        type="button"
                        onClick=${() => toggleSymptom(sym)}
                        className=${`px-3 py-1.5 rounded-full text-xs font-semibold border transition-colors ${
                          selectedSymptoms.includes(sym)
                            ? 'border-halo-primary bg-halo-primary text-white'
                            : 'border-gray-200 bg-gray-50 text-gray-700 hover:bg-pink-50'
                        }`}
                      >
                        ${selectedSymptoms.includes(sym) ? '✓ ' : '+ '}${sym}
                      </button>
                    `
                  )}
                </div>
              </div>

              <div>
                <label className="block text-xs font-bold text-gray-700 mb-1">Deskripsi Keluhan Tambahan (Opsional)</label>
                <textarea
                  rows="3"
                  value=${keluhanTeks}
                  onChange=${(e) => setKeluhanTeks(e.target.value)}
                  placeholder="Contoh: Batuk berdahak sejak 3 hari lalu disertai demam saat malam dan tenggorokan nyeri saat menelan..."
                  className="w-full border border-gray-300 rounded-xl px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-halo-primary"
                ></textarea>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label className="block text-xs font-bold text-gray-700 mb-1">Durasi (Hari)</label>
                  <input type="number" min="1" max="90" value=${durasiHari} onChange=${(e) => setDurasiHari(e.target.value)} className="w-full border border-gray-300 rounded-xl px-3 py-2 text-sm" />
                </div>
                <div>
                  <label className="block text-xs font-bold text-gray-700 mb-1">Suhu Tubuh (°C)</label>
                  <input type="number" step="0.1" min="34" max="43" value=${suhuTubuh} onChange=${(e) => setSuhuTubuh(e.target.value)} className="w-full border border-gray-300 rounded-xl px-3 py-2 text-sm" />
                </div>
                <div>
                  <label className="block text-xs font-bold text-gray-700 mb-1">Keparahan: <span className="text-halo-primary">${keparahan}/10</span></label>
                  <input type="range" min="1" max="10" value=${keparahan} onChange=${(e) => setKeparahan(e.target.value)} className="w-full accent-halo-primary mt-2" />
                </div>
              </div>

              <button
                type="submit"
                disabled=${loadingSymptom}
                className="w-full py-3 rounded-xl bg-halo-primary hover:bg-halo-primaryHover disabled:opacity-60 text-white font-extrabold text-sm shadow-sm transition-colors"
              >
                ${loadingSymptom ? 'Menganalisis dengan AI...' : '🔍 Jalankan Prediksi Gejala & Triase'}
              </button>
            </form>

            <!-- Symptom Result Panel -->
            <div className="lg:col-span-6 space-y-4">
              ${!symptomResult
                ? html`
                    <div className="bg-white rounded-3xl p-8 border border-gray-200 shadow-halo-card text-center space-y-3">
                      <div className="w-16 h-16 rounded-full bg-halo-primarySoft text-halo-primary mx-auto flex items-center justify-center text-3xl">🩺</div>
                      <h3 className="font-bold text-base text-gray-900">Hasil Prediksi Akan Muncul di Sini</h3>
                      <p className="text-xs text-gray-500 max-w-md mx-auto">
                        Model Machine Learning akan menghitung Top-3 kemungkinan kondisi (ICD-10), tingkat urgensi triase, cross-check alergi dari profil Anda, serta rekomendasi dokter & obat langsung dari database.
                      </p>
                    </div>
                  `
                : html`
                    <div className="bg-white rounded-3xl p-6 border border-gray-200 shadow-halo-elevated space-y-5">
                      <div className=${`p-4 rounded-2xl border ${riskBannerStyle(symptomResult.urgency)} space-y-1`}>
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-xs font-extrabold uppercase tracking-wider">Tingkat Urgensi Triase</span>
                          <span className="text-xs font-mono font-bold">Skor: ${symptomResult.risk_score}/100</span>
                        </div>
                        <div className="text-base font-extrabold">${symptomResult.urgency_label}</div>
                        <p className="text-xs opacity-90">${symptomResult.triage_action}</p>
                      </div>

                      ${symptomResult.allergy_warnings?.length > 0 &&
                      html`
                        <div className="p-3.5 rounded-xl bg-amber-50 border border-amber-300 text-amber-900 text-xs space-y-1">
                          <div className="font-bold">⚠️ Peringatan Keamanan Alergi (Profil DB)</div>
                          ${symptomResult.allergy_warnings.map((w, i) => html`<div key=${i}>• ${w}</div>`)}
                        </div>
                      `}

                      <!-- Top 3 Predicted Conditions -->
                      <div className="space-y-3">
                        <h3 className="font-bold text-sm text-gray-900">Top-3 Prediksi Kondisi (Estimasi ICD-10)</h3>
                        ${symptomResult.top_conditions.map(
                          (c, idx) => html`
                            <div key=${c.icd10} className="p-3.5 rounded-2xl bg-gray-50 border border-gray-200 space-y-2">
                              <div className="flex items-center justify-between gap-2">
                                <div>
                                  <span className="px-2 py-0.5 rounded bg-halo-primarySoft text-halo-primary font-mono text-[11px] font-bold mr-2">${c.icd10}</span>
                                  <span className="font-bold text-sm text-gray-900">${idx + 1}. ${c.name}</span>
                                </div>
                                <span className="font-extrabold text-sm text-halo-primary">${c.probability_pct}%</span>
                              </div>
                              <div className="w-full h-2 bg-gray-200 rounded-full overflow-hidden">
                                <div className="h-full bg-halo-primary rounded-full" style=${{ width: `${c.probability_pct}%` }}></div>
                              </div>
                              <div className="text-xs text-gray-600">💡 ${c.care_tips}</div>
                            </div>
                          `
                        )}
                      </div>

                      <!-- Live Recommended Doctors from DB -->
                      ${symptomResult.recommended_doctors?.length > 0 &&
                      html`
                        <div className="space-y-2">
                          <h3 className="font-bold text-sm text-gray-900">Dokter Rekomendasi (${symptomResult.primary_specialty})</h3>
                          <div className="space-y-2">
                            ${symptomResult.recommended_doctors.map(
                              (doc) => html`
                                <div key=${doc.id_dokter} className="p-3 rounded-xl border border-gray-200 flex items-center justify-between gap-2 text-xs">
                                  <div>
                                    <div className="font-bold text-gray-900">${doc.nama}</div>
                                    <div className="text-gray-500">${doc.spesialisasi} • ${formatRupiah(doc.tarif)}</div>
                                  </div>
                                  <button onClick=${() => navigate('doctors', doc.spesialisasi)} className="px-3 py-1.5 rounded-lg bg-halo-primary text-white font-bold">
                                    Chat Sekarang →
                                  </button>
                                </div>
                              `
                            )}
                          </div>
                        </div>
                      `}

                      <!-- Live Recommended Products from DB -->
                      ${symptomResult.recommended_products?.length > 0 &&
                      html`
                        <div className="space-y-2">
                          <h3 className="font-bold text-sm text-gray-900">Rekomendasi Perawatan Awal (Toko Kesehatan)</h3>
                          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                            ${symptomResult.recommended_products.map(
                              (prod) => html`
                                <div key=${prod.id} className="p-3 rounded-xl bg-gray-50 border border-gray-200 flex items-center justify-between gap-2 text-xs">
                                  <div className="min-w-0">
                                    <div className="font-bold text-gray-900 truncate">${prod.name}</div>
                                    <div className="text-gray-500">${formatRupiah(prod.price)} • Stok ${prod.stock}</div>
                                  </div>
                                  ${user.peran === 'pasien' &&
                                  html`
                                    <button onClick=${() => addToCart(prod)} className="px-2.5 py-1.5 rounded-lg border border-halo-primary text-halo-primary font-bold shrink-0">
                                      + Keranjang
                                    </button>
                                  `}
                                </div>
                              `
                            )}
                          </div>
                        </div>
                      `}

                      <div className="text-[11px] text-gray-400 pt-2 border-t border-gray-100">
                        ℹ️ ${symptomResult.disclaimer} (${symptomResult.model_info})
                      </div>
                    </div>
                  `}
            </div>
          </div>
        `}

        <!-- TAB 2: CARDIOMETABOLIC RISK & 6-MONTH BMI TRAJECTORY -->
        ${activeTab === 'cardio' &&
        html`
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
            <form onSubmit=${handlePredictCardio} className="lg:col-span-5 bg-white rounded-3xl p-6 border border-gray-200 shadow-halo-card space-y-4">
              <div>
                <h2 className="font-extrabold text-lg text-gray-900">Prediksi Risiko Kardiometabolik & BMI</h2>
                <p className="text-xs text-gray-500 mt-0.5">
                  Data tinggi, berat, dan usia otomatis diisi dari profil database Anda. Sesuaikan parameter klinis & gaya hidup untuk simulasi 6 bulan.
                </p>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-bold text-gray-700 mb-1">Usia (Tahun)</label>
                  <input type="number" min="10" max="110" required value=${usia} onChange=${(e) => setUsia(e.target.value)} className="w-full border border-gray-300 rounded-xl px-3 py-2 text-sm" />
                </div>
                <div>
                  <label className="block text-xs font-bold text-gray-700 mb-1">Jenis Kelamin</label>
                  <select value=${jk} onChange=${(e) => setJk(e.target.value)} className="w-full border border-gray-300 rounded-xl px-3 py-2 text-sm bg-white">
                    <option value="L">Laki-laki</option>
                    <option value="P">Perempuan</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-bold text-gray-700 mb-1">Tinggi Badan (cm)</label>
                  <input type="number" min="100" max="240" required value=${tinggiCm} onChange=${(e) => setTinggiCm(e.target.value)} className="w-full border border-gray-300 rounded-xl px-3 py-2 text-sm" />
                </div>
                <div>
                  <label className="block text-xs font-bold text-gray-700 mb-1">Berat Badan (kg)</label>
                  <input type="number" min="25" max="250" step="0.5" required value=${beratKg} onChange=${(e) => setBeratKg(e.target.value)} className="w-full border border-gray-300 rounded-xl px-3 py-2 text-sm" />
                </div>
                <div>
                  <label className="block text-xs font-bold text-gray-700 mb-1">Tekanan Sistolik (mmHg)</label>
                  <input type="number" min="80" max="240" required value=${sistolik} onChange=${(e) => setSistolik(e.target.value)} className="w-full border border-gray-300 rounded-xl px-3 py-2 text-sm" />
                </div>
                <div>
                  <label className="block text-xs font-bold text-gray-700 mb-1">Gula Darah Puasa (mg/dL)</label>
                  <input type="number" min="50" max="400" required value=${gulaPuasa} onChange=${(e) => setGulaPuasa(e.target.value)} className="w-full border border-gray-300 rounded-xl px-3 py-2 text-sm" />
                </div>
                <div>
                  <label className="block text-xs font-bold text-gray-700 mb-1">Olahraga / Minggu (hari)</label>
                  <input type="number" min="0" max="7" value=${olahraga} onChange=${(e) => setOlahraga(e.target.value)} className="w-full border border-gray-300 rounded-xl px-3 py-2 text-sm" />
                </div>
                <div>
                  <label className="block text-xs font-bold text-gray-700 mb-1">Tidur / Hari (jam)</label>
                  <input type="number" min="3" max="14" step="0.5" value=${jamTidur} onChange=${(e) => setJamTidur(e.target.value)} className="w-full border border-gray-300 rounded-xl px-3 py-2 text-sm" />
                </div>
              </div>

              <div>
                <label className="block text-xs font-bold text-gray-700 mb-1">Target Defisit Kalori Harian: <span className="text-halo-emerald">${defisitKkal} kkal/hari</span></label>
                <input type="range" min="0" max="800" step="50" value=${defisitKkal} onChange=${(e) => setDefisitKkal(e.target.value)} className="w-full accent-halo-emerald" />
              </div>

              <div className="flex flex-wrap gap-4 pt-1 text-xs">
                <label className="inline-flex items-center gap-2 cursor-pointer font-semibold text-gray-700">
                  <input type="checkbox" checked=${merokok} onChange=${(e) => setMerokok(e.target.checked)} className="accent-halo-primary w-4 h-4" />
                  Perokok Aktif
                </label>
                <label className="inline-flex items-center gap-2 cursor-pointer font-semibold text-gray-700">
                  <input type="checkbox" checked=${riwayatKeluarga} onChange=${(e) => setRiwayatKeluarga(e.target.checked)} className="accent-halo-primary w-4 h-4" />
                  Riwayat Keluarga Diabetes/Hipertensi
                </label>
              </div>

              <button type="submit" disabled=${loadingCardio} className="w-full py-3 rounded-xl bg-halo-primary hover:bg-halo-primaryHover text-white font-extrabold text-sm shadow-sm">
                ${loadingCardio ? 'Menghitung Model ML...' : '❤️ Hitung Risiko & Proyeksi BMI 6 Bulan'}
              </button>
            </form>

            <!-- Cardio & BMI Results -->
            <div className="lg:col-span-7 space-y-5">
              ${!cardioResult
                ? html`
                    <div className="bg-white rounded-3xl p-8 border border-gray-200 shadow-halo-card text-center space-y-3">
                      <div className="w-16 h-16 rounded-full bg-emerald-50 text-halo-emerald mx-auto flex items-center justify-center text-3xl">❤️</div>
                      <h3 className="font-bold text-base text-gray-900">Simulasi Risiko Kardiometabolik & Kurva BMI</h3>
                      <p className="text-xs text-gray-500 max-w-md mx-auto">
                        Klik tombol hitung untuk mendapatkan probabilitas risiko kardiometabolik (Scikit-Learn Logistic Regression), analisis faktor penyebab, kebutuhan kalori harian (TDEE), dan grafik proyeksi BMI 6 bulan ke depan.
                      </p>
                    </div>
                  `
                : html`
                    <div className="bg-white rounded-3xl p-6 border border-gray-200 shadow-halo-elevated space-y-5">
                      <div className=${`p-4 rounded-2xl border ${riskBannerStyle(cardioResult.risk_tier)} flex flex-wrap items-center justify-between gap-3`}>
                        <div>
                          <div className="text-xs font-bold uppercase">Skor Risiko Kardiometabolik (ML)</div>
                          <div className="text-base font-extrabold mt-0.5">${cardioResult.risk_label}</div>
                        </div>
                        <div className="text-3xl font-extrabold">${cardioResult.risk_score_pct}%</div>
                      </div>

                      <div className="grid grid-cols-3 gap-3 text-center">
                        <div className="p-3 rounded-2xl bg-gray-50 border border-gray-200">
                          <div className="text-[11px] text-gray-500">BMI Saat Ini</div>
                          <div className="text-lg font-extrabold text-gray-900">${cardioResult.current_bmi}</div>
                        </div>
                        <div className="p-3 rounded-2xl bg-gray-50 border border-gray-200">
                          <div className="text-[11px] text-gray-500">Berat Ideal Anda</div>
                          <div className="text-lg font-extrabold text-halo-emerald">${cardioResult.ideal_weight_range_kg[0]}–${cardioResult.ideal_weight_range_kg[1]} kg</div>
                        </div>
                        <div className="p-3 rounded-2xl bg-gray-50 border border-gray-200">
                          <div className="text-[11px] text-gray-500">Target Kalori Harian</div>
                          <div className="text-lg font-extrabold text-halo-primary">${cardioResult.recommended_daily_kcal} kkal</div>
                        </div>
                      </div>

                      <!-- Interactive 6-Month BMI Projection Chart -->
                      <div className="p-4 rounded-2xl border border-gray-200 space-y-2">
                        <h3 className="font-bold text-sm text-gray-900">📈 Proyeksi Tren Berat Badan 6 Bulan (kg)</h3>
                        <p className="text-xs text-gray-500">Perbandingan tren kebiasaan saat ini vs target gaya hidup sehat</p>
                        <${SvgLineChart}
                          data=${cardioResult.bmi_projection}
                          valueFormatter=${(v) => `${v} kg`}
                          series=${[
                            { key: 'weight_current', label: 'Tren Kebiasaan Saat Ini (kg)', color: '#E0004D' },
                            { key: 'weight_target', label: 'Target Gaya Hidup Sehat (kg)', color: '#0A7143' },
                          ]}
                        />
                      </div>

                      <!-- Explainable Factors -->
                      <div className="space-y-2">
                        <h3 className="font-bold text-sm text-gray-900">Faktor Penentu Risiko (Explainable AI)</h3>
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                          ${cardioResult.factors.map(
                            (f, idx) => html`
                              <div key=${idx} className=${`p-3 rounded-xl border text-xs flex items-center justify-between gap-2 ${
                                f.level === 'high' ? 'bg-red-50 border-red-200 text-red-900' : f.level === 'medium' ? 'bg-amber-50 border-amber-200 text-amber-900' : 'bg-emerald-50 border-emerald-200 text-emerald-900'
                              }`}>
                                <span className="font-bold">${f.factor}</span>
                                <span className="text-[11px]">${f.impact}</span>
                              </div>
                            `
                          )}
                        </div>
                      </div>

                      <!-- Recommended Lab / Halofit Services -->
                      ${cardioResult.recommended_services?.length > 0 &&
                      html`
                        <div className="space-y-2">
                          <h3 className="font-bold text-sm text-gray-900">Rekomendasi Pemeriksaan & Program</h3>
                          <div className="space-y-2">
                            ${cardioResult.recommended_services.map(
                              (svc) => html`
                                <div key=${svc.id} className="p-3 rounded-xl border border-gray-200 flex items-center justify-between gap-2 text-xs">
                                  <div>
                                    <div className="font-bold text-gray-900">${svc.name}</div>
                                    <div className="text-gray-500">${svc.provider} • ${formatRupiah(svc.price)}</div>
                                  </div>
                                  <button onClick=${() => navigate('homecare')} className="px-3 py-1.5 rounded-lg bg-halo-emerald text-white font-bold">
                                    Jadwalkan →
                                  </button>
                                </div>
                              `
                            )}
                          </div>
                        </div>
                      `}

                      <div className="text-[11px] text-gray-400 pt-2 border-t border-gray-100">
                        ℹ️ ${cardioResult.disclaimer}
                      </div>
                    </div>
                  `}
            </div>
          </div>
        `}

        <!-- TAB 3: PERSONAL COST, REFILL & WAIT-TIME FORECAST -->
        ${activeTab === 'forecast' &&
        html`
          <div className="space-y-5">
            ${loadingForecast || !forecast
              ? html`<div className="bg-white rounded-2xl p-10 text-center text-sm text-gray-500">Menghitung prediksi personal dari database...</div>`
              : html`
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                    <div className="bg-white rounded-2xl p-5 border border-pink-200 shadow-halo-card space-y-2">
                      <span className="text-xs font-bold text-halo-primary uppercase">Estimasi Biaya Bulan Depan</span>
                      <div className="text-2xl font-extrabold text-gray-900">${formatRupiah(forecast.estimated_next_month_spend)}</div>
                      <p className="text-xs text-gray-500">${forecast.spend_basis_note}</p>
                    </div>

                    <div className="bg-white rounded-2xl p-5 border border-emerald-200 shadow-halo-card space-y-2">
                      <span className="text-xs font-bold text-halo-emerald uppercase">Jam Konsultasi Tercepat (Prediksi)</span>
                      <div className="text-2xl font-extrabold text-gray-900">${forecast.best_consultation_window.window}</div>
                      <p className="text-xs text-gray-500">
                        Estimasi tunggu ~<strong>${forecast.best_consultation_window.predicted_wait_minutes} menit</strong> (${forecast.best_consultation_window.load_level})
                      </p>
                    </div>

                    <div className="bg-white rounded-2xl p-5 border border-purple-200 shadow-halo-card space-y-2 flex flex-col justify-between">
                      <div>
                        <span className="text-xs font-bold text-halo-plum uppercase">Jadwal Kontrol Ulang</span>
                        <div className="text-xl font-extrabold text-gray-900 mt-1">
                          ${forecast.followup_prediction ? forecast.followup_prediction.recommended_followup_date : 'Belum Ada Jadwal'}
                        </div>
                        <p className="text-xs text-gray-500 mt-1">
                          ${forecast.followup_prediction ? forecast.followup_prediction.advice : 'Mulai konsultasi pertama Anda untuk pelacakan kontrol otomatis.'}
                        </p>
                      </div>
                      <button onClick=${() => loadForecast(true)} className="mt-2 w-full py-2 rounded-xl bg-halo-primarySoft text-halo-primary text-xs font-bold hover:bg-pink-100">
                        💾 Simpan Snapshot Prediksi
                      </button>
                    </div>
                  </div>

                  <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
                    <!-- Wait time prediction table -->
                    <div className="bg-white rounded-2xl p-5 border border-gray-200 shadow-halo-card space-y-3">
                      <h3 className="font-bold text-base text-gray-900">⏱️ Prediksi Waktu Tunggu Dokter per Jam</h3>
                      <p className="text-xs text-gray-500">Dihitung dari kepadatan riwayat transaksi pada tabel konsultasi.</p>
                      <div className="space-y-2">
                        ${forecast.wait_time_windows.map(
                          (w) => html`
                            <div key=${w.window} className="p-3 rounded-xl bg-gray-50 flex items-center justify-between text-xs">
                              <div>
                                <div className="font-bold text-gray-900">${w.window} WIB</div>
                                <div className="text-gray-500">Volume historis: ${w.historical_sessions} sesi</div>
                              </div>
                              <div className="text-right">
                                <div className="font-extrabold text-halo-primary">~${w.predicted_wait_minutes} menit</div>
                                <span className=${`inline-block px-2 py-0.5 rounded-full text-[10px] font-bold ${
                                  w.load_level.includes('Sepi') ? 'bg-emerald-100 text-emerald-800' : w.load_level === 'Normal' ? 'bg-blue-100 text-blue-800' : 'bg-amber-100 text-amber-800'
                                }`}>${w.load_level}</span>
                              </div>
                            </div>
                          `
                        )}
                      </div>
                    </div>

                    <!-- Refill & Spend Chart -->
                    <div className="bg-white rounded-2xl p-5 border border-gray-200 shadow-halo-card space-y-4">
                      <h3 className="font-bold text-base text-gray-900">💊 Prediksi Isi Ulang Obat (Refill)</h3>
                      ${forecast.refill_predictions.length === 0
                        ? html`<p className="text-xs text-gray-500">Belum ada resep aktif untuk diprediksi waktu habis obatnya.</p>`
                        : html`
                            <div className="space-y-2">
                              ${forecast.refill_predictions.map(
                                (rf) => html`
                                  <div key=${rf.nama_obat} className="p-3 rounded-xl bg-gray-50 border border-gray-100 flex items-center justify-between gap-2 text-xs">
                                    <div>
                                      <div className="font-bold text-gray-900">${rf.nama_obat}</div>
                                      <div className="text-gray-500">${rf.aturan_pakai} • Resep ${rf.kode_resep}</div>
                                    </div>
                                    <div className="text-right shrink-0">
                                      <div className="text-[11px] text-gray-400">Estimasi Habis</div>
                                      <div className="font-bold text-halo-primary">${rf.estimasi_habis}</div>
                                    </div>
                                  </div>
                                `
                              )}
                            </div>
                          `}

                      ${forecast.monthly_spend_history.length > 0 &&
                      html`
                        <div className="pt-3 border-t border-gray-100">
                          <h4 className="font-bold text-xs text-gray-700 mb-2">Tren Pengeluaran Kesehatan Anda</h4>
                          <${SvgLineChart}
                            data=${forecast.monthly_spend_history}
                            valueFormatter=${formatRupiah}
                            series=${[{ key: 'amount', label: 'Total Pengeluaran (Rp)', color: '#6B2172' }]}
                          />
                        </div>
                      `}
                    </div>
                  </div>
                `}
          </div>
        `}

        <!-- TAB 4: SAVED PREDICTION HISTORY -->
        ${activeTab === 'history' &&
        html`
          <div className="bg-white rounded-3xl p-6 border border-gray-200 shadow-halo-card space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="font-bold text-base text-gray-900">Riwayat Prediksi Tersimpan (tabel riwayat_prediksi)</h2>
              <button onClick=${loadHistory} className="text-xs font-bold text-halo-primary hover:underline">↻ Muat Ulang</button>
            </div>
            ${history.length === 0
              ? html`<p className="text-xs text-gray-500 py-8 text-center">Belum ada riwayat prediksi. Jalankan Prediksi Gejala atau Risiko Kardiometabolik terlebih dahulu.</p>`
              : html`
                  <div className="space-y-2.5">
                    ${history.map(
                      (h) => html`
                        <div key=${h.id_prediksi} className="p-4 rounded-2xl bg-gray-50 border border-gray-200 flex flex-wrap items-center justify-between gap-3 text-xs">
                          <div className="space-y-1">
                            <div className="flex items-center gap-2">
                              <span className=${`px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase ${riskPillStyle(h.tingkat_risiko)}`}>${h.tingkat_risiko}</span>
                              <span className="font-mono text-[11px] text-gray-400">${h.waktu_dibuat}</span>
                            </div>
                            <div className="font-bold text-sm text-gray-900">${h.ringkasan}</div>
                          </div>
                          <button onClick=${() => handleDeleteHistory(h.id_prediksi)} className="px-3 py-1.5 rounded-lg border border-red-200 text-red-600 font-bold hover:bg-red-50">
                            Hapus
                          </button>
                        </div>
                      `
                    )}
                  </div>
                `}
          </div>
        `}
      </div>
    </div>
  `;
}
