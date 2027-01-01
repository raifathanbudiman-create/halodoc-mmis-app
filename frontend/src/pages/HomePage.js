import React, { useState, useEffect } from 'https://esm.sh/react@18.3.1';
import { html } from '../utils/html.js';
import { api } from '../api/client.js';
import { useApp } from '../context/AppContext.js';
import { formatRupiah, checkEmergencyText } from '../utils/format.js';
import { ServiceIcon, SearchIcon } from '../components/Icons.js';

export function HomePage() {
  const { user, navigate, addToCart, showToast } = useApp();
  const [searchInput, setSearchInput] = useState('');
  const [articleFilter, setArticleFilter] = useState('Semua');
  const [showEmergencyAlert, setShowEmergencyAlert] = useState(false);

  const [doctors, setDoctors] = useState([]);
  const [products, setProducts] = useState([]);
  const [homecare, setHomecare] = useState([]);
  const [articles, setArticles] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    (async () => {
      setLoading(true);
      try {
        const [dRes, pRes, hRes, aRes] = await Promise.all([
          api.get('/api/doctors'),
          api.get('/api/pharmacy/products'),
          api.get('/api/homecare/services?grup=homecare'),
          api.get('/api/articles'),
        ]);
        setDoctors(dRes.doctors || []);
        setProducts(pRes.products || []);
        setHomecare(hRes.services || []);
        setArticles(aRes.articles || []);
      } catch (err) {
        showToast(err.message || 'Gagal memuat beranda.', 'error');
      } finally {
        setLoading(false);
      }
    })();
  }, [showToast]);

  const handleHeroSearch = (e) => {
    e.preventDefault();
    const q = searchInput.trim();
    if (!q) return;
    if (checkEmergencyText(q)) {
      setShowEmergencyAlert(true);
      return;
    }
    if (/obat|vitamin|paracetamol|sangobion|inhaler|minyak/i.test(q)) {
      navigate('pharmacy', q);
    } else if (/vaksin|lab|homecare|rs|rumah sakit/i.test(q)) {
      navigate('homecare', q);
    } else {
      navigate('doctors', q);
    }
  };

  const services = [
    { id: 'chat', label: 'Chat dengan Dokter', icon: 'chat', page: 'doctors' },
    { id: 'predict', label: 'Prediksi Kesehatan AI', icon: 'predict', page: 'predictions' },
    { id: 'pharmacy', label: 'Toko Kesehatan', icon: 'pharmacy', page: 'pharmacy' },
    { id: 'homecare', label: 'Lab, Vaksin & Homecare', icon: 'homecare', page: 'homecare' },
    { id: 'appointment', label: 'Buat Janji Offline', icon: 'appointment', page: 'homecare' },
    { id: 'halofit', label: 'Halofit Diet & Gizi', icon: 'halofit', page: 'homecare' },
    { id: 'insurance', label: 'Riwayat & RME', icon: 'insurance', page: user.peran === 'pasien' ? 'dashboard' : 'portal' },
    { id: 'articles', label: 'Artikel Kesehatan', icon: 'articles', page: 'articles' },
  ];

  const articleChips = ['Semua', 'Kesehatan Paru', 'Dermatitis & Eksim', 'Kesehatan Mental', 'Vaksin & Imunisasi'];
  const filteredArticles =
    articleFilter === 'Semua' ? articles : articles.filter((a) => a.category === articleFilter);

  const halocoins = user.pasien?.halocoins || 0;

  return html`
    <div className="space-y-8 pb-8">
      <section className="bg-white border-b border-gray-100">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 py-6 sm:py-8 space-y-6">
          <!-- Top Pills: Halocoins & Account Card -->
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <button
              onClick=${() => navigate(user.peran === 'pasien' ? 'dashboard' : 'portal')}
              className="flex items-center justify-between p-3.5 rounded-2xl border border-pink-200 bg-gradient-to-r from-white to-pink-50/70 hover:shadow-halo-card transition-all text-left"
            >
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-full bg-halo-primary text-white flex items-center justify-center font-extrabold text-sm">
                  HC
                </div>
                <div>
                  <div className="text-xs font-bold text-halo-primary">halocoins</div>
                  <div className="text-lg font-extrabold text-gray-900">${formatRupiah(halocoins)}</div>
                </div>
              </div>
              <span className="w-8 h-8 rounded-full bg-pink-100 text-halo-primary flex items-center justify-center font-bold">→</span>
            </button>

            <button
              onClick=${() => navigate(user.peran === 'pasien' ? 'dashboard' : 'portal')}
              className="flex items-center justify-between p-3.5 rounded-2xl border border-sky-200 bg-gradient-to-r from-white to-sky-50/70 hover:shadow-halo-card transition-all text-left"
            >
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-full bg-sky-100 text-sky-700 flex items-center justify-center text-lg">👨‍👩‍👦</div>
                <div>
                  <div className="text-sm font-bold text-gray-900">Akun Terverifikasi (${user.peran.toUpperCase()})</div>
                  <div className="text-xs text-gray-500">Masuk sebagai: <span className="font-semibold text-gray-800">${user.nama}</span></div>
                </div>
              </div>
              <span className="w-8 h-8 rounded-full bg-sky-100 text-sky-700 flex items-center justify-center font-bold">→</span>
            </button>
          </div>

          <!-- Hero Title + Search -->
          <div className="bg-gradient-to-br from-[#FFF5F8] via-white to-[#F0F9FA] rounded-3xl p-5 sm:p-8 border border-pink-100/80">
            <div className="max-w-2xl space-y-3">
              <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-white border border-teal-200 text-xs font-semibold text-teal-800">
                <span className="w-2 h-2 rounded-full bg-emerald-500"></span>
                Dibina oleh Kemenkes RI • Telemedisin 24 Jam
              </div>
              <h1 className="text-2xl sm:text-4xl font-extrabold text-gray-900 tracking-tight leading-tight">
                Solusi Kesehatan Terlengkap untuk Anda & Keluarga
              </h1>
              <p className="text-sm sm:text-base text-gray-600">
                Konsultasi dokter berlisensi STR/SIP, tebus resep di apotek mitra, hingga layanan lab & vaksinasi di rumah.
              </p>

              <form onSubmit=${handleHeroSearch} className="pt-2 flex flex-col sm:flex-row gap-2.5">
                <div className="relative flex-1">
                  <${SearchIcon} className="w-5 h-5 text-gray-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    type="text"
                    value=${searchInput}
                    onChange=${(e) => {
                      setSearchInput(e.target.value);
                      setShowEmergencyAlert(false);
                    }}
                    placeholder="Cari dokter, gejala, obat (mis. Paracetamol), atau vaksin..."
                    className="w-full pl-11 pr-4 py-3 rounded-xl bg-white border border-gray-200 text-sm focus:outline-none focus:ring-2 focus:ring-halo-primary shadow-sm"
                  />
                </div>
                <button
                  type="submit"
                  className="px-6 py-3 rounded-xl bg-halo-primary hover:bg-halo-primaryHover text-white font-bold text-sm shadow-sm transition-colors shrink-0"
                >
                  Cari Layanan
                </button>
              </form>

              ${showEmergencyAlert &&
              html`
                <div className="p-3.5 rounded-xl bg-red-50 border border-red-300 text-red-900 text-xs flex items-start gap-2.5">
                  <span className="text-base">🚨</span>
                  <div>
                    <div className="font-bold">Peringatan Kondisi Gawat Darurat (NFR-30)</div>
                    <p className="mt-0.5">Keluhan yang Anda ketik mengindikasikan kondisi darurat. Telemedisin tidak menggantikan penanganan fisik UGD. Segera hubungi <strong>119</strong> atau kunjungi IGD terdekat.</p>
                  </div>
                </div>
              `}
            </div>
          </div>

          <!-- 8-item Service Grid -->
          <div className="grid grid-cols-4 lg:grid-cols-8 gap-3 sm:gap-4 pt-2">
            ${services.map(
              (svc) => html`
                <button
                  key=${svc.id}
                  onClick=${() => navigate(svc.page)}
                  className="group flex flex-col items-center text-center p-2 rounded-2xl hover:bg-gray-50 transition-colors"
                >
                  <${ServiceIcon} type=${svc.icon} size="lg" />
                  <span className="mt-2 text-xs font-semibold text-gray-800 leading-snug group-hover:text-halo-primary">
                    ${svc.label}
                  </span>
                </button>
              `
            )}
          </div>
        </div>
      </section>

      <!-- Featured AI Health Predictor Strip -->
      <section className="max-w-7xl mx-auto px-4 sm:px-6">
        <div className="bg-gradient-to-r from-[#54185A] via-[#6B2172] to-[#E0004D] rounded-3xl p-6 text-white shadow-halo-card flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
          <div className="space-y-1.5 max-w-xl">
            <span className="inline-block px-2.5 py-0.5 rounded-full bg-white/20 text-[11px] font-bold">✨ BARU • Machine Learning Kesehatan</span>
            <h2 className="text-xl sm:text-2xl font-extrabold">Prediksi Gejala, Risiko Kardiometabolik & Tren BMI 6 Bulan</h2>
            <p className="text-xs sm:text-sm text-pink-100">
              Cek triase gejala (ICD-10) dengan cross-check alergi profil Anda, simulasi tren berat badan 6 bulan, hingga prediksi jam konsultasi tercepat.
            </p>
          </div>
          <button
            onClick=${() => navigate('predictions')}
            className="px-6 py-3 rounded-full bg-white text-halo-primary font-extrabold text-sm hover:bg-pink-50 transition-colors shadow-md shrink-0"
          >
            Coba Prediksi AI →
          </button>
        </div>
      </section>

      <!-- Promo Menarik & Coupon Banner -->
      <section className="max-w-7xl mx-auto px-4 sm:px-6 space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-lg sm:text-xl font-extrabold text-gray-900">Promo Menarik</h2>
          <button onClick=${() => navigate('homecare')} className="text-xs font-bold text-halo-primary hover:underline">
            Lihat Semua →
          </button>
        </div>

        <div className="bg-promo-homecare rounded-2xl p-6 sm:p-8 text-white shadow-halo-card flex flex-col md:flex-row items-start md:items-center justify-between gap-6">
          <div className="space-y-2.5 max-w-xl">
            <div className="text-sm font-bold tracking-wide uppercase text-pink-100">halodoc homecare</div>
            <h3 className="text-2xl sm:text-3xl font-extrabold">Hadir di Bandung!</h3>
            <p className="text-sm text-pink-50">
              Dokter khusus vaksinasi & tenaga medis profesional datang ke rumah tanpa biaya tambahan.
            </p>
            <div className="flex flex-wrap gap-2 pt-1">
              <span className="px-3 py-1 rounded-full bg-amber-400 text-gray-900 text-xs font-bold">Vaksinasi</span>
              <span className="px-3 py-1 rounded-full bg-amber-400 text-gray-900 text-xs font-bold">Tes Lab</span>
              <span className="px-3 py-1 rounded-full bg-amber-400 text-gray-900 text-xs font-bold">Vitamin Booster</span>
            </div>
          </div>
          <button
            onClick=${() => navigate('homecare')}
            className="px-6 py-3 rounded-full bg-white text-halo-primary font-extrabold text-sm hover:bg-pink-50 transition-colors shadow-md shrink-0"
          >
            Jadwalkan Sekarang!
          </button>
        </div>

        <button
          onClick=${() => showToast('Kupon aktif: Gunakan Halocoins di Keranjang untuk potongan langsung!')}
          className="w-full bg-halo-emerald hover:bg-halo-emeraldDark text-white rounded-2xl px-5 py-3.5 flex items-center justify-between transition-colors shadow-sm"
        >
          <div className="flex items-center gap-3">
            <span className="px-2.5 py-1 rounded-lg bg-amber-300 text-gray-900 font-extrabold text-xs">%</span>
            <span className="font-bold text-sm sm:text-base">Cek kupon kamu. Tersedia promo hemat untuk konsultasi & obat!</span>
          </div>
          <span className="w-8 h-8 rounded-full bg-white text-halo-emerald flex items-center justify-center font-bold shrink-0">→</span>
        </button>
      </section>

      <!-- Rekomendasi Dokter Siaga (Live from DB) -->
      <section className="max-w-7xl mx-auto px-4 sm:px-6 space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-lg sm:text-xl font-extrabold text-gray-900">Rekomendasi Dokter Siaga</h2>
            <p className="text-xs sm:text-sm text-gray-500">Terverifikasi STR & SIP aktif dari database</p>
          </div>
          <button onClick=${() => navigate('doctors')} className="px-4 py-1.5 rounded-lg border border-halo-primary text-halo-primary text-xs font-bold hover:bg-halo-primarySoft transition-colors">
            Lihat Semua
          </button>
        </div>

        ${loading
          ? html`<div className="grid grid-cols-1 sm:grid-cols-3 gap-4">${[1, 2, 3].map((i) => html`<div key=${i} className="h-36 bg-white rounded-2xl animate-pulse border border-gray-200"></div>`)}</div>`
          : html`
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
                ${doctors.slice(0, 3).map(
                  (doc) => html`
                    <div key=${doc.id_dokter} className="bg-white rounded-2xl p-4 border border-gray-200/80 shadow-halo-card hover:border-halo-primary/40 transition-all flex flex-col justify-between gap-4">
                      <div className="flex gap-3.5">
                        <div className="w-14 h-14 rounded-2xl bg-halo-tintBlue text-[#1E3A8A] font-extrabold text-lg flex items-center justify-center shrink-0">
                          ${doc.nama.split(' ')[1]?.charAt(0) || 'D'}
                        </div>
                        <div className="min-w-0">
                          <div className="flex items-center gap-1.5">
                            <span className=${`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold ${doc.online ? 'bg-emerald-50 text-emerald-700' : 'bg-gray-100 text-gray-600'}`}>
                              ● ${doc.online ? 'Online' : 'Terjadwal'}
                            </span>
                            <span className="text-[11px] font-semibold text-amber-600">★ ${doc.rating}</span>
                          </div>
                          <h3 className="font-bold text-sm text-gray-900 mt-1 truncate">${doc.nama}</h3>
                          <p className="text-xs text-gray-500">${doc.spesialisasi} • ${doc.nomor_str}</p>
                        </div>
                      </div>
                      <div className="flex items-center justify-between pt-3 border-t border-gray-100">
                        <div className="font-extrabold text-sm text-gray-900">${formatRupiah(doc.tarif)}</div>
                        <button onClick=${() => navigate('doctors')} className="px-4 py-1.5 rounded-lg bg-halo-primary hover:bg-halo-primaryHover text-white text-xs font-bold transition-colors">
                          Chat Dokter
                        </button>
                      </div>
                    </div>
                  `
                )}
              </div>
            `}
      </section>

      <!-- Produk Kesehatan Keluarga (Live from DB) -->
      <section className="max-w-7xl mx-auto px-4 sm:px-6 space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-lg sm:text-xl font-extrabold text-gray-900">Produk Kesehatan Keluarga</h2>
            <p className="text-xs sm:text-sm text-gray-500">Stok real-time dari apotek mitra resmi</p>
          </div>
          <button onClick=${() => navigate('pharmacy')} className="px-4 py-1.5 rounded-lg border border-halo-primary text-halo-primary text-xs font-bold hover:bg-halo-primarySoft transition-colors">
            Ke Toko Kesehatan
          </button>
        </div>

        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          ${products.slice(0, 4).map(
            (prod) => html`
              <div key=${prod.id} className="bg-white rounded-2xl p-4 border border-gray-200/80 shadow-halo-card hover:shadow-halo-elevated transition-all flex flex-col justify-between">
                <div>
                  <div className="h-28 rounded-xl bg-gray-50 flex items-center justify-center relative mb-3">
                    <div className="w-12 h-16 rounded-lg shadow-sm flex items-center justify-center text-white font-bold text-xs" style=${{ backgroundColor: prod.color }}>
                      ${prod.requiresPrescription ? 'Rx' : 'OTC'}
                    </div>
                    ${prod.badge &&
                    html`<span className="absolute bottom-2 left-2 px-2 py-0.5 rounded-md bg-halo-primary text-white text-[10px] font-bold">${prod.badge}</span>`}
                  </div>
                  <h3 className="font-semibold text-sm text-gray-900 line-clamp-2 min-h-[40px]">${prod.name}</h3>
                  <p className="text-xs text-gray-500 mt-0.5">${prod.unit} • Stok ${prod.stock}</p>
                </div>
                <div className="mt-3 space-y-2.5">
                  <div className="font-extrabold text-sm text-gray-900">${formatRupiah(prod.price)}</div>
                  ${user.peran === 'pasien'
                    ? html`
                        <button onClick=${() => addToCart(prod)} className="w-full py-1.5 rounded-lg border border-halo-primary text-halo-primary hover:bg-halo-primarySoft text-xs font-bold transition-colors">
                          Tambah +
                        </button>
                      `
                    : html`
                        <button onClick=${() => navigate('pharmacy')} className="w-full py-1.5 rounded-lg border border-gray-200 text-gray-700 text-xs font-bold">
                          Lihat Katalog
                        </button>
                      `}
                </div>
              </div>
            `
          )}
        </div>
      </section>

      <!-- Layanan Kesehatan di Rumah -->
      <section className="max-w-7xl mx-auto px-4 sm:px-6 space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-lg sm:text-xl font-extrabold text-gray-900">Layanan Kesehatan di Rumah</h2>
          <button onClick=${() => navigate('homecare')} className="text-xs font-bold text-halo-primary hover:underline">
            Lihat Semua →
          </button>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          ${homecare.slice(0, 3).map(
            (hc) => html`
              <div key=${hc.id} className="bg-white rounded-2xl p-4 border border-gray-200/80 shadow-halo-card flex flex-col justify-between gap-3">
                <div>
                  <span className="inline-block px-2.5 py-0.5 rounded-full bg-halo-primarySoft text-halo-primary text-[11px] font-bold">${hc.type}</span>
                  <h3 className="font-bold text-sm text-gray-900 mt-2">${hc.name}</h3>
                  <p className="text-xs text-gray-500 mt-1 line-clamp-2">${hc.desc}</p>
                </div>
                <div className="flex items-center justify-between pt-2 border-t border-gray-100">
                  <span className="font-extrabold text-sm text-gray-900">${formatRupiah(hc.price)}</span>
                  <button onClick=${() => navigate('homecare')} className="text-xs font-bold text-halo-primary hover:underline">
                    Pesan →
                  </button>
                </div>
              </div>
            `
          )}
        </div>
      </section>

      <!-- Baca Artikel Baru -->
      <section className="max-w-7xl mx-auto px-4 sm:px-6 space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-lg sm:text-xl font-extrabold text-gray-900">Baca Artikel Kesehatan Terbaru</h2>
          <button onClick=${() => navigate('articles')} className="px-4 py-1.5 rounded-lg border border-halo-primary text-halo-primary text-xs font-bold hover:bg-halo-primarySoft">
            Lihat Semua
          </button>
        </div>

        <div className="flex gap-2 overflow-x-auto no-scrollbar pb-1">
          ${articleChips.map(
            (chip) => html`
              <button
                key=${chip}
                onClick=${() => setArticleFilter(chip)}
                className=${`px-4 py-1.5 rounded-full text-xs font-semibold whitespace-nowrap border transition-colors ${
                  articleFilter === chip ? 'border-halo-primary bg-halo-primarySoft text-halo-primary' : 'border-gray-200 bg-white text-gray-700 hover:bg-gray-50'
                }`}
              >
                ${chip}
              </button>
            `
          )}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          ${filteredArticles.map(
            (art) => html`
              <button
                key=${art.id}
                onClick=${() => navigate('articles')}
                className="text-left bg-white rounded-2xl p-4 border border-gray-200/80 shadow-halo-card hover:border-halo-primary/40 transition-all flex flex-col justify-between gap-3"
              >
                <div>
                  <span className="text-[11px] font-bold text-halo-primary">${art.category}</span>
                  <h3 className="font-bold text-sm text-gray-900 mt-1 line-clamp-2">${art.title}</h3>
                  <p className="text-xs text-gray-500 mt-1.5 line-clamp-2">${art.summary}</p>
                </div>
                <div className="text-[11px] text-gray-400 pt-2 border-t border-gray-100">
                  Ditinjau oleh <span className="font-semibold text-gray-600">${art.reviewer}</span>
                </div>
              </button>
            `
          )}
        </div>
      </section>
    </div>
  `;
}
