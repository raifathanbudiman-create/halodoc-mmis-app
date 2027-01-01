import React, { useState, useEffect, useCallback } from 'https://esm.sh/react@18.3.1';
import { html } from '../utils/html.js';
import { api } from '../api/client.js';
import { useApp } from '../context/AppContext.js';
import { formatRupiah, statusBadgeClass } from '../utils/format.js';
import { InsightsPage } from './InsightsPage.js?v=20261226';

export function DashboardPage() {
  const { user, refreshProfile, addresses, showToast, navigate, logout } = useApp();

  const [tab, setTab] = useState('profile'); // profile | rme | transactions | settings
  const [trxFilter, setTrxFilter] = useState('Semua');

  // Metrics editor
  const [editingMetrics, setEditingMetrics] = useState(false);
  const [heightInput, setHeightInput] = useState(user.pasien?.tinggi_cm || 165);
  const [weightInput, setWeightInput] = useState(user.pasien?.berat_kg || 60);
  const [alergiInput, setAlergiInput] = useState(user.pasien?.alergi || '');

  // Reminders
  const [reminders, setReminders] = useState(user.pasien?.pengingat_obat || []);
  const [newRemName, setNewRemName] = useState('');
  const [newRemTime, setNewRemTime] = useState('20:00 WIB');

  // Family Care (FR-01.10)
  const [familyList, setFamilyList] = useState([]);
  const [famNama, setFamNama] = useState('');
  const [famHub, setFamHub] = useState('Anak');
  const [famDob, setFamDob] = useState('2015-04-10');
  const [famJk, setFamJk] = useState('L');
  const [famAlergi, setFamAlergi] = useState('Tidak ada data alergi');

  // RME Search & Filter (FR-05.8)
  const [rmeQuery, setRmeQuery] = useState('');
  const [rmeIcdFilter, setRmeIcdFilter] = useState('');
  const [rmeDateFrom, setRmeDateFrom] = useState('');

  // DB Collections
  const [rmeList, setRmeList] = useState([]);
  const [sharedAccess, setSharedAccess] = useState([]);
  const [doctors, setDoctors] = useState([]);
  const [shareDocId, setShareDocId] = useState('');
  const [prescriptions, setPrescriptions] = useState([]);
  const [labOrders, setLabOrders] = useState([]);
  const [transactions, setTransactions] = useState([]);
  const [notifPrefs, setNotifPrefs] = useState([]);
  const [loading, setLoading] = useState(false);

  // Review Modal with custom text <= 500 chars (FR-02.7)
  const [reviewTarget, setReviewTarget] = useState(null);
  const [reviewStars, setReviewStars] = useState(5);
  const [reviewText, setReviewText] = useState('');

  // New Address Form (with GPS lat/lng FR-07.5)
  const [addrLabel, setAddrLabel] = useState('');
  const [addrFull, setAddrFull] = useState('');
  const [addrNote, setAddrNote] = useState('');
  const [addrLat, setAddrLat] = useState('-6.917464');
  const [addrLng, setAddrLng] = useState('107.619123');
  const [addrPhone, setAddrPhone] = useState(user.nomor_ponsel || '');

  // Accessibility text zoom 100%-200% (UI-04 / NFR-29)
  const [textZoom, setTextZoom] = useState(() => Number(localStorage.getItem('halodoc_text_zoom') || 100));

  useEffect(() => {
    document.documentElement.style.fontSize = `${textZoom}%`;
    localStorage.setItem('halodoc_text_zoom', String(textZoom));
  }, [textZoom]);

  useEffect(() => {
    setHeightInput(user.pasien?.tinggi_cm || 165);
    setWeightInput(user.pasien?.berat_kg || 60);
    setAlergiInput(user.pasien?.alergi || '');
    setReminders(user.pasien?.pengingat_obat || []);
  }, [user]);

  const isPasien = user.peran === 'pasien';

  const loadDashboardData = useCallback(async () => {
    if (!isPasien) return;
    setLoading(true);
    try {
      const rmeParams = new URLSearchParams();
      if (rmeQuery) rmeParams.set('q', rmeQuery);
      if (rmeIcdFilter) rmeParams.set('icd10', rmeIcdFilter);
      if (rmeDateFrom) rmeParams.set('from_date', rmeDateFrom);

      const [rmeRes, rxRes, labRes, trxRes, docRes, notifRes, famRes] = await Promise.all([
        api.get(`/api/rme?${rmeParams.toString()}`),
        api.get('/api/prescriptions'),
        api.get('/api/lab/orders'),
        api.get(`/api/transactions?type=${encodeURIComponent(trxFilter)}`),
        api.get('/api/doctors'),
        api.get('/api/notifications'),
        api.get('/api/profile/family'),
      ]);
      setRmeList(rmeRes.rme || []);
      setSharedAccess(rmeRes.shared_access || []);
      setPrescriptions(rxRes.prescriptions || []);
      setLabOrders(labRes.lab_orders || []);
      setTransactions(trxRes.transactions || []);
      setDoctors(docRes.doctors || []);
      setNotifPrefs(notifRes.preferences || []);
      setFamilyList(famRes.family || []);
      if (docRes.doctors?.length > 0) {
        setShareDocId((prev) => prev || docRes.doctors[0].id_dokter);
      }
    } catch (err) {
      showToast(err.message || 'Gagal memuat data dasbor.', 'error');
    } finally {
      setLoading(false);
    }
  }, [isPasien, trxFilter, rmeQuery, rmeIcdFilter, rmeDateFrom, showToast]);

  useEffect(() => {
    loadDashboardData();
  }, [loadDashboardData]);

  const tinggi = user.pasien?.tinggi_cm || 165;
  const berat = user.pasien?.berat_kg || 60;
  const bmi = (berat / Math.pow(tinggi / 100, 2)).toFixed(1);
  const bmiLabel = bmi < 18.5 ? 'Berat Badan Kurang' : bmi < 25 ? 'Normal (Ideal)' : bmi < 30 ? 'Berlebih' : 'Obesitas';
  const lang = user.pasien?.bahasa || 'ID';

  const handleSaveMetrics = async () => {
    try {
      await api.put('/api/profile/metrics', {
        tinggi_cm: Number(heightInput),
        berat_kg: Number(weightInput),
        alergi: alergiInput,
      });
      await refreshProfile();
      setEditingMetrics(false);
      showToast('Data profil kesehatan & BMI tersimpan ke database.');
    } catch (err) {
      showToast(err.message || 'Gagal menyimpan metrik.', 'error');
    }
  };

  const persistReminders = async (updated) => {
    setReminders(updated);
    try {
      await api.put('/api/profile/reminders', { reminders: updated });
      await refreshProfile();
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  const handleAddReminder = async (e) => {
    e.preventDefault();
    if (!newRemName.trim()) return;
    const updated = [...reminders, { id: Date.now(), name: newRemName.trim(), time: newRemTime, taken: false }];
    setNewRemName('');
    await persistReminders(updated);
    showToast('Pengingat obat ditambahkan.');
  };

  const handleAddFamily = async (e) => {
    e.preventDefault();
    if (!famNama.trim()) return;
    try {
      const res = await api.post('/api/profile/family', {
        nama: famNama.trim(),
        hubungan: famHub,
        tanggal_lahir: famDob,
        jenis_kelamin: famJk,
        alergi: famAlergi,
      });
      setFamNama('');
      showToast(res.message);
      await loadDashboardData();
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  const handleDeleteFamily = async (idKel) => {
    try {
      await api.del(`/api/profile/family/${idKel}`);
      showToast('Profil keluarga dihapus.');
      await loadDashboardData();
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  const handleShareRme = async (idDokter, status) => {
    try {
      const res = await api.post('/api/rme/access', { id_dokter: idDokter, status });
      showToast(res.message);
      await loadDashboardData();
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  const handleConfirmReceived = async (orderId) => {
    try {
      await api.patch(`/api/pharmacy/orders/${orderId}/status`, { status: 'selesai' });
      showToast('Pesanan obat dikonfirmasi selesai.');
      await loadDashboardData();
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  const handleCancelOrder = async (orderId) => {
    if (!window.confirm('Batalkan pesanan obat ini? Dana akan dikembalikan 100% dan stok dipulihkan (FR-07.3).')) return;
    try {
      await api.patch(`/api/pharmacy/orders/${orderId}/status`, { status: 'dibatalkan' });
      showToast('Pesanan dibatalkan & pengembalian dana diproses.');
      await loadDashboardData();
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  const handleSubmitReview = async (e) => {
    e.preventDefault();
    if (!reviewTarget) return;
    try {
      if (reviewTarget.type === 'Konsultasi') {
        await api.post(`/api/consultations/${reviewTarget.id}/review`, {
          peringkat: reviewStars,
          teks: reviewText.trim() || 'Sangat membantu.',
        });
      } else if (reviewTarget.type === 'Obat') {
        await api.post(`/api/pharmacy/orders/${reviewTarget.id}/rate`, { penilaian: reviewStars });
      }
      showToast(`Terima kasih! Penilaian ★${reviewStars} tersimpan.`);
      setReviewTarget(null);
      setReviewText('');
      await loadDashboardData();
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  const handleAddAddress = async (e) => {
    e.preventDefault();
    try {
      await api.post('/api/addresses', {
        label: addrLabel,
        alamat_lengkap: addrFull,
        lintang: addrLat ? Number(addrLat) : null,
        bujur: addrLng ? Number(addrLng) : null,
        catatan: addrNote,
        telepon_penerima: addrPhone,
      });
      setAddrLabel('');
      setAddrFull('');
      setAddrNote('');
      await refreshProfile();
      showToast('Alamat pengiriman & koordinat GPS disimpan.');
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  const handleDeleteAddress = async (idAlamat) => {
    try {
      await api.del(`/api/addresses/${idAlamat}`);
      await refreshProfile();
      showToast('Alamat dihapus.');
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  const handleUpdateLang = async (newLang) => {
    try {
      await api.put('/api/profile/settings', { bahasa: newLang });
      await refreshProfile();
      showToast(`Bahasa diubah ke ${newLang}`);
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  const handleToggleNotifPref = async (pref) => {
    if (pref.locked) {
      showToast('Notifikasi keamanan & pembayaran wajib aktif sesuai FR-11.6.', 'error');
      return;
    }
    try {
      await api.put('/api/profile/settings', {
        preferensi: [{ id_preferensi: pref.id_preferensi, aktif: !pref.aktif }],
      });
      await loadDashboardData();
      showToast('Preferensi notifikasi diperbarui.');
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  const handleRevokeConsent = async () => {
    if (!window.confirm('Cabut persetujuan pemrosesan data non-wajib (UU PDP No. 27/2022)? RME tetap diretensi sesuai Permenkes 24/2022.')) return;
    try {
      const res = await api.post('/api/profile/consent/revoke', {});
      await refreshProfile();
      showToast(res.message);
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  const handleDeleteAccount = async () => {
    if (!window.confirm('PERINGATAN: Anda yakin ingin menonaktifkan/menghapus akun ini secara permanen? Data RME tetap disimpan aman sesuai peraturan retensi Permenkes 24/2022.')) return;
    try {
      const res = await api.del('/api/profile/account');
      showToast(res.message);
      window.location.reload();
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  const handleClearMediaCache = () => {
    const zoomKeep = localStorage.getItem('halodoc_text_zoom');
    localStorage.clear();
    if (zoomKeep) localStorage.setItem('halodoc_text_zoom', zoomKeep);
    showToast('Cache media lokal perangkat berhasil dibersihkan (HW-04).');
  };

  if (!isPasien) {
    const roleMeta =
      user.peran === 'dokter'
        ? `${user.dokter?.spesialisasi || 'Dokter'} • STR: ${user.dokter?.nomor_str || '-'} • SIP: ${user.dokter?.nomor_sip || '-'}`
        : user.peran === 'mitra'
        ? `${user.mitra?.nama_mitra || 'Mitra'} (${user.mitra?.jenis || '-'})`
        : `Admin ${user.admin?.peran_admin || 'Operasional'} Halodoc MMIS`;

    return html`
      <div className="pb-10 space-y-6">
        <section className="bg-halo-primary text-white pt-6 pb-14 px-4 sm:px-6">
          <div className="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-3">
            <div>
              <h1 className="text-2xl font-extrabold">Profil & Visualisasi Data Saya</h1>
              <p className="text-xs text-pink-100">Ringkasan identitas akun serta analitik kinerja terpersonalisasi</p>
            </div>
            <div className="flex gap-2">
              <button onClick=${() => navigate('portal')} className="px-4 py-1.5 rounded-xl bg-white text-halo-primary text-xs font-bold">
                🛡️ Ke Portal ${user.peran.toUpperCase()}
              </button>
              <button onClick=${logout} className="px-4 py-1.5 rounded-xl bg-white/15 hover:bg-white/25 text-white text-xs font-bold">
                🚪 Keluar Akun
              </button>
            </div>
          </div>
        </section>

        <div className="max-w-7xl mx-auto px-4 sm:px-6 -mt-10 space-y-6">
          <div className="bg-white rounded-3xl p-5 sm:p-6 shadow-halo-elevated border border-pink-100 flex flex-wrap items-center justify-between gap-4">
            <div>
              <span className="inline-block px-2.5 py-0.5 rounded-full bg-halo-primarySoft text-halo-primary text-[11px] font-bold uppercase mb-1">${user.peran}</span>
              <h2 className="text-xl font-extrabold text-gray-900">${user.nama}</h2>
              <p className="text-sm text-gray-600">${roleMeta}</p>
              <p className="text-xs text-gray-400 mt-0.5">${user.email} • ${user.nomor_ponsel}</p>
            </div>
          </div>

          <${InsightsPage} embedded=${true} />
        </div>
      </div>
    `;
  }

  return html`
    <div className="pb-10 space-y-6">
      <section className="bg-halo-primary text-white pt-6 pb-14 px-4 sm:px-6">
        <div className="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-extrabold">Profil & Riwayat Kesehatan</h1>
            <p className="text-xs text-pink-100">
              Persetujuan UU PDP: <strong>${(user.pasien?.consent_status || 'diberikan').toUpperCase()}</strong> (${user.pasien?.consent_at || '-'} • ${user.pasien?.consent_version || 'v1.2'})
            </p>
          </div>
          <button onClick=${logout} className="px-4 py-1.5 rounded-xl bg-white/15 hover:bg-white/25 text-white text-xs font-bold">
            🚪 Keluar Akun
          </button>
        </div>
      </section>

      <div className="max-w-7xl mx-auto px-4 sm:px-6 -mt-10 space-y-6">
        <div className="bg-white rounded-3xl p-5 sm:p-6 shadow-halo-elevated border border-pink-100 space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <h2 className="text-xl font-extrabold text-halo-primary">${user.nama}</h2>
              <p className="text-sm text-gray-600">
                ${user.pasien?.jenis_kelamin_label || '-'} | ${user.pasien?.umur ?? '-'} Tahun • Alergi: <strong>${user.pasien?.alergi || 'Tidak ada'}</strong>
              </p>
              <p className="text-xs text-gray-400 mt-0.5">${user.email} • ${user.nomor_ponsel}</p>
            </div>
            <button
              onClick=${() => setEditingMetrics((v) => !v)}
              className="px-4 py-1.5 rounded-lg border border-halo-primary text-halo-primary text-xs font-bold hover:bg-halo-primarySoft"
            >
              ${editingMetrics ? 'Tutup' : 'Ubah Tinggi / Berat / Alergi'}
            </button>
          </div>

          ${editingMetrics &&
          html`
            <div className="p-4 rounded-2xl bg-gray-50 border border-gray-200 flex flex-wrap items-end gap-3">
              <div>
                <label className="block text-xs font-bold text-gray-700 mb-1">Tinggi (cm)</label>
                <input type="number" min="50" max="250" value=${heightInput} onChange=${(e) => setHeightInput(e.target.value)} className="w-28 border border-gray-300 rounded-lg px-3 py-1.5 text-sm bg-white" />
              </div>
              <div>
                <label className="block text-xs font-bold text-gray-700 mb-1">Berat (kg)</label>
                <input type="number" min="10" max="300" step="0.5" value=${weightInput} onChange=${(e) => setWeightInput(e.target.value)} className="w-28 border border-gray-300 rounded-lg px-3 py-1.5 text-sm bg-white" />
              </div>
              <div className="flex-1 min-w-[180px]">
                <label className="block text-xs font-bold text-gray-700 mb-1">Riwayat Alergi</label>
                <input type="text" value=${alergiInput} onChange=${(e) => setAlergiInput(e.target.value)} className="w-full border border-gray-300 rounded-lg px-3 py-1.5 text-sm bg-white" />
              </div>
              <button onClick=${handleSaveMetrics} className="px-4 py-2 rounded-lg bg-halo-primary text-white text-xs font-bold">
                Simpan ke DB
              </button>
            </div>
          `}

          <div className="grid grid-cols-3 gap-3 bg-[#FDF0F3] rounded-2xl p-4 text-center">
            <div>
              <div className="text-xs text-gray-500">Tinggi</div>
              <div className="font-extrabold text-base text-gray-900">${tinggi} cm</div>
            </div>
            <div>
              <div className="text-xs text-gray-500">Berat</div>
              <div className="font-extrabold text-base text-gray-900">${berat} kg</div>
            </div>
            <div>
              <div className="text-xs text-gray-500">BMI (${bmiLabel})</div>
              <div className="font-extrabold text-base text-halo-primary">${bmi}</div>
            </div>
          </div>
        </div>

        <!-- Sub-navigation tabs -->
        <div className="flex gap-2 overflow-x-auto no-scrollbar pb-1">
          ${[
            { id: 'profile', label: '📊 Profil & Visualisasi Kesehatan' },
            { id: 'rme', label: `📋 RME, Resep & Lab (${rmeList.length})` },
            { id: 'transactions', label: `🧾 Riwayat Transaksi (${transactions.length})` },
            { id: 'settings', label: '⚙️ Pengaturan, Privasi & Alamat' },
          ].map(
            (t) => html`
              <button
                key=${t.id}
                onClick=${() => setTab(t.id)}
                className=${`px-4 py-2 rounded-xl text-xs font-bold whitespace-nowrap border transition-colors ${
                  tab === t.id ? 'border-halo-primary bg-halo-primary text-white' : 'border-gray-200 bg-white text-gray-700 hover:bg-gray-50'
                }`}
              >
                ${t.label}
              </button>
            `
          )}
        </div>

        <!-- TAB 1: Personalized Data Visualization (EXCLUSIVELY on Profile Page) + Reminders + Family Care -->
        ${tab === 'profile' &&
        html`
          <div className="space-y-6">
            <${InsightsPage} embedded=${true} />

            <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
              <div className="bg-white rounded-2xl p-5 border border-gray-200 shadow-halo-card space-y-3">
                <h3 className="font-bold text-base text-gray-900">⏰ Pengingat Obat Harian</h3>
                <div className="space-y-2">
                  ${reminders.length === 0
                    ? html`<p className="text-xs text-gray-400">Belum ada pengingat obat.</p>`
                    : reminders.map(
                        (rem) => html`
                          <div key=${rem.id} className="flex items-center justify-between p-3 rounded-xl bg-gray-50">
                            <label className="flex items-center gap-3 cursor-pointer flex-1">
                              <input
                                type="checkbox"
                                checked=${rem.taken}
                                onChange=${() => persistReminders(reminders.map((r) => (r.id === rem.id ? { ...r, taken: !r.taken } : r)))}
                                className="accent-halo-primary w-4 h-4"
                              />
                              <div>
                                <div className=${`text-sm font-semibold ${rem.taken ? 'line-through text-gray-400' : 'text-gray-900'}`}>${rem.name}</div>
                                <div className="text-xs text-gray-500">${rem.time}</div>
                              </div>
                            </label>
                            <button onClick=${() => persistReminders(reminders.filter((r) => r.id !== rem.id))} className="text-xs text-red-500 font-bold px-2">✕</button>
                          </div>
                        `
                      )}
                </div>
                <form onSubmit=${handleAddReminder} className="flex gap-2 pt-2 border-t border-gray-100">
                  <input type="text" value=${newRemName} onChange=${(e) => setNewRemName(e.target.value)} placeholder="Tambah obat (mis. Vitamin C)" className="flex-1 border border-gray-200 rounded-xl px-3 py-1.5 text-xs" />
                  <input type="text" value=${newRemTime} onChange=${(e) => setNewRemTime(e.target.value)} className="w-24 border border-gray-200 rounded-xl px-2 py-1.5 text-xs" />
                  <button type="submit" className="px-3 py-1.5 rounded-xl bg-halo-primary text-white text-xs font-bold">+</button>
                </form>
              </div>

              <!-- Family Care Sub-profiles (FR-01.10) -->
              <div className="bg-white rounded-2xl p-5 border border-gray-200 shadow-halo-card space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="font-bold text-base text-gray-900">👨‍👩‍👧 Profil Keluarga (Family Care • FR-01.10)</h3>
                  <span className="text-xs font-bold text-halo-primary">${formatRupiah(user.pasien?.halocoins || 0)} Coins</span>
                </div>
                <div className="space-y-2">
                  ${familyList.length === 0
                    ? html`<p className="text-xs text-gray-400">Belum ada sub-profil anggota keluarga.</p>`
                    : familyList.map(
                        (f) => html`
                          <div key=${f.id_keluarga} className="flex items-center justify-between p-2.5 rounded-xl bg-gray-50 text-xs">
                            <div>
                              <span className="font-bold text-gray-900">${f.nama}</span>
                              <span className="ml-1.5 px-2 py-0.5 rounded-full bg-pink-50 text-halo-primary text-[10px] font-bold">${f.hubungan}</span>
                              <div className="text-[11px] text-gray-500">${f.jenis_kelamin === 'L' ? 'Laki-laki' : 'Perempuan'} • Lahir: ${f.tanggal_lahir} • Alergi: ${f.alergi}</div>
                            </div>
                            <button onClick=${() => handleDeleteFamily(f.id_keluarga)} className="text-red-500 font-bold px-2">Hapus</button>
                          </div>
                        `
                      )}
                </div>
                <form onSubmit=${handleAddFamily} className="grid grid-cols-2 sm:grid-cols-4 gap-2 pt-2 border-t border-gray-100">
                  <input type="text" required value=${famNama} onChange=${(e) => setFamNama(e.target.value)} placeholder="Nama anggota" className="col-span-2 border border-gray-200 rounded-xl px-3 py-1.5 text-xs" />
                  <select value=${famHub} onChange=${(e) => setFamHub(e.target.value)} className="border border-gray-200 rounded-xl px-2 py-1.5 text-xs">
                    <option value="Anak">Anak</option>
                    <option value="Pasangan">Pasangan</option>
                    <option value="Orang Tua">Orang Tua</option>
                  </select>
                  <button type="submit" className="px-3 py-1.5 rounded-xl bg-halo-primary text-white text-xs font-bold">+ Tambah</button>
                </form>
              </div>
            </div>
          </div>
        `}

        <!-- TAB 2: RME (with Search/Filter, Real PDF & HL7 FHIR), Prescription PDF & Lab PDF -->
        ${tab === 'rme' &&
        html`
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <div className="space-y-4">
              <div className="space-y-2">
                <h3 className="font-bold text-base text-gray-900">Linimasa Rekam Medis Elektronik (RME • UC05)</h3>
                <!-- FR-05.8 Search & Filter RME -->
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 bg-white p-3 rounded-2xl border border-gray-200">
                  <input type="text" value=${rmeQuery} onChange=${(e) => setRmeQuery(e.target.value)} placeholder="Cari dokter / keluhan..." className="border border-gray-200 rounded-xl px-3 py-1.5 text-xs" />
                  <input type="text" value=${rmeIcdFilter} onChange=${(e) => setRmeIcdFilter(e.target.value)} placeholder="Kode ICD-10 (mis. J06)" className="border border-gray-200 rounded-xl px-3 py-1.5 text-xs font-mono" />
                  <input type="date" value=${rmeDateFrom} onChange=${(e) => setRmeDateFrom(e.target.value)} className="border border-gray-200 rounded-xl px-3 py-1.5 text-xs" />
                </div>
              </div>

              ${rmeList.length === 0
                ? html`<div className="bg-white rounded-2xl p-6 border border-gray-200 text-xs text-gray-500">Belum ada entri RME yang cocok dengan filter.</div>`
                : rmeList.map(
                    (rme) => html`
                      <div key=${rme.id_entri} className="bg-white rounded-2xl p-5 border border-gray-200 shadow-halo-card space-y-3">
                        <div className="flex items-center justify-between">
                          <span className="text-xs font-bold text-halo-primary">${rme.waktu_dibuat} • v${rme.versi}</span>
                          <span className="px-2 py-0.5 rounded-md bg-emerald-50 text-emerald-700 text-[10px] font-bold uppercase">${rme.status_rme}</span>
                        </div>
                        <div>
                          <h4 className="font-bold text-sm text-gray-900">${rme.nama_dokter} (${rme.spesialisasi})</h4>
                          <div className="text-xs font-semibold text-gray-800 mt-1">Diagnosis ICD-10: <span className="font-mono bg-pink-50 text-halo-primary px-1.5 py-0.5 rounded">${rme.diagnosis_icd10}</span></div>
                        </div>
                        <div className="text-xs text-gray-600 space-y-1 bg-gray-50 p-3 rounded-xl">
                          <div><strong>Keluhan:</strong> ${rme.keluhan_utama}</div>
                          <div><strong>Anamnesis:</strong> ${rme.anamnesis}</div>
                          <div><strong>Tata Laksana:</strong> ${rme.rencana_tata_laksana}</div>
                        </div>
                        ${rme.addendums?.length > 0 &&
                        html`
                          <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 text-xs space-y-1">
                            <div className="font-bold text-amber-900">📝 Riwayat Addendum (${rme.addendums.length})</div>
                            ${rme.addendums.map(
                              (ad) => html`<div key=${ad.id_addendum} className="text-amber-800">• [${ad.waktu}] ${ad.penulis}: ${ad.nilai_sesudah}</div>`
                            )}
                          </div>
                        `}
                        <div className="flex flex-wrap justify-end gap-2">
                          <a href=${`/api/rme/${rme.id_entri}/fhir`} target="_blank" className="px-3 py-1.5 rounded-lg border border-blue-200 text-blue-700 text-xs font-bold hover:bg-blue-50">
                            🔗 Ekspor HL7 FHIR JSON
                          </a>
                          <a href=${`/api/rme/${rme.id_entri}/export`} target="_blank" className="px-3 py-1.5 rounded-lg bg-halo-primary text-white text-xs font-bold hover:bg-halo-primaryHover">
                            📄 Unduh Ringkasan PDF
                          </a>
                        </div>
                      </div>
                    `
                  )}

              <!-- RME Access Sharing & Pending Requests (UC05 / FR-05.10) -->
              <div className="bg-white rounded-2xl p-5 border border-gray-200 shadow-halo-card space-y-3">
                <h4 className="font-bold text-sm text-gray-900">🔐 Kontrol Akses RME untuk Dokter Lain (akses_rme)</h4>
                <div className="flex gap-2">
                  <select value=${shareDocId} onChange=${(e) => setShareDocId(e.target.value)} className="flex-1 border border-gray-200 rounded-xl px-3 py-2 text-xs">
                    ${doctors.map((d) => html`<option key=${d.id_dokter} value=${d.id_dokter}>${d.nama} (${d.spesialisasi})</option>`)}
                  </select>
                  <button onClick=${() => shareDocId && handleShareRme(shareDocId, 'disetujui')} className="px-3.5 py-2 rounded-xl bg-halo-emerald text-white text-xs font-bold">
                    Berikan Akses
                  </button>
                </div>
                ${sharedAccess.map(
                  (g) => html`
                    <div key=${g.id_akses} className="flex items-center justify-between text-xs p-2.5 rounded-xl bg-gray-50 gap-2">
                      <div>
                        <span className="font-bold">${g.nama_dokter}</span>
                        <span className=${`ml-2 px-2 py-0.5 rounded-full text-[10px] font-bold ${statusBadgeClass(g.status)}`}>${g.status}</span>
                      </div>
                      <div className="flex gap-2">
                        ${g.status === 'diminta' &&
                        html`
                          <button onClick=${() => handleShareRme(g.id_dokter, 'disetujui')} className="text-emerald-700 font-bold hover:underline">Setujui</button>
                          <button onClick=${() => handleShareRme(g.id_dokter, 'ditolak')} className="text-red-600 font-bold hover:underline">Tolak</button>
                        `}
                        ${g.status === 'disetujui' &&
                        html`<button onClick=${() => handleShareRme(g.id_dokter, 'dicabut')} className="text-red-600 font-bold hover:underline">Cabut</button>`}
                      </div>
                    </div>
                  `
                )}
              </div>
            </div>

            <div className="space-y-4">
              <h3 className="font-bold text-base text-gray-900">Resep Elektronik & Fisik (UC06)</h3>
              ${prescriptions.length === 0
                ? html`<div className="bg-white rounded-2xl p-6 border border-gray-200 text-xs text-gray-500">Belum ada resep.</div>`
                : prescriptions.map(
                    (rx) => html`
                      <div key=${rx.id_resep} className="bg-white rounded-2xl p-5 border border-gray-200 shadow-halo-card space-y-2.5">
                        <div className="flex items-center justify-between">
                          <span className="font-bold text-sm text-gray-900 font-mono">${rx.kode_verifikasi}</span>
                          <span className=${`px-2.5 py-0.5 rounded-full text-[11px] font-bold uppercase ${statusBadgeClass(rx.status)}`}>${rx.status}</span>
                        </div>
                        <div className="text-xs text-gray-500">Sumber: ${rx.sumber} • Dokter: ${rx.nama_dokter}</div>
                        <ul className="text-xs text-gray-700 space-y-1 bg-gray-50 p-3 rounded-xl">
                          ${rx.items.map((it) => html`<li key=${it.id_item}>• <strong>${it.nama_obat}</strong> (${it.jumlah} ${it.bentuk_sediaan}) — ${it.aturan_pakai}</li>`)}
                        </ul>
                        <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-gray-400">
                          <span>Terbit: ${rx.tanggal_terbit} • Berlaku s.d. ${rx.berlaku_hingga}</span>
                          <div className="flex gap-2">
                            <a href=${rx.pdf_url} target="_blank" className="px-2.5 py-1 rounded-lg border border-halo-primary text-halo-primary font-bold hover:bg-halo-primarySoft">
                              📄 Unduh Resep PDF
                            </a>
                            ${!rx.expired &&
                            html`
                              <button onClick=${() => navigate('pharmacy')} className="px-2.5 py-1 rounded-lg bg-halo-primary text-white font-bold">
                                Tebus di Apotek →
                              </button>
                            `}
                          </div>
                        </div>
                      </div>
                    `
                  )}

              <h3 className="font-bold text-base text-gray-900 pt-2">Hasil Laboratorium PDF (UC08)</h3>
              ${labOrders.filter((l) => l.hasil_lab).length === 0
                ? html`<div className="bg-white rounded-2xl p-5 border border-gray-200 text-xs text-gray-500">Belum ada berkas PDF hasil lab terbit.</div>`
                : labOrders
                    .filter((l) => l.hasil_lab)
                    .map(
                      (l) => html`
                        <div key=${l.id_pesanan_lab} className="bg-white rounded-2xl p-4 border border-gray-200 shadow-halo-card flex items-center justify-between gap-3">
                          <div>
                            <div className="font-bold text-sm text-gray-900">${l.jenis_tes}</div>
                            <div className="text-xs text-gray-500">${l.nama_mitra} • ${l.hasil_lab.tanggal_pemeriksaan} • v${l.hasil_lab.versi}</div>
                            <div className="text-[10px] font-mono text-gray-400 mt-0.5">SHA-256: ${l.hasil_lab.hash_sha256.slice(0, 20)}...</div>
                          </div>
                          <a href=${l.hasil_lab.download_url} target="_blank" className="px-3.5 py-2 rounded-xl bg-halo-primary text-white text-xs font-bold shrink-0">
                            📄 Buka PDF
                          </a>
                        </div>
                      `
                    )}
            </div>
          </div>
        `}

        <!-- TAB 3: Riwayat Transaksi (with Receipt PDF FR-09.7, Cancel Order FR-07.3 & Full Review Modal FR-02.7) -->
        ${tab === 'transactions' &&
        html`
          <div className="space-y-4">
            <div className="flex gap-2 overflow-x-auto no-scrollbar">
              ${['Semua', 'Konsultasi', 'Obat', 'Lab'].map(
                (f) => html`
                  <button
                    key=${f}
                    onClick=${() => setTrxFilter(f)}
                    className=${`px-4 py-1.5 rounded-full text-xs font-bold border ${
                      trxFilter === f ? 'border-halo-primary bg-halo-primarySoft text-halo-primary' : 'border-gray-200 bg-white text-gray-700'
                    }`}
                  >
                    ${f}
                  </button>
                `
              )}
            </div>

            ${loading
              ? html`<div className="py-10 text-center text-xs text-gray-500">Memuat riwayat transaksi...</div>`
              : transactions.length === 0
              ? html`
                  <div className="bg-white rounded-2xl p-12 text-center border border-gray-200 space-y-3">
                    <div className="w-16 h-16 rounded-full bg-halo-primarySoft text-halo-primary mx-auto flex items-center justify-center text-2xl">📁</div>
                    <h3 className="font-bold text-gray-900">Belum Ada Pesanan</h3>
                    <button onClick=${() => navigate('doctors')} className="px-5 py-2 rounded-xl bg-halo-primary text-white text-xs font-bold">
                      Mulai Konsultasi
                    </button>
                  </div>
                `
              : html`
                  <div className="space-y-3">
                    ${transactions.map(
                      (trx) => html`
                        <div key=${trx.id} className="bg-white rounded-2xl p-4 sm:p-5 border border-gray-200 shadow-halo-card space-y-3">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div>
                              <span className="text-xs font-bold text-halo-primary font-mono">${trx.payment_ref} • ${trx.type}</span>
                              <h4 className="font-bold text-sm text-gray-900">${trx.title}</h4>
                              <p className="text-xs text-gray-500">${trx.date} • Pembayaran: ${trx.payment_status}</p>
                            </div>
                            <div className="text-right space-y-1">
                              <div className="font-extrabold text-sm text-gray-900">${formatRupiah(trx.amount)}</div>
                              <div className="flex items-center justify-end gap-2">
                                <span className=${`inline-block px-2.5 py-0.5 rounded-full text-[11px] font-bold uppercase ${statusBadgeClass(trx.status)}`}>${trx.status}</span>
                                ${trx.payment_ref && trx.payment_ref !== '-' &&
                                html`
                                  <a href=${`/api/payments/${encodeURIComponent(trx.payment_ref)}/receipt.pdf`} target="_blank" className="px-2.5 py-0.5 rounded-lg border border-gray-300 text-[11px] font-bold text-gray-700 hover:bg-gray-50">
                                    🧾 Bukti PDF
                                  </a>
                                `}
                              </div>
                            </div>
                          </div>

                          ${trx.type === 'Obat' && trx.tracking_step >= 0 &&
                          html`
                            <div className="pt-3 border-t border-gray-100 flex flex-wrap items-center justify-between gap-3">
                              <div className="flex items-center gap-2 text-xs">
                                ${['Diterima', 'Disiapkan', 'Dikirim', 'Selesai'].map(
                                  (step, idx) => html`
                                    <span key=${step} className=${`px-2.5 py-1 rounded-lg font-semibold ${idx <= trx.tracking_step ? 'bg-halo-emerald text-white' : 'bg-gray-100 text-gray-400'}`}>
                                      ${step}
                                    </span>
                                  `
                                )}
                              </div>
                              <div className="flex gap-2">
                                ${trx.status === 'diterima' &&
                                html`
                                  <button onClick=${() => handleCancelOrder(trx.id)} className="px-3 py-1.5 rounded-lg border border-red-300 text-red-700 text-xs font-bold hover:bg-red-50">
                                    ✕ Batalkan Pesanan (Refund)
                                  </button>
                                `}
                                ${trx.status === 'dikirim' &&
                                html`
                                  <button onClick=${() => handleConfirmReceived(trx.id)} className="px-3 py-1.5 rounded-lg bg-halo-primary text-white text-xs font-bold">
                                    ✓ Konfirmasi Diterima
                                  </button>
                                `}
                              </div>
                            </div>
                          `}

                          ${(trx.type === 'Konsultasi' || trx.type === 'Obat') && trx.status === 'selesai' &&
                          html`
                            <div className="pt-2 border-t border-gray-100 flex flex-wrap items-center justify-between gap-2 text-xs">
                              <span className="text-gray-600">
                                ${trx.rating ? `Penilaian Anda: ★ ${trx.rating}/5 ${trx.review_text ? `— "${trx.review_text}"` : ''}` : 'Belum ada ulasan layanan.'}
                              </span>
                              <button
                                onClick=${() => {
                                  setReviewTarget(trx);
                                  setReviewStars(trx.rating || 5);
                                  setReviewText(trx.review_text || '');
                                }}
                                className="px-3 py-1 rounded-lg border border-amber-300 bg-amber-50 text-amber-800 font-bold"
                              >
                                ★ ${trx.rating ? 'Ubah Ulasan' : 'Tulis Ulasan & Rating'}
                              </button>
                            </div>
                          `}
                        </div>
                      `
                    )}
                  </div>
                `}
          </div>
        `}

        <!-- TAB 4: Pengaturan, Aksesibilitas (UI-04), Cache (HW-04), Alamat GPS (FR-07.5) & Hak UU PDP (FR-01.11) -->
        ${tab === 'settings' &&
        html`
          <div className="bg-white rounded-2xl border border-gray-200 divide-y divide-gray-100 shadow-halo-card">
            <div className="p-4 flex flex-wrap items-center justify-between gap-3">
              <div>
                <div className="font-bold text-sm text-gray-900">Bahasa & Aksesibilitas Teks (UI-01 / UI-04 / NFR-29)</div>
                <div className="text-xs text-gray-500">Perbesar ukuran teks hingga 200% sesuai standar WCAG 2.1 AA</div>
              </div>
              <div className="flex flex-wrap items-center gap-3">
                <div className="inline-flex rounded-full border border-gray-200 p-0.5 bg-gray-50">
                  ${[100, 125, 150, 200].map(
                    (z) => html`
                      <button key=${z} onClick=${() => setTextZoom(z)} className=${`px-2.5 py-1 rounded-full text-xs font-bold ${textZoom === z ? 'bg-gray-900 text-white' : 'text-gray-600'}`}>
                        ${z}%
                      </button>
                    `
                  )}
                </div>
                <div className="inline-flex rounded-full border border-gray-200 p-0.5 bg-gray-50">
                  ${['ID', 'EN'].map(
                    (l) => html`
                      <button key=${l} onClick=${() => handleUpdateLang(l)} className=${`px-3.5 py-1 rounded-full text-xs font-bold ${lang === l ? 'bg-halo-primary text-white' : 'text-gray-600'}`}>
                        ${l}
                      </button>
                    `
                  )}
                </div>
              </div>
            </div>

            <div className="p-4 space-y-3">
              <div className="font-bold text-sm text-gray-900">Alamat Pengiriman & Titik GPS (FR-07.5)</div>
              <div className="space-y-2">
                ${addresses.map(
                  (a) => html`
                    <div key=${a.id_alamat} className="text-xs text-gray-600 bg-gray-50 p-3 rounded-xl flex items-center justify-between gap-2">
                      <div>
                        <strong className="text-gray-900">${a.label}</strong> — ${a.alamat_lengkap}
                        <div className="text-[11px] text-gray-400">
                          Telp: ${a.telepon_penerima} ${a.lintang != null ? `• GPS: (${a.lintang}, ${a.bujur})` : ''} ${a.catatan ? `• ${a.catatan}` : ''}
                        </div>
                      </div>
                      <button onClick=${() => handleDeleteAddress(a.id_alamat)} className="text-red-600 font-bold hover:underline shrink-0">Hapus</button>
                    </div>
                  `
                )}
              </div>

              <form onSubmit=${handleAddAddress} className="grid grid-cols-1 sm:grid-cols-6 gap-2 pt-2">
                <input type="text" required value=${addrLabel} onChange=${(e) => setAddrLabel(e.target.value)} placeholder="Label (Kantor)" className="border border-gray-300 rounded-xl px-3 py-2 text-xs" />
                <input type="text" required value=${addrFull} onChange=${(e) => setAddrFull(e.target.value)} placeholder="Alamat lengkap..." className="sm:col-span-2 border border-gray-300 rounded-xl px-3 py-2 text-xs" />
                <input type="number" step="0.000001" value=${addrLat} onChange=${(e) => setAddrLat(e.target.value)} placeholder="Lintang" className="border border-gray-300 rounded-xl px-2.5 py-2 text-xs font-mono" />
                <input type="number" step="0.000001" value=${addrLng} onChange=${(e) => setAddrLng(e.target.value)} placeholder="Bujur" className="border border-gray-300 rounded-xl px-2.5 py-2 text-xs font-mono" />
                <button type="submit" className="py-2 rounded-xl bg-halo-primary text-white text-xs font-bold">+ Tambah</button>
              </form>
            </div>

            <div className="p-4 space-y-2">
              <div className="font-bold text-sm text-gray-900">Preferensi Notifikasi (UC12 / FR-11.6)</div>
              <p className="text-xs text-gray-500">Notifikasi keamanan dan pembayaran selalu aktif dan tidak dapat dimatikan.</p>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                ${notifPrefs.map(
                  (p) => html`
                    <label key=${p.id_preferensi} className=${`flex items-center justify-between p-2.5 rounded-xl text-xs ${p.locked ? 'bg-amber-50/70 border border-amber-200' : 'bg-gray-50 cursor-pointer'}`}>
                      <span>
                        <strong className="capitalize">${p.jenis}</strong> (${p.kanal})
                        ${p.locked && html`<span className="ml-1 text-[10px] font-bold text-amber-800">🔒 Wajib</span>`}
                      </span>
                      <input type="checkbox" checked=${p.aktif} disabled=${p.locked} onChange=${() => handleToggleNotifPref(p)} className="accent-halo-primary" />
                    </label>
                  `
                )}
              </div>
            </div>

            <!-- HW-04 Cache Management + FR-01.11 UU PDP Rights -->
            <div className="p-4 flex flex-wrap items-center justify-between gap-3 bg-gray-50/60">
              <div className="space-y-0.5">
                <div className="font-bold text-sm text-gray-900">Privasi Data UU PDP (FR-01.11) & Penyimpanan Perangkat (HW-04)</div>
                <div className="text-xs text-gray-500">Anda berhak mencabut persetujuan data non-wajib atau meminta penghapusan akun (RME tetap diretensi sesuai Permenkes 24/2022).</div>
              </div>
              <div className="flex flex-wrap gap-2">
                <button type="button" onClick=${handleClearMediaCache} className="px-3.5 py-2 rounded-xl border border-gray-300 bg-white text-xs font-bold text-gray-700 hover:bg-gray-100">
                  🧹 Bersihkan Cache Lokal
                </button>
                <button type="button" onClick=${handleRevokeConsent} className="px-3.5 py-2 rounded-xl border border-amber-300 bg-amber-50 text-xs font-bold text-amber-900 hover:bg-amber-100">
                  Cabut Persetujuan UU PDP
                </button>
                <button type="button" onClick=${handleDeleteAccount} className="px-3.5 py-2 rounded-xl bg-red-600 hover:bg-red-700 text-xs font-bold text-white">
                  Hapus Akun Saya
                </button>
              </div>
            </div>
          </div>
        `}
      </div>

      <!-- Review Modal (FR-02.7: Rating 1-5 + custom text <= 500 chars) -->
      ${reviewTarget &&
      html`
        <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4" role="dialog" aria-modal="true">
          <form onSubmit=${handleSubmitReview} className="bg-white rounded-2xl max-w-md w-full p-5 space-y-4 shadow-halo-elevated">
            <div className="flex justify-between items-center">
              <h3 className="font-bold text-base text-gray-900">Beri Penilaian & Ulasan (FR-02.7)</h3>
              <button type="button" onClick=${() => setReviewTarget(null)} className="font-bold text-gray-400">✕</button>
            </div>
            <div className="text-xs text-gray-600">${reviewTarget.title}</div>
            <div className="flex items-center gap-2">
              ${[1, 2, 3, 4, 5].map(
                (s) => html`
                  <button
                    key=${s}
                    type="button"
                    onClick=${() => setReviewStars(s)}
                    className=${`text-2xl ${reviewStars >= s ? 'text-amber-500' : 'text-gray-300'}`}
                  >
                    ★
                  </button>
                `
              )}
              <span className="text-xs font-bold text-gray-700 ml-1">${reviewStars} / 5</span>
            </div>
            ${reviewTarget.type === 'Konsultasi' &&
            html`
              <div>
                <label className="block text-xs font-bold text-gray-700 mb-1">Ulasan Tertulis (maks. 500 karakter)</label>
                <textarea rows="3" maxLength="500" value=${reviewText} onChange=${(e) => setReviewText(e.target.value)} placeholder="Ceritakan pengalaman konsultasi Anda..." className="w-full border border-gray-300 rounded-xl px-3 py-2 text-xs"></textarea>
              </div>
            `}
            <div className="flex gap-2">
              <button type="button" onClick=${() => setReviewTarget(null)} className="flex-1 py-2.5 rounded-xl border border-gray-300 text-xs font-bold">Batal</button>
              <button type="submit" className="flex-1 py-2.5 rounded-xl bg-halo-primary text-white text-xs font-bold">Kirim Ulasan</button>
            </div>
          </form>
        </div>
      `}
    </div>
  `;
}
