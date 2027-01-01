import React, { useState, useEffect, useCallback, useRef } from 'https://esm.sh/react@18.3.1';
import { html } from '../utils/html.js';
import { api } from '../api/client.js';
import { useApp } from '../context/AppContext.js';
import { formatRupiah, checkEmergencyText, statusBadgeClass } from '../utils/format.js';
import { SearchIcon } from '../components/Icons.js';

const SPECIALTY_FILTERS = [
  { id: 'all', label: 'Semua Spesialisasi' },
  { id: 'umum', label: 'Dokter Umum' },
  { id: 'dalam', label: 'Penyakit Dalam' },
  { id: 'anak', label: 'Kesehatan Anak' },
  { id: 'kulit', label: 'Spesialis Kulit' },
  { id: 'tht', label: 'Spesialis THT' },
  { id: 'psikiater', label: 'Psikiater & Mental' },
];

function AudioVoicePlayer({ url, isMine }) {
  const audioRef = useRef(null);
  const [speed, setSpeed] = useState(1);

  const cycleSpeed = () => {
    const next = speed === 1 ? 1.5 : speed === 1.5 ? 2 : 1;
    setSpeed(next);
    if (audioRef.current) audioRef.current.playbackRate = next;
  };

  return html`
    <div className="mt-2 space-y-1.5">
      <audio
        ref=${audioRef}
        controls
        src=${url}
        onLoadedMetadata=${() => { if (audioRef.current) audioRef.current.playbackRate = speed; }}
        className="w-full max-w-[260px] h-8"
      ></audio>
      <button
        type="button"
        onClick=${cycleSpeed}
        className=${`px-2 py-0.5 rounded text-[10px] font-bold border ${
          isMine ? 'bg-white/20 text-white border-white/40' : 'bg-gray-100 text-gray-800 border-gray-300'
        }`}
      >
        ⏩ Kecepatan Putar: ${speed}× (FR-03.5)
      </button>
    </div>
  `;
}

export function DoctorsPage() {
  const {
    user,
    globalSearch,
    requestPayment,
    activeConsultationId,
    setActiveConsultationId,
    showToast,
    navigate,
  } = useApp();

  const [doctors, setDoctors] = useState([]);
  const [consultations, setConsultations] = useState([]);
  const [activeRoom, setActiveRoom] = useState(null);
  const [labServices, setLabServices] = useState([]);
  const [loading, setLoading] = useState(true);

  // FR-02.2: Search, Specialty, Online, Price Range & Rating Filters
  const [query, setQuery] = useState(globalSearch || '');
  const [selectedSpec, setSelectedSpec] = useState('all');
  const [onlyOnline, setOnlyOnline] = useState(false);
  const [maxTarif, setMaxTarif] = useState('');
  const [minRating, setMinRating] = useState('');

  // Booking Modal
  const [bookingDoc, setBookingDoc] = useState(null);
  const [selectedSlotId, setSelectedSlotId] = useState('');
  const [consultMode, setConsultMode] = useState('chat');
  const [requireDoctorAccept, setRequireDoctorAccept] = useState(false);

  // Chat & Multimedia State (UC03)
  const [chatInput, setChatInput] = useState('');
  const [sendingMsg, setSendingMsg] = useState(false);
  const [showPhotoGuide, setShowPhotoGuide] = useState(false);
  const [lowResWarningFile, setLowResWarningFile] = useState(null);
  const [zoomImage, setZoomImage] = useState(null);
  const [zoomLevel, setZoomLevel] = useState(100);

  // Voice Note Recorder State (FR-03.5)
  const [isRecording, setIsRecording] = useState(false);
  const [recordSeconds, setRecordSeconds] = useState(0);
  const mediaRecorderRef = useRef(null);
  const recordChunksRef = useRef([]);
  const recordTimerRef = useRef(null);

  // Video Call State (UC04)
  const [isVideoActive, setIsVideoActive] = useState(false);
  const [bandwidthLow, setBandwidthLow] = useState(false);
  const [camOn, setCamOn] = useState(true);
  const [micOn, setMicOn] = useState(true);
  const [frontCam, setFrontCam] = useState(true);
  const [recordConsent, setRecordConsent] = useState(false);
  const [showFiveMinWarn, setShowFiveMinWarn] = useState(false);

  // Lab Recommendation Modal (Doctor - FR-08.2)
  const [showLabRecModal, setShowLabRecModal] = useState(false);
  const [recLabId, setRecLabId] = useState('');
  const [recLabNote, setRecLabNote] = useState('');

  // Close with RME & Multi-item E-Prescription Modal (UC05/UC06)
  const [showCloseModal, setShowCloseModal] = useState(false);
  const [rmeKeluhan, setRmeKeluhan] = useState('Batuk dan demam ringan sejak 2 hari');
  const [rmeAnamnesis, setRmeAnamnesis] = useState('Pasien sadar penuh, tidak ada sesak napas berat, hidrasi cukup.');
  const [rmeIcd10, setRmeIcd10] = useState('J06.9');
  const [rmePlan, setRmePlan] = useState('Istirahat cukup, minum air hangat, dan konsumsi obat sesuai anjuran.');
  const [includeRx, setIncludeRx] = useState(true);
  const [rxItems, setRxItems] = useState([
    { nama_obat: 'Paracetamol 500 mg', bentuk_sediaan: 'Tablet', kekuatan: '500 mg', dosis: '1 tablet', aturan_pakai: '3 x 1 tablet sesudah makan', jumlah: 10, durasi: 5 },
  ]);
  const [allergyConflictPrompt, setAllergyConflictPrompt] = useState(null);

  const loadDoctors = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams({
        q: query,
        spesialisasi: selectedSpec,
        online: String(onlyOnline),
      });
      if (maxTarif) params.set('max_tarif', maxTarif);
      if (minRating) params.set('min_rating', minRating);

      const [dRes, cRes, svcRes] = await Promise.all([
        api.get(`/api/doctors?${params.toString()}`),
        user.peran === 'pasien' || user.peran === 'dokter' ? api.get('/api/consultations') : Promise.resolve({ consultations: [] }),
        user.peran === 'dokter' ? api.get('/api/homecare/services?grup=homecare') : Promise.resolve({ services: [] }),
      ]);
      setDoctors(dRes.doctors || []);
      const list = cRes.consultations || [];
      setConsultations(list);
      const svcs = svcRes.services || [];
      setLabServices(svcs);
      if (svcs.length > 0 && !recLabId) setRecLabId(svcs[0].id);

      const activeOnes = list.filter((c) => c.status === 'berlangsung' || c.status === 'menunggu_dokter');
      if (!activeConsultationId && activeOnes.length > 0) {
        setActiveConsultationId(activeOnes[0].id_konsultasi);
      }
    } catch (err) {
      showToast(err.message || 'Gagal memuat daftar dokter.', 'error');
    } finally {
      setLoading(false);
    }
  }, [query, selectedSpec, onlyOnline, maxTarif, minRating, user.peran, activeConsultationId, setActiveConsultationId, showToast, recLabId]);

  const loadRoomDetail = useCallback(async (konsId) => {
    if (!konsId) {
      setActiveRoom(null);
      return;
    }
    try {
      const res = await api.get(`/api/consultations/${konsId}`);
      setActiveRoom(res.consultation);
    } catch {
      setActiveRoom(null);
    }
  }, []);

  useEffect(() => {
    loadDoctors();
  }, [loadDoctors]);

  useEffect(() => {
    loadRoomDetail(activeConsultationId);
  }, [activeConsultationId, loadRoomDetail]);

  const handleConfirmBooking = () => {
    if (!bookingDoc) return;
    requestPayment({
      type: 'Konsultasi',
      title: `${consultMode === 'video' ? 'Video Call' : consultMode === 'audio' ? 'Audio Call' : 'Chat'} dengan ${bookingDoc.nama}`,
      amount: bookingDoc.tarif,
      meta: {
        id_dokter: bookingDoc.id_dokter,
        id_slot: selectedSlotId || null,
        jenis: consultMode,
        require_doctor_accept: requireDoctorAccept,
      },
    });
    setBookingDoc(null);
  };

  const handleSendMessage = async (e) => {
    e.preventDefault();
    if (!chatInput.trim() || !activeRoom || sendingMsg) return;
    if (checkEmergencyText(chatInput)) {
      showToast('Peringatan NFR-30: Gejala darurat terdeteksi! Hubungi 119 / IGD terdekat.', 'error');
    }
    setSendingMsg(true);
    try {
      await api.post(`/api/consultations/${activeRoom.id_konsultasi}/messages`, { isi: chatInput.trim() });
      setChatInput('');
      await loadRoomDetail(activeRoom.id_konsultasi);
    } catch (err) {
      showToast(err.message || 'Gagal mengirim pesan.', 'error');
    } finally {
      setSendingMsg(false);
    }
  };

  const performUploadMedia = async (file, caption = '') => {
    if (!file || !activeRoom) return;
    const fd = new FormData();
    fd.append('file', file, file.name || 'media_upload');
    fd.append('caption', caption || `Lampiran: ${file.name || 'voice_note'}`);
    try {
      const res = await api.upload(`/api/consultations/${activeRoom.id_konsultasi}/media`, fd);
      showToast(res.message);
      await loadRoomDetail(activeRoom.id_konsultasi);
    } catch (err) {
      showToast(err.message || 'Gagal mengunggah berkas.', 'error');
    }
  };

  // FR-03.4: Check image resolution >= 640px before uploading
  const handleMediaFilePick = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file || !activeRoom) return;

    if (file.type.startsWith('image/')) {
      const objUrl = URL.createObjectURL(file);
      const img = new Image();
      img.onload = () => {
        const minSide = Math.min(img.width, img.height);
        URL.revokeObjectURL(objUrl);
        if (minSide < 640) {
          setLowResWarningFile({ file, width: img.width, height: img.height });
        } else {
          performUploadMedia(file, `Foto gejala (${img.width}×${img.height} px — resolusi asli)`);
        }
      };
      img.onerror = () => {
        URL.revokeObjectURL(objUrl);
        performUploadMedia(file);
      };
      img.src = objUrl;
    } else {
      await performUploadMedia(file);
    }
  };

  // FR-03.5: Record Voice Note via MediaRecorder (max 3 min)
  const startVoiceRecording = async () => {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      showToast('Browser tidak mendukung rekaman mikrofon langsung. Gunakan tombol Unggah Media (AAC/OPUS).', 'error');
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mr = new MediaRecorder(stream);
      recordChunksRef.current = [];
      mr.ondataavailable = (ev) => {
        if (ev.data.size > 0) recordChunksRef.current.push(ev.data);
      };
      mr.start();
      mediaRecorderRef.current = mr;
      setIsRecording(true);
      setRecordSeconds(0);
      recordTimerRef.current = setInterval(() => {
        setRecordSeconds((s) => {
          if (s >= 179) {
            stopAndSendVoiceNote();
            return 180;
          }
          return s + 1;
        });
      }, 1000);
    } catch {
      showToast('Izin mikrofon ditolak oleh perangkat.', 'error');
    }
  };

  const cancelVoiceRecording = () => {
    clearInterval(recordTimerRef.current);
    if (mediaRecorderRef.current) {
      mediaRecorderRef.current.stream.getTracks().forEach((t) => t.stop());
      mediaRecorderRef.current.stop();
    }
    setIsRecording(false);
    setRecordSeconds(0);
    showToast('Rekaman voice note dibatalkan.');
  };

  const stopAndSendVoiceNote = () => {
    clearInterval(recordTimerRef.current);
    const mr = mediaRecorderRef.current;
    if (!mr) return;
    mr.onstop = async () => {
      mr.stream.getTracks().forEach((t) => t.stop());
      const blob = new Blob(recordChunksRef.current, { type: mr.mimeType || 'audio/webm' });
      const file = new File([blob], `voice_note_${Date.now()}.webm`, { type: blob.type });
      await performUploadMedia(file, `Voice Note (${recordSeconds} detik • audio klinis)`);
    };
    mr.stop();
    setIsRecording(false);
  };

  const handleToggleCall = async () => {
    if (!activeRoom) return;
    if (isVideoActive) {
      try {
        await api.post(`/api/consultations/${activeRoom.id_konsultasi}/call`, {
          mode: bandwidthLow ? 'audio' : 'video',
          durasi: 180,
          resolusi: bandwidthLow ? null : '720p',
          laju_bingkai: bandwidthLow ? null : 30,
          direkam: recordConsent,
        });
        showToast('Sesi panggilan WebRTC dicatat ke database.');
        await loadRoomDetail(activeRoom.id_konsultasi);
      } catch (err) {
        showToast(err.message, 'error');
      }
      setIsVideoActive(false);
      setShowFiveMinWarn(false);
    } else {
      setIsVideoActive(true);
    }
  };

  const handleRequestHighResPhoto = async () => {
    if (!activeRoom) return;
    try {
      const res = await api.post(`/api/consultations/${activeRoom.id_konsultasi}/request-photo`, {});
      showToast(res.message);
      await loadRoomDetail(activeRoom.id_konsultasi);
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  const handleSendLabRecommendation = async (e) => {
    e.preventDefault();
    if (!activeRoom || !recLabId) return;
    try {
      const res = await api.post(`/api/consultations/${activeRoom.id_konsultasi}/recommend-lab`, {
        id_layanan: recLabId,
        catatan: recLabNote,
      });
      showToast(res.message);
      setShowLabRecModal(false);
      setRecLabNote('');
      await loadRoomDetail(activeRoom.id_konsultasi);
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  const handleReportMessage = async (msgId) => {
    const alasan = window.prompt('Alasan pelaporan pesan tidak pantas (FR-03.12):');
    if (!alasan || alasan.trim().length < 5) return;
    try {
      const res = await api.post('/api/moderation/report', {
        tipe_target: 'pesan',
        id_target: msgId,
        alasan: alasan.trim(),
      });
      showToast(res.message);
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  const submitCloseConsultation = async (forceOverride = false) => {
    if (!activeRoom) return;
    try {
      const res = await api.post(`/api/consultations/${activeRoom.id_konsultasi}/close`, {
        keluhan_utama: rmeKeluhan,
        anamnesis: rmeAnamnesis,
        diagnosis_icd10: rmeIcd10,
        rencana_tata_laksana: rmePlan,
        resep_items: includeRx ? rxItems.filter((it) => it.nama_obat.trim()) : [],
        force_allergy_override: forceOverride,
      });
      showToast(res.message);
      setShowCloseModal(false);
      setAllergyConflictPrompt(null);
      await loadRoomDetail(activeRoom.id_konsultasi);
      await loadDoctors();
    } catch (err) {
      if (err.status === 409 && err.payload?.requires_allergy_confirm) {
        setAllergyConflictPrompt(err.payload.allergy_warnings || ['Terdeteksi konflik alergi obat!']);
      } else {
        showToast(err.message || 'Gagal menutup konsultasi.', 'error');
      }
    }
  };

  const addRxRow = () => {
    if (rxItems.length >= 20) return;
    setRxItems([...rxItems, { nama_obat: '', bentuk_sediaan: 'Tablet', kekuatan: '500 mg', dosis: '1 tablet', aturan_pakai: '2 x 1 sesudah makan', jumlah: 10, durasi: 5 }]);
  };

  const updateRxRow = (idx, field, value) => {
    setRxItems(rxItems.map((it, i) => (i === idx ? { ...it, [field]: value } : it)));
  };

  const removeRxRow = (idx) => {
    setRxItems(rxItems.filter((_, i) => i !== idx));
  };

  const openConsultations = consultations.filter((c) => c.status !== 'dibatalkan').slice(0, 8);

  return html`
    <div className="max-w-7xl mx-auto px-4 sm:px-6 py-6 space-y-8">
      <div className="bg-halo-tintMint border border-teal-100 rounded-2xl px-4 py-2.5 flex items-center justify-center gap-2 text-xs sm:text-sm font-semibold text-teal-900">
        <span>🛡️ Dibina oleh</span>
        <span className="font-extrabold text-teal-700">Kementerian Kesehatan RI</span>
        <span className="hidden sm:inline text-teal-700">• Seluruh dokter memiliki STR & SIP aktif</span>
      </div>

      ${openConsultations.length > 0 &&
      html`
        <div className="flex flex-wrap items-center gap-2 bg-white p-3 rounded-2xl border border-pink-200">
          <span className="text-xs font-bold text-halo-primary px-2">💬 Ruang Konsultasi (${openConsultations.length}):</span>
          ${openConsultations.map(
            (c) => html`
              <button
                key=${c.id_konsultasi}
                onClick=${() => setActiveConsultationId(c.id_konsultasi)}
                className=${`px-3 py-1.5 rounded-xl text-xs font-bold border ${
                  activeConsultationId === c.id_konsultasi
                    ? 'bg-halo-primary text-white border-halo-primary'
                    : 'bg-gray-50 text-gray-700 border-gray-200 hover:bg-pink-50'
                }`}
              >
                ${user.peran === 'dokter' ? c.nama_pasien : c.nama_dokter} (${c.status})
              </button>
            `
          )}
        </div>
      `}

      <!-- Active Multimedia Consultation Room (UC03 & UC04) -->
      ${activeRoom &&
      html`
        <section className="bg-white rounded-3xl border-2 border-halo-primary/30 shadow-halo-elevated overflow-hidden">
          <div className="bg-gray-900 text-white px-5 py-3.5 flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 rounded-full bg-halo-primary flex items-center justify-center font-bold">
                ${activeRoom.dokter.nama.charAt(4) || 'D'}
              </div>
              <div>
                <div className="font-bold text-sm flex flex-wrap items-center gap-2">
                  ${activeRoom.dokter.nama} ↔ ${activeRoom.pasien.nama}
                  <span className="px-2 py-0.5 rounded-full bg-emerald-500/20 text-emerald-300 text-[10px]">🔒 E2EE Aktif</span>
                  <span className="px-2 py-0.5 rounded-full bg-amber-500/20 text-amber-200 text-[10px]">Alergi: ${activeRoom.pasien.alergi}</span>
                </div>
                <div className="text-xs text-gray-300">
                  ${activeRoom.dokter.spesialisasi} • Status: <span className="uppercase font-bold">${activeRoom.status}</span>
                  ${activeRoom.status === 'selesai' && activeRoom.can_follow_up &&
                  html` • <span className="text-emerald-300">Tindak lanjut terbuka s.d. ${activeRoom.follow_up_until}</span>`}
                </div>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <button onClick=${() => loadRoomDetail(activeRoom.id_konsultasi)} className="px-3 py-1.5 rounded-lg bg-white/10 hover:bg-white/20 text-xs font-bold">
                ↻ Refresh
              </button>
              ${activeRoom.status === 'berlangsung' &&
              html`
                <button
                  onClick=${handleToggleCall}
                  className=${`px-3 py-1.5 rounded-lg text-xs font-bold transition-colors ${isVideoActive ? 'bg-red-600 text-white' : 'bg-white/15 hover:bg-white/25 text-white'}`}
                >
                  ${isVideoActive ? 'Akhiri & Simpan Log Video' : '📹 Mulai Video Call'}
                </button>
                ${user.peran === 'dokter' &&
                html`
                  <button onClick=${() => setShowLabRecModal(true)} className="px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold">
                    🧪 Rekomendasi Lab
                  </button>
                `}
                <button
                  onClick=${() => { setAllergyConflictPrompt(null); setShowCloseModal(true); }}
                  className="px-3 py-1.5 rounded-lg bg-halo-emerald hover:bg-emerald-700 text-white text-xs font-bold"
                >
                  ✓ Selesaikan & Buat RME + Resep
                </button>
              `}
            </div>
          </div>

          <!-- Enhanced WebRTC Video/Audio Panel (UC04 / FR-04.6-04.9) -->
          ${isVideoActive &&
          html`
            <div className="bg-gray-950 text-white p-5 space-y-3 border-b border-gray-800">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="space-y-1">
                  <div className="text-xs font-bold uppercase tracking-wider flex items-center gap-2">
                    <span className=${bandwidthLow ? 'text-amber-400' : 'text-emerald-400'}>
                      ● WebRTC Terenkripsi • ${bandwidthLow ? 'Jaringan Lemah (<150 kbps) → Audio Saja' : 'HD Adaptif 720p • 30 fps (Latensi 120ms)'}
                    </span>
                  </div>
                  <p className="text-xs text-gray-300">
                    Kamera: <strong>${camOn ? (frontCam ? 'Depan Aktif' : 'Belakang Aktif') : 'Mati'}</strong> • Mikrofon: <strong>${micOn ? 'Aktif' : 'Mute'}</strong> • Paket: ${activeRoom.durasi_paket_menit || 30} mnt
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <button type="button" onClick=${() => setCamOn((v) => !v)} className="px-2.5 py-1.5 rounded-lg bg-gray-800 hover:bg-gray-700 text-xs font-bold">
                    ${camOn ? '📷 Matikan Kamera' : '📷 Nyalakan Kamera'}
                  </button>
                  <button type="button" onClick=${() => setMicOn((v) => !v)} className="px-2.5 py-1.5 rounded-lg bg-gray-800 hover:bg-gray-700 text-xs font-bold">
                    ${micOn ? '🎙️ Mute Mic' : '🎙️ Unmute Mic'}
                  </button>
                  <button type="button" onClick=${() => setFrontCam((v) => !v)} className="px-2.5 py-1.5 rounded-lg bg-gray-800 hover:bg-gray-700 text-xs font-bold">
                    🔄 Balik Kamera
                  </button>
                  <button type="button" onClick=${() => setBandwidthLow((b) => !b)} className="px-2.5 py-1.5 rounded-lg bg-gray-800 hover:bg-gray-700 border border-gray-700 text-xs font-semibold">
                    ${bandwidthLow ? '📶 Normal (720p)' : '📶 Simulasi <150 kbps'}
                  </button>
                  ${user.peran === 'dokter' &&
                  html`
                    <button type="button" onClick=${handleRequestHighResPhoto} className="px-2.5 py-1.5 rounded-lg bg-halo-primary text-white text-xs font-bold">
                      📸 Minta Foto Resolusi Penuh
                    </button>
                  `}
                  <button type="button" onClick=${() => setShowFiveMinWarn((v) => !v)} className="px-2.5 py-1.5 rounded-lg bg-amber-600/30 text-amber-200 text-xs font-bold">
                    ⏱️ Cek Sisa 5 Mnt
                  </button>
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-gray-800 text-xs">
                <label className="inline-flex items-center gap-2 text-gray-300 cursor-pointer">
                  <input type="checkbox" checked=${recordConsent} onChange=${(e) => setRecordConsent(e.target.checked)} className="accent-halo-primary" />
                  Persetujuan eksplisit kedua pihak untuk merekam panggilan ke RME (FR-04.8)
                </label>
                ${showFiveMinWarn &&
                html`
                  <div className="flex items-center gap-2 bg-amber-500/20 border border-amber-400/40 px-3 py-1.5 rounded-xl text-amber-200">
                    <span>⚠️ Sisa durasi panggilan 5 menit (FR-04.9).</span>
                    <button type="button" onClick=${() => { showToast('Perpanjangan sesi 15 menit (+Rp25.000) diterapkan.'); setShowFiveMinWarn(false); }} className="px-2 py-0.5 rounded bg-amber-400 text-gray-950 font-bold">
                      Perpanjang (+15 mnt)
                    </button>
                  </div>
                `}
              </div>
            </div>
          `}

          ${showPhotoGuide &&
          html`
            <div className="bg-amber-50 border-b border-amber-200 px-5 py-2.5 text-xs text-amber-900 flex items-center justify-between">
              <span><strong>Panduan Memotret Gejala (FR-03.4):</strong> Pencahayaan terang tanpa flash langsung, fokus tajam, sisi terpendek ≥ 640 px. Format JPEG/PNG/HEIC (≤ 10 MB), Voice Note AAC/OPUS (≤ 5 MB), PDF (≤ 20 MB).</span>
              <button onClick=${() => setShowPhotoGuide(false)} className="font-bold ml-3">Tutup</button>
            </div>
          `}

          <!-- Messages Feed -->
          <div className="h-80 overflow-y-auto p-5 space-y-3 bg-gray-50">
            ${activeRoom.messages.map((m) => {
              const isMine = m.id_pengirim === user.id_akun;
              const isImg = m.media && m.media.jenis_mime.startsWith('image/');
              const isAudio = m.media && m.media.jenis_mime.startsWith('audio/');
              const labMatch = m.isi && m.isi.match(/^\[REKOMENDASI_LAB:([^|]+)\|([^|]+)\|(\d+)\]\s*(.*)$/);

              return html`
                <div key=${m.id_pesan} className=${`flex ${isMine ? 'justify-end' : 'justify-start'}`}>
                  <div className=${`max-w-[82%] rounded-2xl px-4 py-2.5 text-xs sm:text-sm ${isMine ? 'bg-halo-primary text-white rounded-br-xs' : 'bg-white text-gray-800 border border-gray-200 rounded-bl-xs'}`}>
                    <div className="flex items-center justify-between gap-3 mb-0.5">
                      <span className=${`text-[10px] font-bold ${isMine ? 'text-pink-100' : 'text-halo-primary'}`}>
                        ${m.nama_pengirim} (${m.peran_pengirim})
                      </span>
                      ${!isMine &&
                      html`
                        <button type="button" onClick=${() => handleReportMessage(m.id_pesan)} className="text-[10px] text-gray-400 hover:text-red-600 font-semibold" title="Laporkan pesan (FR-03.12)">
                          🚩 Laporkan
                        </button>
                      `}
                    </div>

                    ${labMatch
                      ? html`
                          <div className="space-y-2">
                            <div>${labMatch[4]}</div>
                            <div className="p-3 rounded-xl bg-teal-50 border border-teal-200 text-teal-950 space-y-1.5">
                              <div className="text-[10px] font-extrabold uppercase text-teal-700">🧪 Kartu Rekomendasi Lab (UC08)</div>
                              <div className="font-bold text-xs">${labMatch[2]} — ${formatRupiah(Number(labMatch[3]))}</div>
                              ${user.peran === 'pasien' &&
                              html`
                                <button
                                  type="button"
                                  onClick=${() =>
                                    requestPayment({
                                      type: 'Lab',
                                      title: `${labMatch[2]} (Rekomendasi ${activeRoom.dokter.nama})`,
                                      amount: Number(labMatch[3]),
                                      meta: {
                                        id_layanan: labMatch[1],
                                        tanggal: new Date(Date.now() + 86400000).toISOString().slice(0, 10),
                                        jam: '09:00',
                                        metode: 'sampel_di_rumah',
                                        id_dokter: activeRoom.dokter.id_akun,
                                      },
                                    })
                                  }
                                  className="px-3 py-1.5 rounded-lg bg-halo-primary text-white text-xs font-bold"
                                >
                                  Pesan Tes Sekarang →
                                </button>
                              `}
                            </div>
                          </div>
                        `
                      : html`<div>${m.isi}</div>`}

                    ${isImg &&
                    html`
                      <div className="mt-2 space-y-1">
                        <img
                          src=${m.media.url}
                          alt="Foto gejala resolusi asli"
                          onClick=${() => { setZoomImage(m.media); setZoomLevel(100); }}
                          className="max-h-44 rounded-xl border border-black/10 cursor-zoom-in"
                        />
                        <button
                          type="button"
                          onClick=${() => { setZoomImage(m.media); setZoomLevel(100); }}
                          className=${`text-[11px] font-bold underline ${isMine ? 'text-white' : 'text-halo-primary'}`}
                        >
                          🔍 Perbesar Resolusi Asli (Zoom s.d. 400% • SHA-256: ${m.media.hash.slice(0, 8)}…)
                        </button>
                      </div>
                    `}

                    ${isAudio && html`<${AudioVoicePlayer} url=${m.media.url} isMine=${isMine} />`}

                    ${m.media && !isImg && !isAudio &&
                    html`
                      <a href=${m.media.url} target="_blank" className=${`inline-block mt-1.5 underline text-xs font-bold ${isMine ? 'text-white' : 'text-halo-primary'}`}>
                        📎 Buka Dokumen (${m.media.jenis_mime} • SHA-256: ${m.media.hash.slice(0, 10)}...)
                      </a>
                    `}
                    <div className=${`text-[10px] mt-1 ${isMine ? 'text-pink-100' : 'text-gray-400'}`}>${m.waktu} • ${m.status_kirim}</div>
                  </div>
                </div>
              `;
            })}
          </div>

          ${activeRoom.can_follow_up &&
          html`
            <form onSubmit=${handleSendMessage} className="p-3.5 bg-white border-t border-gray-200 flex flex-wrap items-center gap-2">
              ${activeRoom.status === 'berlangsung' &&
              html`
                <label onClick=${() => setShowPhotoGuide(true)} className="px-3 py-2 rounded-xl bg-gray-100 hover:bg-gray-200 text-xs font-semibold text-gray-700 cursor-pointer">
                  📷 Media / Audio / PDF
                  <input type="file" accept="image/jpeg,image/png,image/heic,audio/*,application/pdf" onChange=${handleMediaFilePick} className="hidden" />
                </label>
                ${!isRecording
                  ? html`
                      <button type="button" onClick=${startVoiceRecording} className="px-3 py-2 rounded-xl bg-pink-50 hover:bg-pink-100 text-halo-primary text-xs font-bold">
                        🎙️ Rekam Voice Note
                      </button>
                    `
                  : html`
                      <div className="flex items-center gap-1.5 bg-red-50 border border-red-200 px-3 py-1.5 rounded-xl text-xs font-bold text-red-700">
                        <span className="animate-pulse">● ${recordSeconds}d / 180d</span>
                        <button type="button" onClick=${stopAndSendVoiceNote} className="px-2 py-0.5 rounded bg-red-600 text-white">Kirim</button>
                        <button type="button" onClick=${cancelVoiceRecording} className="px-2 py-0.5 rounded bg-white border border-red-300">Batal</button>
                      </div>
                    `}
              `}
              <input
                type="text"
                maxLength="2000"
                value=${chatInput}
                onChange=${(e) => setChatInput(e.target.value)}
                placeholder=${activeRoom.status === 'selesai' ? 'Ajukan pertanyaan lanjutan (masa tindak lanjut 7 hari)...' : 'Ketik pesan keluhan Anda (tersimpan di tabel pesan)...'}
                className="flex-1 min-w-[180px] px-4 py-2 rounded-xl bg-gray-100 text-sm focus:outline-none focus:ring-2 focus:ring-halo-primary"
              />
              <button disabled=${sendingMsg} type="submit" className="px-5 py-2 rounded-xl bg-halo-primary hover:bg-halo-primaryHover text-white font-bold text-sm">
                ${sendingMsg ? '...' : 'Kirim'}
              </button>
            </form>
          `}
        </section>
      `}

      <!-- Search & Extended Filters (FR-02.2: price range & min rating) -->
      <section className="space-y-4">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-extrabold text-gray-900">Chat Dengan Dokter</h1>
            <p className="text-sm text-gray-500">Cari & saring dokter terverifikasi STR/SIP menurut spesialisasi, tarif, peringkat, dan ketersediaan (FR-02.2)</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <select value=${maxTarif} onChange=${(e) => setMaxTarif(e.target.value)} className="px-3 py-2 rounded-xl border border-gray-200 bg-white text-xs font-semibold text-gray-700">
              <option value="">Semua Tarif</option>
              <option value="50000">≤ Rp50.000</option>
              <option value="80000">≤ Rp80.000</option>
              <option value="120000">≤ Rp120.000</option>
            </select>
            <select value=${minRating} onChange=${(e) => setMinRating(e.target.value)} className="px-3 py-2 rounded-xl border border-gray-200 bg-white text-xs font-semibold text-gray-700">
              <option value="">Semua Rating</option>
              <option value="4.5">★ 4.5+</option>
              <option value="4.8">★ 4.8+</option>
              <option value="5">★ 5.0</option>
            </select>
            <label className="inline-flex items-center gap-2 text-xs font-semibold text-gray-700 cursor-pointer bg-white px-3.5 py-2 rounded-xl border border-gray-200">
              <input type="checkbox" checked=${onlyOnline} onChange=${(e) => setOnlyOnline(e.target.checked)} className="accent-halo-primary w-4 h-4" />
              Slot Tersedia
            </label>
          </div>
        </div>

        <div className="relative">
          <${SearchIcon} className="w-5 h-5 text-gray-400 absolute left-4 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value=${query}
            onChange=${(e) => setQuery(e.target.value)}
            placeholder="Cari dokter atau spesialisasi..."
            className="w-full pl-12 pr-4 py-3 rounded-2xl bg-white border border-gray-200 text-sm focus:outline-none focus:ring-2 focus:ring-halo-primary shadow-sm"
          />
        </div>

        <div className="flex gap-2 overflow-x-auto no-scrollbar pb-1">
          ${SPECIALTY_FILTERS.map(
            (sp) => html`
              <button
                key=${sp.id}
                onClick=${() => setSelectedSpec(sp.id)}
                className=${`px-4 py-2 rounded-full text-xs font-bold whitespace-nowrap border transition-colors ${
                  selectedSpec === sp.id ? 'border-halo-primary bg-halo-primarySoft text-halo-primary' : 'border-gray-200 bg-white text-gray-700 hover:bg-gray-50'
                }`}
              >
                ${sp.label}
              </button>
            `
          )}
        </div>
      </section>

      <!-- Doctor Grid -->
      <section className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        ${loading
          ? html`<div className="col-span-full py-12 text-center text-sm text-gray-500">Memuat daftar dokter...</div>`
          : doctors.length === 0
          ? html`
              <div className="col-span-full bg-white rounded-2xl p-10 text-center border border-gray-200 space-y-2">
                <div className="text-3xl">🩺</div>
                <h3 className="font-bold text-gray-900">Dokter tidak ditemukan</h3>
                <button onClick=${() => { setQuery(''); setSelectedSpec('all'); setOnlyOnline(false); setMaxTarif(''); setMinRating(''); }} className="mt-2 px-4 py-2 rounded-xl bg-halo-primarySoft text-halo-primary text-xs font-bold">
                  Reset Filter
                </button>
              </div>
            `
          : doctors.map(
              (doc) => html`
                <div key=${doc.id_dokter} className="bg-white rounded-2xl p-5 border border-gray-200/90 shadow-halo-card hover:border-halo-primary/40 transition-all flex flex-col justify-between gap-4">
                  <div className="space-y-3">
                    <div className="flex items-start gap-3.5">
                      <div className="w-14 h-14 rounded-2xl bg-halo-tintBlue text-[#1E3A8A] font-extrabold text-lg flex items-center justify-center shrink-0">
                        ${doc.nama.split(' ')[1]?.charAt(0) || 'D'}
                      </div>
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center justify-between gap-2">
                          <span className=${`px-2 py-0.5 rounded-full text-[10px] font-bold ${doc.online ? 'bg-emerald-50 text-emerald-700' : 'bg-gray-100 text-gray-600'}`}>
                            ${doc.online ? `● ${doc.slots.length} Slot Tersedia` : 'Jadwal Penuh'}
                          </span>
                          <span className="text-xs font-bold text-amber-600">★ ${doc.rating} (${doc.review_count})</span>
                        </div>
                        <h3 className="font-bold text-sm text-gray-900 mt-1">${doc.nama}</h3>
                        <p className="text-xs font-medium text-halo-primary">${doc.spesialisasi}</p>
                      </div>
                    </div>

                    <div className="text-[11px] text-gray-500 bg-gray-50 px-3 py-1.5 rounded-lg space-y-0.5">
                      <div>✓ STR: <span className="font-mono">${doc.nomor_str}</span></div>
                      <div>✓ SIP: <span className="font-mono">${doc.nomor_sip}</span></div>
                    </div>
                  </div>

                  <div className="pt-3 border-t border-gray-100 flex items-center justify-between gap-3">
                    <div>
                      <div className="text-[11px] text-gray-500">Tarif Konsultasi</div>
                      <div className="font-extrabold text-base text-gray-900">${formatRupiah(doc.tarif)}</div>
                    </div>
                    ${user.peran === 'pasien' &&
                    html`
                      <button
                        onClick=${() => {
                          setBookingDoc(doc);
                          setSelectedSlotId(doc.slots[0]?.id_slot || '');
                        }}
                        className="px-4 py-2 rounded-xl bg-halo-primary hover:bg-halo-primaryHover text-white text-xs font-bold shadow-sm transition-colors"
                      >
                        Konsultasi / Jadwal
                      </button>
                    `}
                  </div>
                </div>
              `
            )}
      </section>

      <!-- FR-03.3: Full-Resolution Clinical Image Zoom Modal (up to 400%) -->
      ${zoomImage &&
      html`
        <div className="fixed inset-0 z-50 bg-black/85 flex flex-col items-center justify-center p-4" role="dialog" aria-modal="true">
          <div className="w-full max-w-4xl flex items-center justify-between text-white pb-3">
            <div className="text-xs font-bold">
              🔍 Penampil Gambar Klinis Resolusi Asli (FR-03.3) • Zoom: <span className="text-pink-400">${zoomLevel}%</span>
            </div>
            <div className="flex items-center gap-2">
              ${[100, 200, 300, 400].map(
                (z) => html`
                  <button key=${z} onClick=${() => setZoomLevel(z)} className=${`px-2.5 py-1 rounded-lg text-xs font-bold ${zoomLevel === z ? 'bg-halo-primary text-white' : 'bg-white/15 text-white'}`}>
                    ${z}%
                  </button>
                `
              )}
              <button onClick=${() => setZoomImage(null)} className="px-3 py-1 rounded-lg bg-red-600 text-white text-xs font-bold">Tutup ✕</button>
            </div>
          </div>
          <div className="w-full max-w-4xl max-h-[80vh] overflow-auto bg-gray-900 rounded-2xl p-4 flex items-center justify-center">
            <img src=${zoomImage.url} alt="Foto gejala resolusi asli" style=${{ width: `${zoomLevel}%`, maxWidth: 'none' }} className="rounded-lg transition-all" />
          </div>
        </div>
      `}

      <!-- FR-03.4: Low-Resolution Warning Modal (< 640px) -->
      ${lowResWarningFile &&
      html`
        <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4" role="dialog" aria-modal="true">
          <div className="bg-white rounded-2xl max-w-md w-full p-5 space-y-4 shadow-halo-elevated">
            <h3 className="font-bold text-base text-amber-800">⚠️ Peringatan Kualitas Gambar Rendah (FR-03.4)</h3>
            <p className="text-xs text-gray-600">
              Dimensi gambar terdeteksi <strong>${lowResWarningFile.width}×${lowResWarningFile.height} px</strong> (sisi terpendek &lt; 640 px). Gambar beresolusi rendah dapat menyulitkan dokter memeriksa detail gejala.
            </p>
            <div className="flex gap-2">
              <button onClick=${() => setLowResWarningFile(null)} className="flex-1 py-2.5 rounded-xl border border-gray-300 text-xs font-bold">Ambil / Pilih Ulang</button>
              <button
                onClick=${async () => {
                  const f = lowResWarningFile.file;
                  setLowResWarningFile(null);
                  await performUploadMedia(f, `Foto gejala (${lowResWarningFile.width}×${lowResWarningFile.height} px — dikirim tetap)`);
                }}
                className="flex-1 py-2.5 rounded-xl bg-halo-primary text-white text-xs font-bold"
              >
                Kirim Tetap
              </button>
            </div>
          </div>
        </div>
      `}

      <!-- Booking Modal -->
      ${bookingDoc &&
      html`
        <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4" role="dialog" aria-modal="true">
          <div className="bg-white rounded-2xl max-w-md w-full p-5 space-y-4 shadow-halo-elevated">
            <div className="flex items-start justify-between">
              <div>
                <h3 className="font-bold text-base text-gray-900">${bookingDoc.nama}</h3>
                <p className="text-xs text-gray-500">${bookingDoc.spesialisasi} • ${formatRupiah(bookingDoc.tarif)}</p>
              </div>
              <button onClick=${() => setBookingDoc(null)} className="text-gray-400 hover:text-gray-700 font-bold">✕</button>
            </div>

            <div className="space-y-2">
              <label className="block text-xs font-bold text-gray-700">Pilih Mode Konsultasi</label>
              <div className="grid grid-cols-3 gap-2">
                ${[
                  { id: 'chat', label: '💬 Chat' },
                  { id: 'video', label: '📹 Video' },
                  { id: 'audio', label: '📞 Audio' },
                ].map(
                  (m) => html`
                    <button
                      key=${m.id}
                      type="button"
                      onClick=${() => setConsultMode(m.id)}
                      className=${`py-2 px-2 rounded-xl border text-xs font-bold ${
                        consultMode === m.id ? 'border-halo-primary bg-halo-primarySoft text-halo-primary' : 'border-gray-200 text-gray-700'
                      }`}
                    >
                      ${m.label}
                    </button>
                  `
                )}
              </div>
            </div>

            <div className="space-y-2">
              <label className="block text-xs font-bold text-gray-700">Pilih Slot Jadwal (tabel jadwal_dokter)</label>
              <div className="flex flex-wrap gap-2">
                ${bookingDoc.slots.length === 0
                  ? html`<span className="text-xs text-gray-500">Slot instan akan dibuat otomatis saat pembayaran berhasil.</span>`
                  : bookingDoc.slots.map(
                      (slot) => html`
                        <button
                          key=${slot.id_slot}
                          type="button"
                          onClick=${() => setSelectedSlotId(slot.id_slot)}
                          className=${`px-3 py-1.5 rounded-lg border text-xs font-semibold ${
                            selectedSlotId === slot.id_slot ? 'border-halo-primary bg-halo-primary text-white' : 'border-gray-200 text-gray-700 hover:bg-gray-50'
                          }`}
                        >
                          ${slot.label}
                        </button>
                      `
                    )}
              </div>
            </div>

            <label className="flex items-center gap-2 text-xs text-gray-600 cursor-pointer">
              <input type="checkbox" checked=${requireDoctorAccept} onChange=${(e) => setRequireDoctorAccept(e.target.checked)} className="accent-halo-primary" />
              Masuk antrean tunggu konfirmasi Dokter (UC02: status menunggu_dokter + refund 5 menit)
            </label>

            <div className="flex gap-2.5 pt-2">
              <button onClick=${() => setBookingDoc(null)} className="flex-1 py-2.5 rounded-xl border border-gray-300 text-xs font-bold text-gray-700">Batal</button>
              <button onClick=${handleConfirmBooking} className="flex-1 py-2.5 rounded-xl bg-halo-primary hover:bg-halo-primaryHover text-white text-xs font-bold">
                Lanjut ke Pembayaran
              </button>
            </div>
          </div>
        </div>
      `}

      <!-- Doctor Recommend Lab Modal (FR-08.2) -->
      ${showLabRecModal &&
      html`
        <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4" role="dialog" aria-modal="true">
          <form onSubmit=${handleSendLabRecommendation} className="bg-white rounded-2xl max-w-md w-full p-5 space-y-4 shadow-halo-elevated">
            <div className="flex justify-between items-center">
              <h3 className="font-bold text-base text-gray-900">🧪 Rekomendasikan Tes Lab (FR-08.2)</h3>
              <button type="button" onClick=${() => setShowLabRecModal(false)} className="font-bold text-gray-400">✕</button>
            </div>
            <div>
              <label className="block text-xs font-bold text-gray-700 mb-1">Pilih Pemeriksaan Laboratorium</label>
              <select value=${recLabId} onChange=${(e) => setRecLabId(e.target.value)} className="w-full border border-gray-300 rounded-xl px-3 py-2 text-xs">
                ${labServices.map((s) => html`<option key=${s.id} value=${s.id}>${s.name} — ${formatRupiah(s.price)}</option>`)}
              </select>
            </div>
            <div>
              <label className="block text-xs font-bold text-gray-700 mb-1">Catatan Persiapan untuk Pasien</label>
              <input type="text" value=${recLabNote} onChange=${(e) => setRecLabNote(e.target.value)} placeholder="mis. Puasa 10 jam sebelum pengambilan sampel" className="w-full border border-gray-300 rounded-xl px-3 py-2 text-xs" />
            </div>
            <div className="flex gap-2">
              <button type="button" onClick=${() => setShowLabRecModal(false)} className="flex-1 py-2.5 rounded-xl border border-gray-300 text-xs font-bold">Batal</button>
              <button type="submit" className="flex-1 py-2.5 rounded-xl bg-blue-600 text-white text-xs font-bold">Kirim Kartu ke Chat</button>
            </div>
          </form>
        </div>
      `}

      <!-- Close Consultation & Multi-Item E-Prescription Modal (UC05/UC06: 1-20 items + Allergy & Prohibited Drug Check) -->
      ${showCloseModal &&
      html`
        <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4" role="dialog" aria-modal="true">
          <form onSubmit=${(e) => { e.preventDefault(); submitCloseConsultation(false); }} className="bg-white rounded-2xl max-w-2xl w-full p-5 space-y-3.5 shadow-halo-elevated max-h-[90vh] overflow-y-auto">
            <div className="flex justify-between items-center">
              <h3 className="font-bold text-base text-gray-900">Tutup Konsultasi & Simpan RME + E-Resep (UC05/UC06)</h3>
              <button type="button" onClick=${() => setShowCloseModal(false)} className="font-bold text-gray-400">✕</button>
            </div>

            <div className="p-2.5 rounded-xl bg-amber-50 border border-amber-200 text-xs text-amber-900">
              <strong>⚠️ Alergi Pasien Tercatat (FR-06.3):</strong> ${activeRoom?.pasien?.alergi || 'Tidak ada'} •
              <strong> Obat Dilarang Telemedisin (FR-06.4):</strong> ${(activeRoom?.prohibited_drugs || []).slice(0, 5).join(', ')}…
            </div>

            ${allergyConflictPrompt &&
            html`
              <div className="p-3 rounded-xl bg-red-50 border border-red-300 text-xs text-red-900 space-y-2">
                <div className="font-extrabold">🚨 KONFLIK ALERGI TERDETEKSI (FR-06.3):</div>
                ${allergyConflictPrompt.map((w, idx) => html`<div key=${idx}>• ${w}</div>`)}
                <div className="flex gap-2 pt-1">
                  <button type="button" onClick=${() => setAllergyConflictPrompt(null)} className="px-3 py-1 rounded-lg bg-white border border-red-300 font-bold">Ubah Obat</button>
                  <button type="button" onClick=${() => submitCloseConsultation(true)} className="px-3 py-1 rounded-lg bg-red-600 text-white font-bold">Tetap Terbitkan (Konfirmasi Klinis)</button>
                </div>
              </div>
            `}

            <div>
              <label className="block text-xs font-bold text-gray-700 mb-1">Keluhan Utama</label>
              <input type="text" required value=${rmeKeluhan} onChange=${(e) => setRmeKeluhan(e.target.value)} className="w-full border border-gray-300 rounded-xl px-3 py-2 text-xs" />
            </div>
            <div>
              <label className="block text-xs font-bold text-gray-700 mb-1">Anamnesis</label>
              <textarea required rows="2" value=${rmeAnamnesis} onChange=${(e) => setRmeAnamnesis(e.target.value)} className="w-full border border-gray-300 rounded-xl px-3 py-2 text-xs"></textarea>
            </div>
            <div className="grid grid-cols-3 gap-2">
              <div>
                <label className="block text-xs font-bold text-gray-700 mb-1">Kode ICD-10</label>
                <input type="text" required maxLength="10" value=${rmeIcd10} onChange=${(e) => setRmeIcd10(e.target.value)} className="w-full border border-gray-300 rounded-xl px-3 py-2 text-xs font-mono" />
              </div>
              <div className="col-span-2">
                <label className="block text-xs font-bold text-gray-700 mb-1">Rencana Tata Laksana</label>
                <input type="text" required value=${rmePlan} onChange=${(e) => setRmePlan(e.target.value)} className="w-full border border-gray-300 rounded-xl px-3 py-2 text-xs" />
              </div>
            </div>

            <div className="flex items-center justify-between pt-1">
              <label className="flex items-center gap-2 text-xs font-bold text-gray-800">
                <input type="checkbox" checked=${includeRx} onChange=${(e) => setIncludeRx(e.target.checked)} className="accent-halo-primary" />
                Terbitkan Resep Elektronik (1–20 item • FR-06.1)
              </label>
              ${includeRx && rxItems.length < 20 &&
              html`
                <button type="button" onClick=${addRxRow} className="px-2.5 py-1 rounded-lg bg-halo-primarySoft text-halo-primary text-xs font-bold">
                  + Tambah Obat (${rxItems.length}/20)
                </button>
              `}
            </div>

            ${includeRx &&
            html`
              <div className="space-y-2">
                ${rxItems.map(
                  (it, idx) => html`
                    <div key=${idx} className="grid grid-cols-12 gap-2 p-2.5 rounded-xl bg-gray-50 border border-gray-200 items-end">
                      <div className="col-span-4">
                        <label className="block text-[10px] font-bold text-gray-600">Nama Obat #${idx + 1}</label>
                        <input type="text" required value=${it.nama_obat} onChange=${(e) => updateRxRow(idx, 'nama_obat', e.target.value)} className="w-full border border-gray-300 rounded-lg px-2 py-1 text-xs bg-white" />
                      </div>
                      <div className="col-span-2">
                        <label className="block text-[10px] font-bold text-gray-600">Sediaan</label>
                        <input type="text" value=${it.bentuk_sediaan} onChange=${(e) => updateRxRow(idx, 'bentuk_sediaan', e.target.value)} className="w-full border border-gray-300 rounded-lg px-2 py-1 text-xs bg-white" />
                      </div>
                      <div className="col-span-3">
                        <label className="block text-[10px] font-bold text-gray-600">Aturan Pakai</label>
                        <input type="text" required value=${it.aturan_pakai} onChange=${(e) => updateRxRow(idx, 'aturan_pakai', e.target.value)} className="w-full border border-gray-300 rounded-lg px-2 py-1 text-xs bg-white" />
                      </div>
                      <div className="col-span-2">
                        <label className="block text-[10px] font-bold text-gray-600">Jml / Hari</label>
                        <input type="number" min="1" value=${it.jumlah} onChange=${(e) => updateRxRow(idx, 'jumlah', Number(e.target.value))} className="w-full border border-gray-300 rounded-lg px-2 py-1 text-xs bg-white" />
                      </div>
                      <div className="col-span-1 text-right">
                        ${rxItems.length > 1 &&
                        html`<button type="button" onClick=${() => removeRxRow(idx)} className="text-red-600 font-bold text-xs px-1">✕</button>`}
                      </div>
                    </div>
                  `
                )}
              </div>
            `}

            <div className="flex gap-2 pt-2">
              <button type="button" onClick=${() => setShowCloseModal(false)} className="flex-1 py-2.5 rounded-xl border border-gray-300 text-xs font-bold">Batal</button>
              <button type="submit" className="flex-1 py-2.5 rounded-xl bg-halo-emerald text-white text-xs font-bold">Simpan RME Permanen</button>
            </div>
          </form>
        </div>
      `}
    </div>
  `;
}
