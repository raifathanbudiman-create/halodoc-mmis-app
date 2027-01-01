import React, { useState, useEffect } from 'https://esm.sh/react@18.3.1';
import { html } from '../utils/html.js';
import { api } from '../api/client.js';
import { useApp } from '../context/AppContext.js';
import { formatRupiah } from '../utils/format.js';

export function HomecareBookingPage() {
  const { user, activeAddress, requestPayment, showToast } = useApp();
  const [services, setServices] = useState([]);
  const [labMitras, setLabMitras] = useState([]);
  const [selectedLabMitra, setSelectedLabMitra] = useState('');
  const [loading, setLoading] = useState(true);

  const [tab, setTab] = useState('homecare'); // homecare | offline | halofit
  const [selectedType, setSelectedType] = useState('Semua');
  const [bookingItem, setBookingItem] = useState(null);
  const [bookDate, setBookDate] = useState('2026-12-27');
  const [bookTime, setBookTime] = useState('09:00');
  const [bookMethod, setBookMethod] = useState('sampel_di_rumah');
  const [formError, setFormError] = useState('');

  useEffect(() => {
    (async () => {
      setLoading(true);
      try {
        const [res, mRes] = await Promise.all([
          api.get('/api/homecare/services'),
          api.get('/api/lab/mitra'),
        ]);
        setServices(res.services || []);
        const ml = mRes.mitras || [];
        setLabMitras(ml);
        if (ml.length > 0) setSelectedLabMitra(ml[0].id_mitra);
      } catch (err) {
        showToast(err.message || 'Gagal memuat layanan homecare.', 'error');
      } finally {
        setLoading(false);
      }
    })();
  }, [showToast]);

  const homecareList = services.filter((s) => s.grup === 'homecare');
  const hospitalList = services.filter((s) => s.grup === 'offline');
  const halofitList = services.filter((s) => s.grup === 'halofit');

  const types = ['Semua', 'Vaksin di Rumah', 'Paket Tes Lab', 'Vitamin Booster'];
  const filteredHomecare =
    selectedType === 'Semua' ? homecareList : homecareList.filter((h) => h.type === selectedType);

  const handleBookSubmit = (e) => {
    e.preventDefault();
    if (!bookDate || !bookTime) {
      setFormError('Tanggal dan jam kunjungan wajib diisi.');
      return;
    }
    setFormError('');
    requestPayment({
      type: bookingItem.grup === 'offline' ? 'Janji RS' : 'Lab',
      title: `${bookingItem.name} (${bookDate} ${bookTime})`,
      amount: bookingItem.price,
      meta: {
        id_layanan: bookingItem.id,
        tanggal: bookDate,
        jam: bookTime,
        metode: bookingItem.grup === 'offline' ? 'kunjungan' : bookMethod,
        id_mitra: selectedLabMitra || null,
      },
    });
    setBookingItem(null);
  };

  return html`
    <div className="pb-10 space-y-6">
      <!-- Magenta Header -->
      <section className="bg-halo-primary text-white pt-6 pb-8 px-4 sm:px-6">
        <div className="max-w-7xl mx-auto space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h1 className="text-2xl font-extrabold">Homecare, Lab & Janji Offline</h1>
              <p className="text-xs sm:text-sm text-pink-100">
                📍 Lokasi layanan: ${activeAddress ? `${activeAddress.label} — ${activeAddress.alamat_lengkap}` : 'Bandung, Jawa Barat'}
              </p>
            </div>
            <div className="flex bg-white/15 p-1 rounded-xl gap-1">
              ${[
                { id: 'homecare', label: '🏠 Homecare & Lab' },
                { id: 'offline', label: '🏥 Janji Offline RS' },
                { id: 'halofit', label: '🌿 Halofit GLP-1' },
              ].map(
                (t) => html`
                  <button
                    key=${t.id}
                    onClick=${() => setTab(t.id)}
                    className=${`px-3.5 py-1.5 rounded-lg text-xs font-bold transition-colors ${
                      tab === t.id ? 'bg-white text-halo-primary' : 'text-white hover:bg-white/10'
                    }`}
                  >
                    ${t.label}
                  </button>
                `
              )}
            </div>
          </div>
        </div>
      </section>

      <div className="max-w-7xl mx-auto px-4 sm:px-6 space-y-6">
        ${loading
          ? html`<div className="py-12 text-center text-sm text-gray-500">Memuat layanan Homecare & Lab...</div>`
          : html`
              ${tab === 'homecare' &&
              html`
                <div className="space-y-5">
                  <div className="flex gap-2 overflow-x-auto no-scrollbar pb-1">
                    ${types.map(
                      (tp) => html`
                        <button
                          key=${tp}
                          onClick=${() => setSelectedType(tp)}
                          className=${`px-4 py-2 rounded-full text-xs font-bold border whitespace-nowrap ${
                            selectedType === tp ? 'border-halo-primary bg-halo-primarySoft text-halo-primary' : 'border-gray-200 bg-white text-gray-700'
                          }`}
                        >
                          ${tp}
                        </button>
                      `
                    )}
                  </div>

                  <div className="bg-[#FDF0F3] rounded-3xl p-5 sm:p-6 space-y-4">
                    <div className="flex items-center justify-between">
                      <h2 className="text-lg font-extrabold text-gray-900">📈 Sering Dipesan (Homecare & Lab)</h2>
                      <span className="text-xs text-gray-600">Hasil Lab PDF terintegrasi ke RME (UC08)</span>
                    </div>

                    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
                      ${filteredHomecare.map(
                        (hc) => html`
                          <div key=${hc.id} className="bg-white rounded-2xl p-4 shadow-halo-card flex flex-col justify-between gap-3">
                            <div className="space-y-2">
                              <div className="flex items-center justify-between">
                                <span className="px-2.5 py-0.5 rounded-full bg-halo-primarySoft text-halo-primary text-[10px] font-bold">${hc.type}</span>
                                <span className="text-[11px] font-semibold text-gray-500">${hc.duration}</span>
                              </div>
                              <h3 className="font-bold text-sm text-gray-900">${hc.name}</h3>
                              <p className="text-xs text-gray-600 leading-relaxed">${hc.desc}</p>
                              ${hc.prepInfo && html`<p className="text-[11px] text-amber-800 bg-amber-50 px-2.5 py-1 rounded-lg">📋 Persiapan: ${hc.prepInfo}</p>`}
                              <p className="text-[11px] text-gray-400">Penyedia: ${hc.provider}</p>
                            </div>
                            <div className="pt-3 border-t border-gray-100 flex items-center justify-between">
                              <div className="font-extrabold text-sm text-gray-900">${formatRupiah(hc.price)}</div>
                              ${user.peran === 'pasien' &&
                              html`
                                <button onClick=${() => setBookingItem(hc)} className="px-4 py-1.5 rounded-lg bg-halo-primary hover:bg-halo-primaryHover text-white text-xs font-bold">
                                  Pesan
                                </button>
                              `}
                            </div>
                          </div>
                        `
                      )}
                    </div>
                  </div>
                </div>
              `}

              ${tab === 'offline' &&
              html`
                <div className="space-y-5">
                  <div className="bg-[#EDF3FA] border border-blue-100 rounded-2xl p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                    <div>
                      <h3 className="font-bold text-sm text-gray-900">Kenapa Buat Janji di Halodoc?</h3>
                      <p className="text-xs text-gray-600">Tanpa antre loket, jaminan kepastian jadwal, dan gratis pendampingan haloAssist di RS mitra.</p>
                    </div>
                    <span className="text-xs font-bold text-halo-primary">RS & Klinik di Sekitarmu</span>
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                    ${hospitalList.map(
                      (hosp) => html`
                        <div key=${hosp.id} className="bg-white rounded-2xl p-5 border border-gray-200 shadow-halo-card flex flex-col justify-between gap-4">
                          <div className="space-y-2.5">
                            <div className="flex items-center justify-between">
                              <span className="px-2.5 py-0.5 rounded-full bg-amber-50 text-amber-700 text-xs font-bold">★ ${(hosp.rating || 5).toFixed(1)}</span>
                              <span className="px-2.5 py-0.5 rounded-full bg-gray-100 text-gray-700 text-xs font-semibold">📍 ${hosp.distanceKm} km</span>
                            </div>
                            ${hosp.haloAssist &&
                            html`<span className="inline-block px-2.5 py-0.5 rounded-md bg-halo-plum text-white text-[10px] font-bold">haloAssist • GRATIS PENDAMPINGAN</span>`}
                            <h3 className="font-extrabold text-base text-gray-900">${hosp.name}</h3>
                            <p className="text-xs text-gray-500">${hosp.type} • ${hosp.address}</p>
                            <div className="flex flex-wrap gap-1.5 pt-1">
                              ${(hosp.specialties || []).map(
                                (sp) => html`<span key=${sp} className="px-2 py-0.5 rounded-md bg-halo-tintBlue text-[#1E3A8A] text-[10px] font-semibold">${sp}</span>`
                              )}
                            </div>
                          </div>

                          ${user.peran === 'pasien' &&
                          html`
                            <button onClick=${() => setBookingItem(hosp)} className="w-full py-2 rounded-xl border border-halo-primary text-halo-primary hover:bg-halo-primarySoft font-bold text-xs transition-colors">
                              Buat Janji Kunjungan (${formatRupiah(hosp.price)})
                            </button>
                          `}
                        </div>
                      `
                    )}
                  </div>
                </div>
              `}

              ${tab === 'halofit' &&
              html`
                <div className="space-y-6">
                  <div className="bg-halo-emeraldDark text-white rounded-3xl p-6 sm:p-8 flex flex-col md:flex-row items-start md:items-center justify-between gap-6">
                    <div className="space-y-2 max-w-xl">
                      <div className="text-xs font-bold uppercase tracking-wider text-emerald-200">halofit by halodoc</div>
                      <h2 className="text-2xl sm:text-3xl font-extrabold">Program Turun Berat Badan Klinis & Personal</h2>
                      <p className="text-sm text-emerald-100">Diawasi langsung oleh dokter dan spesialis gizi. Pilih paket sesuai kebutuhanmu.</p>
                    </div>
                    ${user.peran === 'pasien' && halofitList[1] &&
                    html`
                      <button onClick=${() => setBookingItem(halofitList[1])} className="px-6 py-3 rounded-full bg-white text-halo-emeraldDark font-extrabold text-sm hover:bg-emerald-50 shrink-0">
                        Dapatkan Program Halofit →
                      </button>
                    `}
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                    ${halofitList.map(
                      (pkg) => html`
                        <div key=${pkg.id} className="bg-white rounded-2xl p-5 border border-gray-200 shadow-halo-card flex flex-col justify-between gap-4">
                          <div>
                            <span className="px-2.5 py-0.5 rounded-full bg-emerald-50 text-halo-emeraldDark text-[11px] font-bold">${pkg.badge}</span>
                            <h3 className="font-bold text-base text-gray-900 mt-2">${pkg.name}</h3>
                            <p className="text-xs text-gray-600 mt-1">${pkg.desc}</p>
                          </div>
                          <div className="flex items-center justify-between pt-3 border-t border-gray-100">
                            <span className="font-extrabold text-sm text-gray-900">${formatRupiah(pkg.price)}</span>
                            ${user.peran === 'pasien' &&
                            html`
                              <button onClick=${() => setBookingItem(pkg)} className="px-4 py-1.5 rounded-lg bg-halo-emeraldDark text-white text-xs font-bold hover:bg-halo-emerald">
                                Pilih Paket
                              </button>
                            `}
                          </div>
                        </div>
                      `
                    )}
                  </div>
                </div>
              `}
            `}
      </div>

      <!-- Booking Modal -->
      ${bookingItem &&
      html`
        <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4" role="dialog" aria-modal="true">
          <form onSubmit=${handleBookSubmit} className="bg-white rounded-2xl max-w-md w-full p-5 space-y-4 shadow-halo-elevated">
            <div className="flex justify-between items-start">
              <div>
                <h3 className="font-bold text-base text-gray-900">Formulir Pemesanan Layanan</h3>
                <p className="text-xs text-halo-primary font-semibold">${bookingItem.name}</p>
              </div>
              <button type="button" onClick=${() => setBookingItem(null)} className="text-gray-400 hover:text-gray-700 font-bold">✕</button>
            </div>

            ${formError && html`<div className="p-2.5 rounded-lg bg-red-50 text-red-700 text-xs font-semibold">${formError}</div>`}

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-bold text-gray-700 mb-1">Tanggal</label>
                <input type="date" value=${bookDate} onChange=${(e) => setBookDate(e.target.value)} className="w-full border border-gray-300 rounded-xl px-3 py-2 text-xs" required />
              </div>
              <div>
                <label className="block text-xs font-bold text-gray-700 mb-1">Jam</label>
                <select value=${bookTime} onChange=${(e) => setBookTime(e.target.value)} className="w-full border border-gray-300 rounded-xl px-3 py-2 text-xs">
                  <option value="09:00">09:00 WIB</option>
                  <option value="11:00">11:00 WIB</option>
                  <option value="14:00">14:00 WIB</option>
                  <option value="16:30">16:30 WIB</option>
                </select>
              </div>
            </div>

            ${bookingItem.grup !== 'offline' &&
            html`
              <div className="space-y-3">
                <div>
                  <label className="block text-xs font-bold text-gray-700 mb-1">Metode Pengambilan / Layanan</label>
                  <select value=${bookMethod} onChange=${(e) => setBookMethod(e.target.value)} className="w-full border border-gray-300 rounded-xl px-3 py-2 text-xs">
                    <option value="sampel_di_rumah">Kunjungan Tenaga Medis ke Rumah (Homecare)</option>
                    <option value="kunjungan">Datang Langsung ke Klinik / Lab Mitra</option>
                  </select>
                </div>
                ${labMitras.length > 0 &&
                html`
                  <div>
                    <label className="block text-xs font-bold text-gray-700 mb-1">Laboratorium Mitra (FR-08.3)</label>
                    <select value=${selectedLabMitra} onChange=${(e) => setSelectedLabMitra(e.target.value)} className="w-full border border-gray-300 rounded-xl px-3 py-2 text-xs">
                      ${labMitras.map((m) => html`<option key=${m.id_mitra} value=${m.id_mitra}>${m.nama_mitra}</option>`)}
                    </select>
                  </div>
                `}
              </div>
            `}
            ${bookingItem.prepInfo &&
            html`
              <div className="p-2.5 rounded-xl bg-amber-50 border border-amber-200 text-xs text-amber-900">
                <strong>Persiapan Pasien (FR-08.1):</strong> ${bookingItem.prepInfo}
              </div>
            `}

            <div className="p-3 rounded-xl bg-gray-50 text-xs text-gray-600">
              Alamat: <strong>${activeAddress ? activeAddress.alamat_lengkap : 'Bandung'}</strong>
            </div>

            <div className="flex gap-2.5 pt-1">
              <button type="button" onClick=${() => setBookingItem(null)} className="flex-1 py-2.5 rounded-xl border border-gray-300 text-xs font-bold">Batal</button>
              <button type="submit" className="flex-1 py-2.5 rounded-xl bg-halo-primary text-white text-xs font-bold">Lanjut Bayar (${formatRupiah(bookingItem.price)})</button>
            </div>
          </form>
        </div>
      `}
    </div>
  `;
}
