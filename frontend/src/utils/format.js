const EMERGENCY_KEYWORDS = [
  'nyeri dada',
  'sesak napas berat',
  'pingsan',
  'tidak sadar',
  'kejang',
  'pendarahan hebat',
  'bunuh diri',
];

export function formatRupiah(num) {
  return 'Rp' + Number(num || 0).toLocaleString('id-ID');
}

export function checkEmergencyText(text) {
  const lower = (text || '').toLowerCase();
  return EMERGENCY_KEYWORDS.some((kw) => lower.includes(kw));
}

export function statusBadgeClass(status) {
  const s = (status || '').toLowerCase();
  if (['selesai', 'berhasil', 'disetujui', 'terbit', 'hasil_terbit', 'aktif'].includes(s)) {
    return 'bg-emerald-50 text-emerald-700';
  }
  if (['dibatalkan', 'ditolak', 'gagal', 'kedaluwarsa', 'dikembalikan', 'ditangguhkan'].includes(s)) {
    return 'bg-red-50 text-red-700';
  }
  if (['berlangsung', 'dikirim', 'diteruskan', 'sampel_diambil'].includes(s)) {
    return 'bg-blue-50 text-blue-700';
  }
  return 'bg-amber-50 text-amber-800';
}
