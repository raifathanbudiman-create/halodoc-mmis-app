import React, { useState, useEffect, useCallback } from 'https://esm.sh/react@18.3.1';
import { html } from '../utils/html.js';
import { api } from '../api/client.js';
import { useApp } from '../context/AppContext.js';
import { formatRupiah, statusBadgeClass } from '../utils/format.js';
import { AdminBiDashboard } from '../components/AdminBiDashboard.js?v=20261226';

export function PortalPage() {
  const { user, navigate, setActiveConsultationId, showToast } = useApp();

  // Admin sub-tabs (covering ALL UC13, UC14, FR-12 & FR-09.8 requirements)
  const [adminSubTab, setAdminSubTab] = useState('analytics'); // analytics | verification | governance | config | audit

  // Admin Ops Data
  const [adminDoctors, setAdminDoctors] = useState([]);
  const [adminMitras, setAdminMitras] = useState([]);
  const [adminAccounts, setAdminAccounts] = useState([]);
  const [modReports, setModReports] = useState([]);
  const [sysConfig, setSysConfig] = useState(null);
  const [reconciliation, setReconciliation] = useState([]);
  const [auditLogs, setAuditLogs] = useState([]);
  const [auditQuery, setAuditQuery] = useState('');
  const [auditAksi, setAuditAksi] = useState('all');
  const [emergencyReqs, setEmergencyReqs] = useState([]);
  const [allConsultations, setAllConsultations] = useState([]);

  // Admin Create Mitra Form (FR-12.3)
  const [newMitraNama, setNewMitraNama] = useState('');
  const [newMitraPic, setNewMitraPic] = useState('');
  const [newMitraEmail, setNewMitraEmail] = useState('');
  const [newMitraPhone, setNewMitraPhone] = useState('');
  const [newMitraJenis, setNewMitraJenis] = useState('apotek');

  // Admin Config Form (FR-12.4)
  const [cfgDurasi, setCfgDurasi] = useState(30);
  const [cfgTindakLanjut, setCfgTindakLanjut] = useState(7);
  const [cfgMaxUpload, setCfgMaxUpload] = useState(20);
  const [cfgRetensi, setCfgRetensi] = useState(25);
  const [cfgMasaResep, setCfgMasaResep] = useState(30);
  const [cfgProhibited, setCfgProhibited] = useState('');

  // Admin Create Emergency Access Form (FR-12.8 / UC14)
  const [emKonsId, setEmKonsId] = useState('');
  const [emReason, setEmReason] = useState('');

  // Mitra Data + Zoomable Physical Rx Viewer (FR-06.7)
  const [prescriptions, setPrescriptions] = useState([]);
  const [pharmacyOrders, setPharmacyOrders] = useState([]);
  const [labOrders, setLabOrders] = useState([]);
  const [uploadingLabId, setUploadingLabId] = useState(null);
  const [zoomRxUrl, setZoomRxUrl] = useState(null);
  const [rxZoomPct, setRxZoomPct] = useState(100);

  // Doctor Data
  const [doctorSlots, setDoctorSlots] = useState([]);
  const [newSlotTime, setNewSlotTime] = useState('2026-12-27T14:00');
  const [newSlotDur, setNewSlotDur] = useState(30);
  const [doctorConsultations, setDoctorConsultations] = useState([]);
  const [doctorRme, setDoctorRme] = useState([]);
  const [addendumTarget, setAddendumTarget] = useState(null);
  const [addendumText, setAddendumText] = useState('');

  const loadRoleData = useCallback(async () => {
    try {
      if (user.peran === 'admin') {
        const auditQs = new URLSearchParams({ q: auditQuery, aksi: auditAksi }).toString();
        const [dRes, lRes, eRes, mRes, accRes, modRes, cfgRes, recRes, cRes] = await Promise.all([
          api.get('/api/admin/doctors'),
          api.get(`/api/admin/audit-logs?${auditQs}`),
          api.get('/api/admin/emergency-access'),
          api.get('/api/admin/mitras'),
          api.get('/api/admin/accounts'),
          api.get('/api/admin/moderation'),
          api.get('/api/admin/config'),
          api.get('/api/admin/reconciliation'),
          api.get('/api/consultations'),
        ]);
        setAdminDoctors(dRes.doctors || []);
        setAuditLogs(lRes.logs || []);
        setEmergencyReqs(eRes.requests || []);
        setAdminMitras(mRes.mitras || []);
        setAdminAccounts(accRes.accounts || []);
        setModReports(modRes.reports || []);
        setReconciliation(recRes.reconciliation || []);
        const cList = cRes.consultations || [];
        setAllConsultations(cList);
        if (cList.length > 0 && !emKonsId) setEmKonsId(cList[0].id_konsultasi);

        if (cfgRes.config) {
          setSysConfig(cfgRes.config);
          setCfgDurasi(cfgRes.config.durasi_konsultasi_menit || 30);
          setCfgTindakLanjut(cfgRes.config.batas_tindak_lanjut_hari || 7);
          setCfgMaxUpload(cfgRes.config.maks_upload_mb || 20);
          setCfgRetensi(cfgRes.config.retensi_rme_tahun || 25);
          setCfgMasaResep(cfgRes.config.masa_berlaku_resep_hari || 30);
          setCfgProhibited((cfgRes.config.obat_terlarang_telemedisin || []).join(', '));
        }
      } else if (user.peran === 'mitra') {
        if (user.mitra?.jenis === 'apotek') {
          const [rxRes, poRes] = await Promise.all([
            api.get('/api/prescriptions'),
            api.get('/api/pharmacy/orders'),
          ]);
          setPrescriptions(rxRes.prescriptions || []);
          setPharmacyOrders(poRes.orders || []);
        } else {
          const labRes = await api.get('/api/lab/orders');
          setLabOrders(labRes.lab_orders || []);
        }
      } else if (user.peran === 'dokter') {
        const [slRes, cRes, rRes] = await Promise.all([
          api.get('/api/doctor/slots'),
          api.get('/api/consultations'),
          api.get('/api/rme'),
        ]);
        setDoctorSlots(slRes.slots || []);
        setDoctorConsultations(cRes.consultations || []);
        setDoctorRme(rRes.rme || []);
      }
    } catch (err) {
      showToast(err.message || 'Gagal memuat data portal.', 'error');
    }
  }, [user, auditQuery, auditAksi, emKonsId, showToast]);

  useEffect(() => {
    loadRoleData();
  }, [loadRoleData]);

  // Admin Actions
  const handleVerifyDoctor = async (docId, approved) => {
    let catatan = '';
    if (!approved) {
      catatan = window.prompt('Alasan penolakan STR/SIP (wajib dicatat • FR-12.1):') || 'Dokumen STR/SIP tidak valid.';
    }
    try {
      const res = await api.post(`/api/admin/doctors/${docId}/verify`, { approved, catatan });
      showToast(res.message);
      await loadRoleData();
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  const handleToggleAccountStatus = async (acc) => {
    const nextStatus = acc.status_akun === 'aktif' ? 'ditangguhkan' : 'aktif';
    const alasan = window.prompt(`Alasan mengubah status akun ${acc.nama} menjadi '${nextStatus}' (FR-12.2):`);
    if (!alasan || alasan.trim().length < 5) return;
    try {
      const res = await api.patch(`/api/admin/accounts/${acc.id_akun}/status`, { status_akun: nextStatus, alasan: alasan.trim() });
      showToast(res.message);
      await loadRoleData();
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  const handleCreateMitra = async (e) => {
    e.preventDefault();
    try {
      const res = await api.post('/api/admin/mitras', {
        nama: newMitraPic,
        email: newMitraEmail,
        nomor_ponsel: newMitraPhone,
        jenis: newMitraJenis,
        nama_mitra: newMitraNama,
      });
      showToast(res.message);
      setNewMitraNama('');
      setNewMitraPic('');
      setNewMitraEmail('');
      setNewMitraPhone('');
      await loadRoleData();
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  const handleToggleMitra = async (mitraId) => {
    try {
      const res = await api.patch(`/api/admin/mitras/${mitraId}/toggle`, {});
      showToast(res.message);
      await loadRoleData();
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  const handleSaveConfig = async (e) => {
    e.preventDefault();
    try {
      const prohibitedArr = cfgProhibited.split(',').map((s) => s.trim()).filter(Boolean);
      const res = await api.put('/api/admin/config', {
        durasi_konsultasi_menit: Number(cfgDurasi),
        batas_tindak_lanjut_hari: Number(cfgTindakLanjut),
        maks_upload_mb: Number(cfgMaxUpload),
        retensi_rme_tahun: Number(cfgRetensi),
        masa_berlaku_resep_hari: Number(cfgMasaResep),
        obat_terlarang_telemedisin: prohibitedArr,
      });
      showToast(res.message);
      await loadRoleData();
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  const handleResolveModeration = async (lapId, status) => {
    const tindakan = window.prompt(`Catatan tindakan moderasi (${status}):`) || 'Ditinjau oleh Admin.';
    try {
      const res = await api.post(`/api/admin/moderation/${lapId}/resolve`, { status, tindakan_admin: tindakan });
      showToast(res.message);
      await loadRoleData();
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  const handleCreateEmergencyReq = async (e) => {
    e.preventDefault();
    if (!emKonsId || emReason.trim().length < 10) {
      showToast('Pilih konsultasi dan isi alasan tertulis minimal 10 karakter (UC14).', 'error');
      return;
    }
    try {
      const res = await api.post('/api/admin/emergency-access', {
        id_konsultasi: emKonsId,
        alasan_tertulis: emReason.trim(),
      });
      showToast(res.message);
      setEmReason('');
      await loadRoleData();
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  const handleEmergencyDecision = async (reqId, status) => {
    try {
      const res = await api.post(`/api/admin/emergency-access/${reqId}/decision`, { status });
      showToast(res.message);
      await loadRoleData();
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  // Mitra Apotek actions
  const handleVerifyRx = async (rxId, readable) => {
    let alasan = '';
    if (!readable) {
      alasan = window.prompt('Alasan resep tidak terbaca (akan dikirim ke Pasien • FR-06.7):') || 'Foto resep buram, mohon unggah ulang.';
    }
    try {
      const res = await api.post(`/api/prescriptions/${rxId}/verify`, { readable, alasan });
      showToast(res.message);
      await loadRoleData();
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  const handleOrderStatus = async (orderId, status) => {
    try {
      const res = await api.patch(`/api/pharmacy/orders/${orderId}/status`, { status });
      showToast(res.message);
      await loadRoleData();
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  // Mitra Lab actions
  const handleLabStatus = async (labId, status) => {
    try {
      const res = await api.patch(`/api/lab/orders/${labId}/status`, { status });
      showToast(res.message);
      await loadRoleData();
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  const handleUploadLabPdf = async (labId, file) => {
    if (!file) return;
    setUploadingLabId(labId);
    try {
      const fd = new FormData();
      fd.append('file', file);
      const res = await api.upload(`/api/lab/orders/${labId}/result`, fd);
      showToast(res.message);
      await loadRoleData();
    } catch (err) {
      showToast(err.message, 'error');
    } finally {
      setUploadingLabId(null);
    }
  };

  // Doctor actions
  const handleAcceptConsult = async (konsId) => {
    try {
      const res = await api.post(`/api/consultations/${konsId}/accept`, {});
      showToast(res.message);
      await loadRoleData();
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  const handleDeclineConsult = async (konsId) => {
    if (!window.confirm('Tolak permintaan konsultasi ini? Pembayaran pasien akan dikembalikan 100% secara otomatis (FR-09.6).')) return;
    try {
      const res = await api.post(`/api/consultations/${konsId}/cancel`, { alasan: 'Dokter tidak dapat melayani pada slot ini.' });
      showToast(res.message);
      await loadRoleData();
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  const handleRequestPatientRme = async (idPasien) => {
    try {
      const res = await api.post('/api/rme/request-access', { id_pasien: idPasien });
      showToast(res.message);
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  const handleAddSlot = async (e) => {
    e.preventDefault();
    try {
      const res = await api.post('/api/doctor/slots', {
        waktu_mulai: newSlotTime,
        durasi: Number(newSlotDur),
      });
      showToast(res.message);
      await loadRoleData();
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  const handleToggleSlot = async (slotId) => {
    try {
      await api.patch(`/api/doctor/slots/${slotId}/toggle`);
      await loadRoleData();
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  const handleSubmitAddendum = async (e) => {
    e.preventDefault();
    if (!addendumTarget || !addendumText.trim()) return;
    try {
      const res = await api.post(`/api/rme/${addendumTarget.id_entri}/addendum`, {
        nilai_sesudah: addendumText.trim(),
      });
      showToast(res.message);
      setAddendumTarget(null);
      setAddendumText('');
      await loadRoleData();
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  return html`
    <div className="max-w-7xl mx-auto px-4 sm:px-6 py-8 space-y-6">
      <!-- Role Banner -->
      <div className="bg-gradient-to-r from-gray-900 to-halo-plum text-white rounded-3xl p-6 flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <span className="text-xs font-bold uppercase tracking-wider text-purple-200">
            Portal RBAC Terproteksi (2FA Aktif) • Peran: ${user.peran.toUpperCase()}
          </span>
          <h1 className="text-2xl font-extrabold mt-1">
            ${user.peran === 'admin'
              ? `Konsol Admin ${user.admin?.peran_admin || ''} — Halodoc MMIS`
              : user.peran === 'mitra'
              ? `Portal Mitra ${user.mitra?.jenis?.toUpperCase()} — ${user.mitra?.nama_mitra}`
              : `Dasbor Dokter — ${user.nama} (${user.dokter?.spesialisasi || ''})`}
          </h1>
          <p className="text-xs sm:text-sm text-purple-100 mt-1">
            Seluruh aksi diautentikasi dengan hak akses peran (RBAC) dan tercatat di tabel jejak_audit.
          </p>
        </div>

        <button onClick=${loadRoleData} className="px-4 py-2 rounded-xl bg-white/15 hover:bg-white/25 text-white text-xs font-bold shrink-0">
          ↻ Muat Ulang Data
        </button>
      </div>

      <!-- ADMIN CONSOLE (UC13, UC14, FR-12, FR-09.8) -->
      ${user.peran === 'admin' &&
      html`
        <div className="space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-2 bg-white p-2 rounded-2xl border border-gray-200 shadow-halo-card">
            <div className="flex flex-wrap gap-1.5">
              ${[
                { id: 'analytics', label: '📊 BI & Analitik' },
                { id: 'verification', label: '🩺 Dokter STR/SIP & Mitra' },
                { id: 'governance', label: `👥 Akun & Moderasi (${modReports.filter((r) => r.status === 'menunggu').length})` },
                { id: 'config', label: '⚙️ Parameter & Rekonsiliasi' },
                { id: 'audit', label: '🛡️ Jejak Audit & Akses Darurat' },
              ].map(
                (t) => html`
                  <button
                    key=${t.id}
                    onClick=${() => setAdminSubTab(t.id)}
                    className=${`px-3.5 py-2 rounded-xl text-xs font-bold transition-colors ${
                      adminSubTab === t.id ? 'bg-halo-primary text-white' : 'text-gray-700 hover:bg-gray-100'
                    }`}
                  >
                    ${t.label}
                  </button>
                `
              )}
            </div>
            <span className="text-xs text-gray-500 px-2 font-semibold">Admin ${user.admin?.peran_admin}</span>
          </div>

          ${adminSubTab === 'analytics' && html`<${AdminBiDashboard} showToast=${showToast} />`}

          <!-- TAB: Doctor STR/SIP Verification + Partner Mitra Management (FR-12.1 & FR-12.3) -->
          ${adminSubTab === 'verification' &&
          html`
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div className="bg-white rounded-2xl p-5 border border-gray-200 shadow-halo-card space-y-4">
                <h2 className="font-bold text-base text-gray-900">Verifikasi STR & SIP Dokter (FR-12.1 / UC13)</h2>
                <div className="space-y-3 max-h-[500px] overflow-y-auto">
                  ${adminDoctors.map(
                    (d) => html`
                      <div key=${d.id_akun} className="p-4 rounded-xl bg-gray-50 border border-gray-200 space-y-2">
                        <div className="flex justify-between items-start">
                          <div>
                            <div className="font-bold text-sm text-gray-900">${d.nama}</div>
                            <div className="text-xs text-gray-500">${d.spesialisasi} • Tarif: ${formatRupiah(d.tarif)}</div>
                          </div>
                          <span className=${`px-2.5 py-0.5 rounded-full text-[11px] font-bold uppercase ${statusBadgeClass(d.status_verifikasi)}`}>
                            ${d.status_verifikasi}
                          </span>
                        </div>
                        <div className="text-xs font-mono text-gray-600">STR: ${d.nomor_str} • SIP: ${d.nomor_sip}</div>
                        ${d.documents?.length > 0 &&
                        html`
                          <div className="flex flex-wrap gap-2">
                            ${d.documents.map(
                              (doc) => html`
                                <a key=${doc.id_dokumen} href=${doc.url} target="_blank" className="px-2.5 py-1 rounded-lg bg-blue-50 border border-blue-200 text-blue-800 text-[11px] font-bold">
                                  📎 Lihat Berkas ${doc.jenis} (${doc.nama_file})
                                </a>
                              `
                            )}
                          </div>
                        `}
                        ${d.status_verifikasi === 'menunggu' &&
                        html`
                          <div className="flex gap-2 pt-1">
                            <button onClick=${() => handleVerifyDoctor(d.id_akun, true)} className="px-3.5 py-1.5 rounded-lg bg-halo-emerald text-white text-xs font-bold">Setujui & Aktifkan</button>
                            <button onClick=${() => handleVerifyDoctor(d.id_akun, false)} className="px-3.5 py-1.5 rounded-lg border border-red-300 text-red-700 text-xs font-bold">Tolak (+ Alasan)</button>
                          </div>
                        `}
                      </div>
                    `
                  )}
                </div>
              </div>

              <div className="bg-white rounded-2xl p-5 border border-gray-200 shadow-halo-card space-y-4">
                <h2 className="font-bold text-base text-gray-900">Kelola Apotek & Laboratorium Mitra (FR-12.3)</h2>
                <form onSubmit=${handleCreateMitra} className="grid grid-cols-2 gap-2 p-3.5 rounded-2xl bg-gray-50 border border-gray-200">
                  <input type="text" required value=${newMitraNama} onChange=${(e) => setNewMitraNama(e.target.value)} placeholder="Nama Apotek / Lab Mitra" className="col-span-2 border border-gray-300 rounded-xl px-3 py-1.5 text-xs bg-white" />
                  <select value=${newMitraJenis} onChange=${(e) => setNewMitraJenis(e.target.value)} className="border border-gray-300 rounded-xl px-3 py-1.5 text-xs bg-white">
                    <option value="apotek">Apotek</option>
                    <option value="laboratorium">Laboratorium</option>
                  </select>
                  <input type="text" required value=${newMitraPic} onChange=${(e) => setNewMitraPic(e.target.value)} placeholder="Nama PIC" className="border border-gray-300 rounded-xl px-3 py-1.5 text-xs bg-white" />
                  <input type="email" required value=${newMitraEmail} onChange=${(e) => setNewMitraEmail(e.target.value)} placeholder="Email Mitra" className="border border-gray-300 rounded-xl px-3 py-1.5 text-xs bg-white" />
                  <input type="text" required value=${newMitraPhone} onChange=${(e) => setNewMitraPhone(e.target.value)} placeholder="+628..." className="border border-gray-300 rounded-xl px-3 py-1.5 text-xs bg-white" />
                  <button type="submit" className="col-span-2 py-2 rounded-xl bg-halo-primary text-white text-xs font-bold">+ Tambah Mitra Baru</button>
                </form>

                <div className="space-y-2 max-h-80 overflow-y-auto">
                  ${adminMitras.map(
                    (m) => html`
                      <div key=${m.id_akun} className="p-3 rounded-xl bg-gray-50 border border-gray-200 flex items-center justify-between gap-2 text-xs">
                        <div>
                          <div className="font-bold text-gray-900">${m.nama_mitra} <span className="uppercase text-[10px] text-halo-primary">(${m.jenis})</span></div>
                          <div className="text-gray-500">${m.email} • API Key: ${m.has_api_cred ? 'Terpasang' : 'Default'}</div>
                        </div>
                        <button onClick=${() => handleToggleMitra(m.id_akun)} className=${`px-3 py-1 rounded-lg text-xs font-bold ${m.status_aktif ? 'bg-emerald-50 text-emerald-700 border border-emerald-200' : 'bg-red-50 text-red-700 border border-red-200'}`}>
                          ${m.status_aktif ? '● Aktif (Nonaktifkan)' : '○ Nonaktif (Aktifkan)'}
                        </button>
                      </div>
                    `
                  )}
                </div>
              </div>
            </div>
          `}

          <!-- TAB: Account Suspend/Activate (FR-12.2) & Moderation Queue (FR-12.5) -->
          ${adminSubTab === 'governance' &&
          html`
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div className="bg-white rounded-2xl p-5 border border-gray-200 shadow-halo-card space-y-4">
                <h2 className="font-bold text-base text-gray-900">Manajemen Akun Pengguna (FR-12.2)</h2>
                <div className="space-y-2 max-h-[460px] overflow-y-auto">
                  ${adminAccounts.map(
                    (a) => html`
                      <div key=${a.id_akun} className="p-3 rounded-xl bg-gray-50 border border-gray-200 flex items-center justify-between gap-2 text-xs">
                        <div>
                          <div className="font-bold text-gray-900">${a.nama} <span className="uppercase text-[10px] text-halo-primary">(${a.peran})</span></div>
                          <div className="text-gray-500">${a.email || a.nomor_ponsel} • Status: <strong>${a.status_akun}</strong></div>
                        </div>
                        ${a.id_akun !== user.id_akun && a.status_akun !== 'dihapus' &&
                        html`
                          <button
                            onClick=${() => handleToggleAccountStatus(a)}
                            className=${`px-3 py-1 rounded-lg text-xs font-bold ${
                              a.status_akun === 'aktif' ? 'border border-red-300 text-red-700 hover:bg-red-50' : 'bg-halo-emerald text-white'
                            }`}
                          >
                            ${a.status_akun === 'aktif' ? 'Tangguhkan' : 'Aktifkan Kembali'}
                          </button>
                        `}
                      </div>
                    `
                  )}
                </div>
              </div>

              <div className="bg-white rounded-2xl p-5 border border-gray-200 shadow-halo-card space-y-4">
                <h2 className="font-bold text-base text-gray-900">Antrean Moderasi Laporan Pesan & Ulasan (FR-12.5)</h2>
                ${modReports.length === 0
                  ? html`<div className="p-8 text-center text-xs text-gray-500 bg-gray-50 rounded-xl">Belum ada laporan konten masuk.</div>`
                  : html`
                      <div className="space-y-2.5 max-h-[460px] overflow-y-auto">
                        ${modReports.map(
                          (r) => html`
                            <div key=${r.id_laporan} className="p-3.5 rounded-xl bg-gray-50 border border-gray-200 space-y-2 text-xs">
                              <div className="flex justify-between">
                                <span className="font-bold text-gray-900">#${r.id_laporan} • Target: ${r.tipe_target.toUpperCase()} (${r.id_target.slice(0, 12)})</span>
                                <span className=${`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${statusBadgeClass(r.status)}`}>${r.status}</span>
                              </div>
                              <div className="text-gray-700">Pelapor: <strong>${r.pelapor}</strong> • Alasan: ${r.alasan}</div>
                              ${r.tindakan_admin && html`<div className="text-emerald-700">Tindakan Admin: ${r.tindakan_admin}</div>`}
                              ${r.status === 'menunggu' &&
                              html`
                                <div className="flex gap-2">
                                  <button onClick=${() => handleResolveModeration(r.id_laporan, 'ditindaklanjuti')} className="px-3 py-1 rounded-lg bg-halo-primary text-white font-bold">Tindaklanjuti</button>
                                  <button onClick=${() => handleResolveModeration(r.id_laporan, 'ditolak')} className="px-3 py-1 rounded-lg border border-gray-300 text-gray-700 font-bold">Tolak Laporan</button>
                                </div>
                              `}
                            </div>
                          `
                        )}
                      </div>
                    `}
              </div>
            </div>
          `}

          <!-- TAB: Operational Parameters Config (FR-12.4/NFR-61) & Daily Payment Reconciliation (FR-09.8) -->
          ${adminSubTab === 'config' &&
          html`
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <form onSubmit=${handleSaveConfig} className="bg-white rounded-2xl p-5 border border-gray-200 shadow-halo-card space-y-4">
                <div>
                  <h2 className="font-bold text-base text-gray-900">Konfigurasi Parameter Operasional (FR-12.4 / NFR-61)</h2>
                  <p className="text-xs text-gray-500">Perubahan berlaku langsung ke seluruh sistem tanpa ubah kode atau restart.</p>
                </div>
                <div className="grid grid-cols-2 gap-3 text-xs">
                  <div>
                    <label className="block font-bold text-gray-700 mb-1">Durasi Konsultasi (menit)</label>
                    <input type="number" min="15" max="120" value=${cfgDurasi} onChange=${(e) => setCfgDurasi(e.target.value)} className="w-full border border-gray-300 rounded-xl px-3 py-2" />
                  </div>
                  <div>
                    <label className="block font-bold text-gray-700 mb-1">Masa Tindak Lanjut (hari)</label>
                    <input type="number" min="1" max="30" value=${cfgTindakLanjut} onChange=${(e) => setCfgTindakLanjut(e.target.value)} className="w-full border border-gray-300 rounded-xl px-3 py-2" />
                  </div>
                  <div>
                    <label className="block font-bold text-gray-700 mb-1">Maks. Upload PDF (MB)</label>
                    <input type="number" min="5" max="50" value=${cfgMaxUpload} onChange=${(e) => setCfgMaxUpload(e.target.value)} className="w-full border border-gray-300 rounded-xl px-3 py-2" />
                  </div>
                  <div>
                    <label className="block font-bold text-gray-700 mb-1">Retensi RME (tahun)</label>
                    <input type="number" min="5" max="100" value=${cfgRetensi} onChange=${(e) => setCfgRetensi(e.target.value)} className="w-full border border-gray-300 rounded-xl px-3 py-2" />
                  </div>
                  <div className="col-span-2">
                    <label className="block font-bold text-gray-700 mb-1">Masa Berlaku Resep Elektronik (hari)</label>
                    <input type="number" min="7" max="90" value=${cfgMasaResep} onChange=${(e) => setCfgMasaResep(e.target.value)} className="w-full border border-gray-300 rounded-xl px-3 py-2" />
                  </div>
                  <div className="col-span-2">
                    <label className="block font-bold text-gray-700 mb-1">Daftar Obat Dilarang Telemedisin (pisahkan koma • FR-06.4)</label>
                    <textarea rows="3" value=${cfgProhibited} onChange=${(e) => setCfgProhibited(e.target.value)} className="w-full border border-gray-300 rounded-xl px-3 py-2 font-mono"></textarea>
                  </div>
                </div>
                <button type="submit" className="w-full py-2.5 rounded-xl bg-halo-primary text-white text-xs font-bold">
                  Simpan Parameter Sistem ke Database
                </button>
              </form>

              <div className="bg-white rounded-2xl p-5 border border-gray-200 shadow-halo-card space-y-4">
                <div>
                  <h2 className="font-bold text-base text-gray-900">Rekonsiliasi Pembayaran Harian (FR-09.8 / UC09)</h2>
                  <p className="text-xs text-gray-500">Pembandingan total transaksi sistem terhadap laporan penyelesaian penyedia pembayaran.</p>
                </div>
                <div className="overflow-x-auto max-h-[420px]">
                  <table className="w-full text-xs text-left">
                    <thead className="bg-gray-50 text-gray-600 font-bold">
                      <tr>
                        <th className="p-2">Tanggal</th>
                        <th className="p-2">Trx</th>
                        <th className="p-2">Sistem</th>
                        <th className="p-2">Penyedia</th>
                        <th className="p-2">Selisih</th>
                        <th className="p-2">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-gray-100">
                      ${reconciliation.map(
                        (r) => html`
                          <tr key=${r.tanggal}>
                            <td className="p-2 font-mono">${r.tanggal}</td>
                            <td className="p-2">${r.jumlah_transaksi} (✓${r.berhasil} / ↩${r.dikembalikan})</td>
                            <td className="p-2 font-semibold">${formatRupiah(r.total_sistem)}</td>
                            <td className="p-2 font-semibold">${formatRupiah(r.total_penyedia)}</td>
                            <td className=${`p-2 font-bold ${r.selisih === 0 ? 'text-emerald-700' : 'text-red-600'}`}>${formatRupiah(r.selisih)}</td>
                            <td className="p-2">
                              <span className=${`px-2 py-0.5 rounded-full text-[10px] font-bold ${r.selisih === 0 ? 'bg-emerald-50 text-emerald-700' : 'bg-red-50 text-red-700'}`}>
                                ${r.status_rekonsiliasi}
                              </span>
                            </td>
                          </tr>
                        `
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          `}

          <!-- TAB: Searchable Audit Logs (FR-12.7) & Emergency Access Request + Approval (FR-12.8 / UC14) -->
          ${adminSubTab === 'audit' &&
          html`
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div className="bg-white rounded-2xl p-5 border border-gray-200 shadow-halo-card space-y-4">
                <div className="flex items-center justify-between">
                  <h2 className="font-bold text-base text-gray-900">Jejak Audit Sistem (jejak_audit • FR-12.7)</h2>
                  <span className="text-[11px] font-semibold text-gray-400">Immutable (${auditLogs.length})</span>
                </div>
                <div className="flex gap-2">
                  <input type="text" value=${auditQuery} onChange=${(e) => setAuditQuery(e.target.value)} placeholder="Cari pelaku, objek, atau detail..." className="flex-1 border border-gray-300 rounded-xl px-3 py-1.5 text-xs" />
                  <select value=${auditAksi} onChange=${(e) => setAuditAksi(e.target.value)} className="border border-gray-300 rounded-xl px-3 py-1.5 text-xs">
                    <option value="all">Semua Aksi</option>
                    <option value="masuk">masuk</option>
                    <option value="akses">akses</option>
                    <option value="ubah">ubah</option>
                    <option value="konfigurasi">konfigurasi</option>
                    <option value="hapus">hapus</option>
                  </select>
                </div>
                <div className="space-y-2 max-h-96 overflow-y-auto">
                  ${auditLogs.map(
                    (log) => html`
                      <div key=${log.id_log} className="p-3 rounded-xl bg-gray-50 border border-gray-100 text-xs space-y-1">
                        <div className="flex justify-between font-bold text-gray-800">
                          <span className="uppercase text-halo-primary">${log.aksi} • ${log.objek}</span>
                          <span className="font-mono text-[10px] text-gray-400">${log.waktu}</span>
                        </div>
                        <div className="text-gray-600">Pelaku: ${log.pelaku} (${log.alamat_jaringan})</div>
                        ${log.nilai_sesudah && html`<div className="text-gray-500 font-mono text-[11px]">→ ${log.nilai_sesudah}</div>`}
                      </div>
                    `
                  )}
                </div>
              </div>

              <div className="bg-white rounded-2xl p-5 border border-gray-200 shadow-halo-card space-y-4">
                <div className="flex items-center justify-between">
                  <h2 className="font-bold text-base text-gray-900">Akses Darurat RME (UC14 / FR-12.8)</h2>
                  <span className="text-xs text-gray-500">Peran Anda: <strong>${user.admin?.peran_admin}</strong></span>
                </div>

                <!-- Create New Emergency Access Request Form -->
                <form onSubmit=${handleCreateEmergencyReq} className="p-3.5 rounded-2xl bg-amber-50/70 border border-amber-200 space-y-2 text-xs">
                  <div className="font-bold text-amber-950">Ajukan Akses Darurat Baru (wajib persetujuan Admin Keamanan)</div>
                  <select value=${emKonsId} onChange=${(e) => setEmKonsId(e.target.value)} className="w-full border border-amber-300 rounded-xl px-3 py-1.5 bg-white text-xs">
                    ${allConsultations.map((c) => html`<option key=${c.id_konsultasi} value=${c.id_konsultasi}>${c.nama_pasien} ↔ ${c.nama_dokter} (${c.waktu_mulai})</option>`)}
                  </select>
                  <textarea rows="2" required minLength="10" value=${emReason} onChange=${(e) => setEmReason(e.target.value)} placeholder="Alasan tertulis audit / insiden keamanan (min. 10 karakter)..." className="w-full border border-amber-300 rounded-xl px-3 py-1.5 bg-white text-xs"></textarea>
                  <button type="submit" className="px-4 py-1.5 rounded-lg bg-amber-700 text-white font-bold">Kirim Pengajuan Akses Darurat</button>
                </form>

                <div className="space-y-2 max-h-72 overflow-y-auto">
                  ${emergencyReqs.map(
                    (r) => html`
                      <div key=${r.id_akses_darurat} className="p-3.5 rounded-xl bg-gray-50 border border-gray-200 flex flex-wrap items-center justify-between gap-2 text-xs">
                        <div className="space-y-0.5">
                          <div className="font-bold text-gray-900">Pengaju: ${r.pengaju} • <span className="font-mono">${r.id_konsultasi.slice(0, 12)}…</span></div>
                          <div className="text-gray-600">Alasan: ${r.alasan_tertulis}</div>
                          <div className="text-gray-400">Penyetuju: ${r.penyetuju} ${r.waktu_selesai ? `(s.d. ${r.waktu_selesai})` : ''}</div>
                        </div>
                        <div className="flex items-center gap-2">
                          <span className=${`px-2.5 py-0.5 rounded-full text-[11px] font-bold uppercase ${statusBadgeClass(r.status)}`}>${r.status}</span>
                          ${r.status === 'menunggu' && user.admin?.peran_admin === 'Keamanan' &&
                          html`
                            <button onClick=${() => handleEmergencyDecision(r.id_akses_darurat, 'disetujui')} className="px-2.5 py-1 rounded-lg bg-halo-emerald text-white font-bold">Setujui</button>
                            <button onClick=${() => handleEmergencyDecision(r.id_akses_darurat, 'ditolak')} className="px-2.5 py-1 rounded-lg border border-red-300 text-red-700 font-bold">Tolak</button>
                          `}
                        </div>
                      </div>
                    `
                  )}
                </div>
              </div>
            </div>
          `}
        </div>
      `}

      <!-- MITRA APOTEK PORTAL (with Full-Res Zoom Physical Rx Viewer FR-06.7) -->
      ${user.peran === 'mitra' && user.mitra?.jenis === 'apotek' &&
      html`
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="bg-white rounded-2xl p-5 border border-gray-200 shadow-halo-card space-y-4">
            <h2 className="font-bold text-base text-gray-900">Verifikasi Resep (UC06 — Privasi Terjaga)</h2>
            <p className="text-xs text-gray-500">Apoteker dapat memeriksa foto resep fisik resolusi penuh (zoom 400%) dan tidak memiliki akses ke RME pasien (FR-06.7 / FR-07.6).</p>
            <div className="space-y-3 max-h-96 overflow-y-auto">
              ${prescriptions.map(
                (rx) => html`
                  <div key=${rx.id_resep} className="p-4 rounded-xl bg-gray-50 border border-gray-200 space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <div className="font-bold text-sm text-gray-900 font-mono">${rx.kode_verifikasi} (${rx.sumber})</div>
                        <div className="text-xs text-gray-600">Dokter: ${rx.nama_dokter} • Status: <strong className="uppercase">${rx.status}</strong></div>
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        ${rx.file_url &&
                        html`
                          <button onClick=${() => { setZoomRxUrl(rx.file_url); setRxZoomPct(100); }} className="px-2.5 py-1.5 rounded-lg bg-blue-50 border border-blue-200 text-blue-800 text-xs font-bold">
                            🔍 Lihat Foto Asli
                          </button>
                        `}
                        <a href=${rx.pdf_url} target="_blank" className="px-2.5 py-1.5 rounded-lg border border-gray-300 text-gray-700 text-xs font-bold">📄 PDF</a>
                        ${rx.status === 'terbit' &&
                        html`
                          <button onClick=${() => handleVerifyRx(rx.id_resep, true)} className="px-3 py-1.5 rounded-lg bg-halo-emerald text-white text-xs font-bold">Terbaca & Teruskan</button>
                          <button onClick=${() => handleVerifyRx(rx.id_resep, false)} className="px-3 py-1.5 rounded-lg border border-red-300 text-red-700 text-xs font-bold">Tidak Terbaca</button>
                        `}
                      </div>
                    </div>
                  </div>
                `
              )}
            </div>
          </div>

          <div className="bg-white rounded-2xl p-5 border border-gray-200 shadow-halo-card space-y-4">
            <h2 className="font-bold text-base text-gray-900">Pesanan Obat Masuk (pesanan_obat)</h2>
            <div className="space-y-3 max-h-96 overflow-y-auto">
              ${pharmacyOrders.map(
                (o) => html`
                  <div key=${o.id_pesanan} className="p-4 rounded-xl bg-gray-50 border border-gray-200 space-y-2 text-xs">
                    <div className="flex justify-between items-start">
                      <div>
                        <div className="font-bold text-sm text-gray-900">${o.nama_pasien}</div>
                        <div className="text-gray-500">${o.alamat} • ${o.waktu}</div>
                      </div>
                      <span className=${`px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase ${statusBadgeClass(o.status)}`}>${o.status}</span>
                    </div>
                    <div className="flex items-center justify-between pt-2 border-t border-gray-200">
                      <span className="font-extrabold text-gray-900">${formatRupiah(o.total)}</span>
                      <div className="flex gap-1.5">
                        ${o.status === 'diterima' && html`<button onClick=${() => handleOrderStatus(o.id_pesanan, 'disiapkan')} className="px-2.5 py-1 rounded-lg bg-halo-plum text-white font-bold">Siapkan</button>`}
                        ${o.status === 'disiapkan' && html`<button onClick=${() => handleOrderStatus(o.id_pesanan, 'dikirim')} className="px-2.5 py-1 rounded-lg bg-blue-600 text-white font-bold">Kirim Kurir</button>`}
                        ${o.status === 'dikirim' && html`<button onClick=${() => handleOrderStatus(o.id_pesanan, 'selesai')} className="px-2.5 py-1 rounded-lg bg-halo-emerald text-white font-bold">Selesai</button>`}
                      </div>
                    </div>
                  </div>
                `
              )}
            </div>
          </div>
        </div>
      `}

      <!-- MITRA LAB PORTAL -->
      ${user.peran === 'mitra' && user.mitra?.jenis === 'laboratorium' &&
      html`
        <div className="bg-white rounded-2xl p-5 border border-gray-200 shadow-halo-card space-y-4">
          <h2 className="font-bold text-base text-gray-900">Antrean Pemeriksaan Laboratorium & Unggah PDF BLOB (UC08)</h2>
          <p className="text-xs text-gray-500">Validasi header %PDF-, pemindaian malware EICAR, hash SHA-256, versioning otomatis, dan penautan langsung ke RME pasien.</p>
          <div className="space-y-3">
            ${labOrders.map(
              (l) => html`
                <div key=${l.id_pesanan_lab} className="p-4 rounded-xl bg-gray-50 border border-gray-200 flex flex-wrap items-center justify-between gap-3 text-xs">
                  <div>
                    <div className="font-bold text-sm text-gray-900">${l.jenis_tes}</div>
                    <div className="text-gray-600">Pasien: <strong>${l.nama_pasien}</strong> • Jadwal: ${l.jadwal} • Metode: ${l.metode}</div>
                    ${l.hasil_lab && html`<div className="text-emerald-700 font-mono text-[11px] mt-0.5">✓ PDF v${l.hasil_lab.versi} (SHA-256: ${l.hasil_lab.hash_sha256.slice(0, 14)}...) ${l.hasil_lab.id_entri_rme ? '• Tertaut RME' : ''}</div>`}
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className=${`px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase ${statusBadgeClass(l.status)}`}>${l.status}</span>
                    ${l.status === 'dijadwalkan' &&
                    html`<button onClick=${() => handleLabStatus(l.id_pesanan_lab, 'sampel_diambil')} className="px-3 py-1.5 rounded-lg bg-blue-600 text-white font-bold">Tandai Sampel Diambil</button>`}
                    <label className="px-3 py-1.5 rounded-lg bg-halo-primary text-white font-bold cursor-pointer">
                      ${uploadingLabId === l.id_pesanan_lab ? 'Mengunggah...' : '📄 Unggah Hasil PDF'}
                      <input type="file" accept="application/pdf" onChange=${(e) => handleUploadLabPdf(l.id_pesanan_lab, e.target.files?.[0])} className="hidden" />
                    </label>
                  </div>
                </div>
              `
            )}
          </div>
        </div>
      `}

      <!-- DOCTOR DASHBOARD (with Accept/Decline + Refund UC02 & Request RME Access UC05) -->
      ${user.peran === 'dokter' &&
      html`
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="bg-white rounded-2xl p-5 border border-gray-200 shadow-halo-card space-y-4">
            <h2 className="font-bold text-base text-gray-900">Kelola Jadwal Praktik (jadwal_dokter • Kelipatan 15 Menit)</h2>
            <form onSubmit=${handleAddSlot} className="flex flex-wrap gap-2">
              <input type="datetime-local" required value=${newSlotTime} onChange=${(e) => setNewSlotTime(e.target.value)} className="flex-1 border border-gray-300 rounded-xl px-3 py-2 text-xs" />
              <select value=${newSlotDur} onChange=${(e) => setNewSlotDur(e.target.value)} className="border border-gray-300 rounded-xl px-3 py-2 text-xs">
                <option value="15">15 Menit</option>
                <option value="30">30 Menit</option>
                <option value="45">45 Menit</option>
                <option value="60">60 Menit</option>
              </select>
              <button type="submit" className="px-4 py-2 rounded-xl bg-halo-primary text-white text-xs font-bold">+ Tambah Slot</button>
            </form>

            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 max-h-72 overflow-y-auto">
              ${doctorSlots.map(
                (s) => html`
                  <button
                    key=${s.id_slot}
                    disabled=${s.status === 'terpesan'}
                    onClick=${() => handleToggleSlot(s.id_slot)}
                    className=${`p-2.5 rounded-xl border text-xs font-bold text-left ${
                      s.status === 'terpesan'
                        ? 'bg-pink-50 border-halo-primary text-halo-primary cursor-not-allowed'
                        : s.status === 'tersedia'
                        ? 'bg-emerald-50 border-emerald-200 text-emerald-800 hover:bg-emerald-100'
                        : 'bg-gray-100 border-gray-200 text-gray-500'
                    }`}
                  >
                    <div>${s.waktu_mulai}</div>
                    <div className="text-[10px] uppercase mt-0.5">${s.durasi} mnt • ${s.status}</div>
                  </button>
                `
              )}
            </div>
          </div>

          <div className="bg-white rounded-2xl p-5 border border-gray-200 shadow-halo-card space-y-4">
            <h2 className="font-bold text-base text-gray-900">Antrean & Riwayat Konsultasi Pasien (UC02)</h2>
            <div className="space-y-2.5 max-h-80 overflow-y-auto">
              ${doctorConsultations.map(
                (c) => html`
                  <div key=${c.id_konsultasi} className="p-3.5 rounded-xl bg-gray-50 border border-gray-200 flex flex-wrap items-center justify-between gap-2 text-xs">
                    <div>
                      <div className="font-bold text-gray-900">${c.nama_pasien} (${c.jenis.toUpperCase()})</div>
                      <div className="text-gray-500">${c.waktu_mulai} • ${formatRupiah(c.biaya)}</div>
                    </div>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className=${`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${statusBadgeClass(c.status)}`}>${c.status}</span>
                      ${c.status === 'menunggu_dokter' &&
                      html`
                        <button onClick=${() => handleAcceptConsult(c.id_konsultasi)} className="px-2.5 py-1 rounded-lg bg-halo-emerald text-white font-bold">✓ Terima</button>
                        <button onClick=${() => handleDeclineConsult(c.id_konsultasi)} className="px-2.5 py-1 rounded-lg border border-red-300 text-red-700 font-bold">Tolak (Refund)</button>
                      `}
                      <button onClick=${() => handleRequestPatientRme(c.id_pasien)} className="px-2.5 py-1 rounded-lg border border-blue-200 text-blue-700 font-bold" title="Minta akses riwayat RME pasien (UC05)">
                        🔐 Minta RME
                      </button>
                      <button
                        onClick=${() => {
                          setActiveConsultationId(c.id_konsultasi);
                          navigate('doctors');
                        }}
                        className="px-3 py-1 rounded-lg bg-halo-primary text-white font-bold"
                      >
                        Buka Ruang
                      </button>
                    </div>
                  </div>
                `
              )}
            </div>
          </div>

          <div className="lg:col-span-2 bg-white rounded-2xl p-5 border border-gray-200 shadow-halo-card space-y-4">
            <h2 className="font-bold text-base text-gray-900">Rekam Medis Pasien & Addendum (UC05)</h2>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 max-h-96 overflow-y-auto">
              ${doctorRme.map(
                (r) => html`
                  <div key=${r.id_entri} className="p-4 rounded-xl bg-gray-50 border border-gray-200 space-y-1.5 text-xs">
                    <div className="flex justify-between">
                      <span className="font-bold text-gray-900">${r.nama_pasien} • ICD-10: ${r.diagnosis_icd10}</span>
                      <span className="text-gray-400">v${r.versi}</span>
                    </div>
                    <div className="text-gray-600">Keluhan: ${r.keluhan_utama}</div>
                    <div className="text-gray-600">Tata Laksana: ${r.rencana_tata_laksana}</div>
                    <div className="pt-1 flex justify-end gap-2">
                      <a href=${`/api/rme/${r.id_entri}/export`} target="_blank" className="px-2.5 py-1 rounded-lg border border-gray-300 text-gray-700 font-bold">📄 PDF</a>
                      <button
                        onClick=${() => {
                          setAddendumTarget(r);
                          setAddendumText(r.rencana_tata_laksana);
                        }}
                        className="px-3 py-1 rounded-lg border border-halo-primary text-halo-primary font-bold hover:bg-halo-primarySoft"
                      >
                        + Tambah Addendum
                      </button>
                    </div>
                  </div>
                `
              )}
            </div>
          </div>
        </div>
      `}

      <!-- Zoomable Physical Prescription Modal (FR-06.7) -->
      ${zoomRxUrl &&
      html`
        <div className="fixed inset-0 z-50 bg-black/85 flex flex-col items-center justify-center p-4" role="dialog" aria-modal="true">
          <div className="w-full max-w-4xl flex items-center justify-between text-white pb-3">
            <span className="text-xs font-bold">🔍 Verifikasi Foto Resep Fisik Resolusi Penuh (FR-06.7) • Zoom: ${rxZoomPct}%</span>
            <div className="flex gap-2">
              ${[100, 200, 300, 400].map(
                (z) => html`<button key=${z} onClick=${() => setRxZoomPct(z)} className=${`px-2.5 py-1 rounded-lg text-xs font-bold ${rxZoomPct === z ? 'bg-halo-primary' : 'bg-white/15'}`}>${z}%</button>`
              )}
              <button onClick=${() => setZoomRxUrl(null)} className="px-3 py-1 rounded-lg bg-red-600 text-xs font-bold">Tutup ✕</button>
            </div>
          </div>
          <div className="w-full max-w-4xl max-h-[80vh] overflow-auto bg-gray-900 rounded-2xl p-4 flex items-center justify-center">
            <img src=${zoomRxUrl} alt="Foto resep fisik" style=${{ width: `${rxZoomPct}%`, maxWidth: 'none' }} className="rounded-lg" />
          </div>
        </div>
      `}

      <!-- Addendum Modal -->
      ${addendumTarget &&
      html`
        <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4" role="dialog" aria-modal="true">
          <form onSubmit=${handleSubmitAddendum} className="bg-white rounded-2xl max-w-md w-full p-5 space-y-4 shadow-halo-elevated">
            <div className="flex justify-between items-center">
              <h3 className="font-bold text-base text-gray-900">Tambah Addendum RME (Immutable Audit)</h3>
              <button type="button" onClick=${() => setAddendumTarget(null)} className="font-bold text-gray-400">✕</button>
            </div>
            <div className="text-xs bg-gray-50 p-3 rounded-xl text-gray-600">
              <strong>Nilai Sebelumnya:</strong> ${addendumTarget.rencana_tata_laksana}
            </div>
            <div>
              <label className="block text-xs font-bold text-gray-700 mb-1">Pembaruan Rencana Tata Laksana (Addendum)</label>
              <textarea required rows="3" value=${addendumText} onChange=${(e) => setAddendumText(e.target.value)} className="w-full border border-gray-300 rounded-xl px-3 py-2 text-xs"></textarea>
            </div>
            <div className="flex gap-2">
              <button type="button" onClick=${() => setAddendumTarget(null)} className="flex-1 py-2.5 rounded-xl border border-gray-300 text-xs font-bold">Batal</button>
              <button type="submit" className="flex-1 py-2.5 rounded-xl bg-halo-primary text-white text-xs font-bold">Simpan Addendum</button>
            </div>
          </form>
        </div>
      `}
    </div>
  `;
}
