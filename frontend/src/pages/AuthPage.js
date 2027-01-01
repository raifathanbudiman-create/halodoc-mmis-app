import React, { useState } from 'https://esm.sh/react@18.3.1';
import { html } from '../utils/html.js';
import { api } from '../api/client.js';
import { useApp } from '../context/AppContext.js';
import { HalodocLogo } from '../components/Icons.js';

const DEMO_ROLES = [
  { role: 'Pasien Utama', email: 'rai.fathan@example.com', pass: 'Pasien123!', badge: 'Pasien', color: 'bg-pink-50 text-halo-primary border-pink-200' },
  { role: 'Pasien Demo #1', email: 'andi.demo@example.com', pass: 'Pasien123!', badge: 'Pasien', color: 'bg-pink-50 text-halo-primary border-pink-200' },
  { role: 'Dokter Umum (2FA)', email: 'nadia.demo@example.com', pass: 'Dokter123!', badge: 'Dokter', color: 'bg-blue-50 text-blue-800 border-blue-200' },
  { role: 'Mitra Apotek (2FA)', email: 'sehatfarma.demo@example.com', pass: 'Mitra123!', badge: 'Apotek', color: 'bg-purple-50 text-halo-plum border-purple-200' },
  { role: 'Mitra Lab (2FA)', email: 'diagnos.demo@example.com', pass: 'Mitra123!', badge: 'Lab', color: 'bg-emerald-50 text-halo-emerald border-emerald-200' },
  { role: 'Admin Operasional (2FA)', email: 'admin.ops@example.com', pass: 'Admin123!', badge: 'Admin BI', color: 'bg-gray-100 text-gray-900 border-gray-300' },
  { role: 'Admin Keamanan (2FA)', email: 'admin.sec@example.com', pass: 'Admin123!', badge: 'Keamanan', color: 'bg-amber-50 text-amber-900 border-amber-200' },
];

export function AuthPage() {
  const { handleAuthSuccess, showToast } = useApp();
  const [mode, setMode] = useState('login'); // login | register | reset
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [successMsg, setSuccessMsg] = useState('');
  const [showPass, setShowPass] = useState(false);

  // Sign In + 2FA OTP fields (FR-01.8 / SEC-05)
  const [identifier, setIdentifier] = useState('');
  const [password, setPassword] = useState('');
  const [twoFaRequired, setTwoFaRequired] = useState(false);
  const [twoFaOtp, setTwoFaOtp] = useState('');
  const [devOtpHint, setDevOtpHint] = useState('');

  // Forgot Password fields (FR-01.9)
  const [resetIdent, setResetIdent] = useState('');
  const [resetOtpSent, setResetOtpSent] = useState(false);
  const [resetOtp, setResetOtp] = useState('');
  const [resetNewPass, setResetNewPass] = useState('');
  const [resetDevOtp, setResetDevOtp] = useState('');

  // Register fields + OTP (FR-01.2) + Doctor STR/SIP upload (FR-01.5)
  const [regRole, setRegRole] = useState('pasien');
  const [nama, setNama] = useState('');
  const [email, setEmail] = useState('');
  const [phone, setPhone] = useState('');
  const [regOtp, setRegOtp] = useState('');
  const [regDevOtp, setRegDevOtp] = useState('');
  const [regPassword, setRegPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [dob, setDob] = useState('2002-05-14');
  const [gender, setGender] = useState('L');
  const [alergi, setAlergi] = useState('Tidak ada data alergi');
  const [spesialisasi, setSpesialisasi] = useState('Dokter Umum');
  const [nomorStr, setNomorStr] = useState('');
  const [nomorSip, setNomorSip] = useState('');
  const [tarif, setTarif] = useState(50000);
  const [strFile, setStrFile] = useState(null);
  const [sipFile, setSipFile] = useState(null);
  const [jenisMitra, setJenisMitra] = useState('apotek');
  const [namaMitra, setNamaMitra] = useState('');
  const [consent, setConsent] = useState(true);

  const handleLogin = async (e) => {
    e.preventDefault();
    setErrorMsg('');
    setSuccessMsg('');
    if (!identifier.trim() || password.length < 6) {
      setErrorMsg('Masukkan email/nomor ponsel dan kata sandi (minimal 6 karakter).');
      return;
    }
    setSubmitting(true);
    try {
      const payload = { identifier: identifier.trim(), password };
      if (twoFaRequired && twoFaOtp.trim()) {
        payload.otp_code = twoFaOtp.trim();
      }
      const res = await api.post('/api/auth/login', payload);
      if (res.requires_2fa) {
        setTwoFaRequired(true);
        setDevOtpHint(res.dev_otp || '');
        setSuccessMsg(res.message);
        return;
      }
      setTwoFaRequired(false);
      setTwoFaOtp('');
      setDevOtpHint('');
      await handleAuthSuccess(res.user, `Selamat datang kembali, ${res.user.nama}!`);
    } catch (err) {
      setErrorMsg(err.message || 'Gagal masuk. Periksa kembali kredensial Anda.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleRequestRegOtp = async () => {
    setErrorMsg('');
    if (!phone.trim() || phone.trim().length < 8) {
      setErrorMsg('Masukkan nomor ponsel valid terlebih dahulu sebelum meminta OTP.');
      return;
    }
    try {
      const res = await api.post('/api/auth/otp/request', { tujuan: phone.trim(), keperluan: 'register' });
      setRegDevOtp(res.dev_otp || '');
      setSuccessMsg(res.message);
    } catch (err) {
      setErrorMsg(err.message || 'Gagal mengirim OTP.');
    }
  };

  const handleRequestResetOtp = async () => {
    setErrorMsg('');
    setSuccessMsg('');
    if (!resetIdent.trim()) {
      setErrorMsg('Masukkan email atau nomor ponsel terdaftar.');
      return;
    }
    setSubmitting(true);
    try {
      const res = await api.post('/api/auth/otp/request', { tujuan: resetIdent.trim(), keperluan: 'reset_password' });
      setResetOtpSent(true);
      setResetDevOtp(res.dev_otp || '');
      setSuccessMsg(res.message);
    } catch (err) {
      setErrorMsg(err.message || 'Gagal meminta OTP reset sandi.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleResetPassword = async (e) => {
    e.preventDefault();
    setErrorMsg('');
    setSuccessMsg('');
    setSubmitting(true);
    try {
      const res = await api.post('/api/auth/reset-password', {
        identifier: resetIdent.trim(),
        kode_otp: resetOtp.trim(),
        new_password: resetNewPass,
      });
      setSuccessMsg(res.message);
      setResetOtpSent(false);
      setResetOtp('');
      setResetNewPass('');
      setResetDevOtp('');
      setMode('login');
    } catch (err) {
      setErrorMsg(err.message || 'Reset kata sandi gagal.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleRegister = async (e) => {
    e.preventDefault();
    setErrorMsg('');
    setSuccessMsg('');

    if (regPassword.length < 8) {
      setErrorMsg('Kata sandi minimal 8 karakter (kombinasi huruf dan angka).');
      return;
    }
    if (regPassword !== confirmPassword) {
      setErrorMsg('Konfirmasi kata sandi tidak cocok.');
      return;
    }
    if (!consent) {
      setErrorMsg('Anda wajib menyetujui Kebijakan Privasi & UU PDP No. 27/2022.');
      return;
    }

    setSubmitting(true);
    try {
      const payload = {
        peran: regRole,
        nama: nama.trim(),
        email: email.trim(),
        nomor_ponsel: phone.trim(),
        password: regPassword,
        persetujuan_pdp: consent,
      };
      if (regOtp.trim()) payload.otp_code = regOtp.trim();

      if (regRole === 'pasien') {
        payload.tanggal_lahir = dob;
        payload.jenis_kelamin = gender;
        payload.alergi = alergi;
      } else if (regRole === 'dokter') {
        payload.spesialisasi = spesialisasi;
        payload.nomor_str = nomorStr;
        payload.nomor_sip = nomorSip;
        payload.tarif = Number(tarif);
      } else if (regRole === 'mitra') {
        payload.jenis_mitra = jenisMitra;
        payload.nama_mitra = namaMitra;
      }

      const res = await api.post('/api/auth/register', payload);

      // FR-01.5: Upload STR & SIP files if Doctor attached them
      if (regRole === 'dokter' && res.user?.id_akun) {
        if (strFile) {
          const fd = new FormData();
          fd.append('jenis', 'STR');
          fd.append('id_dokter', res.user.id_akun);
          fd.append('file', strFile);
          await api.upload('/api/auth/doctor-documents', fd);
        }
        if (sipFile) {
          const fd = new FormData();
          fd.append('jenis', 'SIP');
          fd.append('id_dokter', res.user.id_akun);
          fd.append('file', sipFile);
          await api.upload('/api/auth/doctor-documents', fd);
        }
      }

      if (res.pending_verification) {
        setSuccessMsg(res.message);
        showToast('Pendaftaran dokter tersimpan (menunggu verifikasi Admin).');
        setMode('login');
      } else {
        await handleAuthSuccess(res.user, res.message);
      }
    } catch (err) {
      setErrorMsg(err.message || 'Pendaftaran gagal.');
    } finally {
      setSubmitting(false);
    }
  };

  const fillDemoAccount = (demo) => {
    setMode('login');
    setIdentifier(demo.email);
    setPassword(demo.pass);
    setTwoFaRequired(false);
    setTwoFaOtp('');
    setDevOtpHint('');
    setErrorMsg('');
    setSuccessMsg('');
  };

  return html`
    <div className="min-h-screen bg-gradient-to-br from-[#FFF5F8] via-[#F8F9FA] to-[#F0F9FA] flex flex-col justify-between">
      <header className="bg-white/90 backdrop-blur border-b border-gray-200/70">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between">
          <${HalodocLogo} />
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-halo-tintMint border border-teal-200 text-xs font-semibold text-teal-800">
            <span className="w-2 h-2 rounded-full bg-emerald-500"></span>
            Dibina oleh Kemenkes RI • UU PDP No. 27/2022
          </div>
        </div>
      </header>

      <main className="max-w-6xl w-full mx-auto px-4 sm:px-6 py-8 sm:py-12 grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
        <section className="lg:col-span-5 space-y-6">
          <div className="bg-white rounded-3xl p-6 sm:p-8 border border-pink-100 shadow-halo-card space-y-4">
            <span className="inline-block px-3 py-1 rounded-full bg-halo-primarySoft text-halo-primary text-xs font-extrabold">
              Halodoc MMIS Full-Stack
            </span>
            <h1 className="text-2xl sm:text-3xl font-extrabold text-gray-900 leading-tight">
              Satu Akses Aman untuk Telemedisin, Farmasi, Lab & Rekam Medis
            </h1>
            <p className="text-sm text-gray-600 leading-relaxed">
              Dilengkapi verifikasi <strong>OTP 6 digit (5 menit)</strong>, wajib <strong>2FA</strong> untuk Dokter/Mitra/Admin (FR-01.8), pemblokiran brute-force (SEC-06), dan sesi inaktivitas 30 menit (FR-01.7).
            </p>
            <div className="grid grid-cols-2 gap-3 pt-2 text-xs">
              <div className="p-3 rounded-2xl bg-[#FDF0F3] border border-pink-100">
                <div className="font-extrabold text-halo-primary">24 Jam Siaga</div>
                <div className="text-gray-600 mt-0.5">Chat & Video Call dokter terverifikasi</div>
              </div>
              <div className="p-3 rounded-2xl bg-[#E8EEF9] border border-blue-100">
                <div className="font-extrabold text-[#1E3A8A]">RME Permanen</div>
                <div className="text-gray-600 mt-0.5">Standar ICD-10 & Permenkes 24/2022</div>
              </div>
            </div>
          </div>

          <div className="bg-white rounded-3xl p-5 border border-gray-200 shadow-halo-card space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="font-bold text-sm text-gray-900">🔑 Akun Pengujian Database MMIS</h2>
              <span className="text-[11px] text-gray-400">Klik untuk isi form</span>
            </div>
            <p className="text-xs text-gray-500">
              Dokter, Mitra, dan Admin menerapkan <strong>2FA OTP</strong> (kode OTP demo tampil otomatis untuk pengujian cepat).
            </p>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              ${DEMO_ROLES.map(
                (d) => html`
                  <button
                    key=${d.email}
                    type="button"
                    onClick=${() => fillDemoAccount(d)}
                    className="text-left p-2.5 rounded-xl border border-gray-200 hover:border-halo-primary hover:bg-halo-primarySoft/40 transition-all"
                  >
                    <div className="flex items-center justify-between gap-1">
                      <span className="font-bold text-xs text-gray-900 truncate">${d.role}</span>
                      <span className=${`px-2 py-0.5 rounded-full text-[10px] font-bold border ${d.color}`}>${d.badge}</span>
                    </div>
                    <div className="text-[11px] font-mono text-gray-500 truncate mt-0.5">${d.email}</div>
                  </button>
                `
              )}
            </div>
          </div>
        </section>

        <section className="lg:col-span-7 bg-white rounded-3xl p-6 sm:p-8 border border-gray-200/90 shadow-halo-elevated space-y-6">
          <div className="grid grid-cols-3 bg-gray-100 p-1 rounded-2xl">
            ${[
              { id: 'login', label: 'Masuk (Sign In)' },
              { id: 'register', label: 'Daftar Akun' },
              { id: 'reset', label: 'Lupa Sandi' },
            ].map(
              (m) => html`
                <button
                  key=${m.id}
                  type="button"
                  onClick=${() => {
                    setMode(m.id);
                    setErrorMsg('');
                    setSuccessMsg('');
                    setTwoFaRequired(false);
                  }}
                  className=${`py-2.5 rounded-xl text-xs sm:text-sm font-bold transition-all ${
                    mode === m.id ? 'bg-white text-halo-primary shadow-sm' : 'text-gray-600 hover:text-gray-900'
                  }`}
                >
                  ${m.label}
                </button>
              `
            )}
          </div>

          ${errorMsg &&
          html`
            <div className="p-3.5 rounded-xl bg-red-50 border border-red-200 text-red-800 text-xs font-semibold" role="alert">
              ⚠️ ${errorMsg}
            </div>
          `}

          ${successMsg &&
          html`
            <div className="p-3.5 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs font-semibold" role="status">
              ✓ ${successMsg}
            </div>
          `}

          ${mode === 'login' &&
          html`
            <form onSubmit=${handleLogin} className="space-y-4">
              <div>
                <label htmlFor="login-identifier" className="block text-xs font-bold text-gray-700 mb-1.5">Email atau Nomor Ponsel</label>
                <input
                  id="login-identifier"
                  type="text"
                  required
                  value=${identifier}
                  onChange=${(e) => { setIdentifier(e.target.value); setTwoFaRequired(false); }}
                  placeholder="contoh: rai.fathan@example.com atau +62812..."
                  className="w-full px-4 py-3 rounded-xl border border-gray-300 text-sm focus:outline-none focus:ring-2 focus:ring-halo-primary"
                />
              </div>

              <div>
                <label htmlFor="login-password" className="block text-xs font-bold text-gray-700 mb-1.5">Kata Sandi</label>
                <div className="relative">
                  <input
                    id="login-password"
                    type=${showPass ? 'text' : 'password'}
                    required
                    value=${password}
                    onChange=${(e) => setPassword(e.target.value)}
                    placeholder="Masukkan kata sandi Anda"
                    className="w-full px-4 py-3 pr-16 rounded-xl border border-gray-300 text-sm focus:outline-none focus:ring-2 focus:ring-halo-primary"
                  />
                  <button
                    type="button"
                    onClick=${() => setShowPass((v) => !v)}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-xs font-bold text-gray-500 hover:text-halo-primary"
                  >
                    ${showPass ? 'Tutup' : 'Lihat'}
                  </button>
                </div>
              </div>

              ${twoFaRequired &&
              html`
                <div className="p-4 rounded-2xl bg-amber-50 border border-amber-200 space-y-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-extrabold text-amber-900">🔐 Verifikasi 2FA Wajib (FR-01.8 / SEC-05)</span>
                    ${devOtpHint &&
                    html`
                      <button
                        type="button"
                        onClick=${() => setTwoFaOtp(devOtpHint)}
                        className="px-2.5 py-1 rounded-lg bg-amber-200 hover:bg-amber-300 text-amber-950 text-[11px] font-mono font-bold"
                      >
                        Kode Demo: ${devOtpHint} (Klik Isi)
                      </button>
                    `}
                  </div>
                  <input
                    type="text"
                    required
                    maxLength="6"
                    value=${twoFaOtp}
                    onChange=${(e) => setTwoFaOtp(e.target.value)}
                    placeholder="Masukkan 6 digit kode OTP 2FA"
                    className="w-full px-4 py-2.5 rounded-xl border border-amber-300 bg-white text-sm font-mono tracking-widest focus:outline-none focus:ring-2 focus:ring-halo-primary"
                  />
                </div>
              `}

              <button
                type="submit"
                disabled=${submitting}
                className="w-full py-3.5 rounded-xl bg-halo-primary hover:bg-halo-primaryHover disabled:opacity-60 text-white font-extrabold text-sm shadow-sm transition-colors"
              >
                ${submitting ? 'Memverifikasi...' : twoFaRequired ? 'Verifikasi 2FA & Masuk' : 'Masuk ke Halodoc MMIS'}
              </button>

              <div className="flex items-center justify-between text-xs text-gray-500 pt-1">
                <button type="button" onClick=${() => setMode('reset')} className="font-bold text-gray-600 hover:text-halo-primary hover:underline">
                  Lupa Kata Sandi? (Reset via OTP)
                </button>
                <button type="button" onClick=${() => setMode('register')} className="font-bold text-halo-primary hover:underline">
                  Daftar Akun Baru →
                </button>
              </div>
            </form>
          `}

          ${mode === 'reset' &&
          html`
            <form onSubmit=${handleResetPassword} className="space-y-4">
              <p className="text-xs text-gray-600">
                Atur ulang kata sandi Anda secara aman menggunakan verifikasi <strong>OTP 6 digit</strong> (FR-01.9).
              </p>
              <div className="flex gap-2">
                <input
                  type="text"
                  required
                  value=${resetIdent}
                  onChange=${(e) => setResetIdent(e.target.value)}
                  placeholder="Email atau nomor ponsel terdaftar"
                  className="flex-1 px-4 py-2.5 rounded-xl border border-gray-300 text-sm"
                />
                <button
                  type="button"
                  disabled=${submitting}
                  onClick=${handleRequestResetOtp}
                  className="px-4 py-2.5 rounded-xl bg-gray-900 hover:bg-gray-800 text-white text-xs font-bold shrink-0"
                >
                  Kirim OTP
                </button>
              </div>

              ${resetOtpSent &&
              html`
                <div className="space-y-3 p-4 rounded-2xl bg-gray-50 border border-gray-200">
                  ${resetDevOtp &&
                  html`
                    <div className="flex items-center justify-between text-xs bg-amber-50 border border-amber-200 px-3 py-2 rounded-xl text-amber-900">
                      <span>SMS OTP Demo: <strong className="font-mono">${resetDevOtp}</strong></span>
                      <button type="button" onClick=${() => setResetOtp(resetDevOtp)} className="font-bold underline">Isi Otomatis</button>
                    </div>
                  `}
                  <div>
                    <label className="block text-xs font-bold text-gray-700 mb-1">Kode OTP 6 Digit</label>
                    <input type="text" required maxLength="6" value=${resetOtp} onChange=${(e) => setResetOtp(e.target.value)} className="w-full px-3.5 py-2 rounded-xl border border-gray-300 bg-white text-sm font-mono tracking-widest" />
                  </div>
                  <div>
                    <label className="block text-xs font-bold text-gray-700 mb-1">Kata Sandi Baru (min. 8 karakter, huruf & angka)</label>
                    <input type="password" required minLength="8" value=${resetNewPass} onChange=${(e) => setResetNewPass(e.target.value)} className="w-full px-3.5 py-2 rounded-xl border border-gray-300 bg-white text-sm" />
                  </div>
                  <button type="submit" disabled=${submitting} className="w-full py-3 rounded-xl bg-halo-primary text-white font-bold text-sm">
                    ${submitting ? 'Memproses...' : 'Simpan Kata Sandi Baru'}
                  </button>
                </div>
              `}
            </form>
          `}

          ${mode === 'register' &&
          html`
            <form onSubmit=${handleRegister} className="space-y-4">
              <div>
                <label className="block text-xs font-bold text-gray-700 mb-1.5">Daftar Sebagai</label>
                <div className="grid grid-cols-3 gap-2">
                  ${[
                    { id: 'pasien', label: '👤 Pasien' },
                    { id: 'dokter', label: '🩺 Dokter' },
                    { id: 'mitra', label: '💊 Mitra' },
                  ].map(
                    (r) => html`
                      <button
                        key=${r.id}
                        type="button"
                        onClick=${() => setRegRole(r.id)}
                        className=${`py-2.5 rounded-xl border text-xs font-bold transition-colors ${
                          regRole === r.id ? 'border-halo-primary bg-halo-primarySoft text-halo-primary' : 'border-gray-200 text-gray-700 hover:bg-gray-50'
                        }`}
                      >
                        ${r.label}
                      </button>
                    `
                  )}
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-bold text-gray-700 mb-1">Nama Lengkap</label>
                  <input type="text" required value=${nama} onChange=${(e) => setNama(e.target.value)} placeholder="Nama sesuai KTP / STR" className="w-full px-3.5 py-2.5 rounded-xl border border-gray-300 text-sm" />
                </div>
                <div>
                  <label className="block text-xs font-bold text-gray-700 mb-1">Nomor Ponsel</label>
                  <div className="flex gap-1.5">
                    <input type="text" required value=${phone} onChange=${(e) => setPhone(e.target.value)} placeholder="+628123456789" className="flex-1 min-w-0 px-3 py-2.5 rounded-xl border border-gray-300 text-sm" />
                    <button type="button" onClick=${handleRequestRegOtp} className="px-2.5 py-2 rounded-xl bg-gray-900 text-white text-[11px] font-bold shrink-0">Kirim OTP</button>
                  </div>
                </div>
              </div>

              ${regDevOtp &&
              html`
                <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 flex flex-wrap items-center justify-between gap-2 text-xs">
                  <span>Verifikasi OTP Ponsel (FR-01.2) — Demo OTP: <strong className="font-mono">${regDevOtp}</strong></span>
                  <div className="flex items-center gap-2">
                    <input type="text" maxLength="6" value=${regOtp} onChange=${(e) => setRegOtp(e.target.value)} placeholder="6 digit OTP" className="w-28 px-2.5 py-1 rounded-lg border border-amber-300 bg-white font-mono text-xs" />
                    <button type="button" onClick=${() => setRegOtp(regDevOtp)} className="px-2 py-1 rounded-lg bg-amber-200 font-bold text-[11px]">Isi</button>
                  </div>
                </div>
              `}

              <div>
                <label className="block text-xs font-bold text-gray-700 mb-1">Email</label>
                <input type="email" required value=${email} onChange=${(e) => setEmail(e.target.value)} placeholder="nama@email.com" className="w-full px-3.5 py-2.5 rounded-xl border border-gray-300 text-sm" />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-bold text-gray-700 mb-1">Kata Sandi (min. 8, huruf & angka)</label>
                  <input type="password" required minLength="8" value=${regPassword} onChange=${(e) => setRegPassword(e.target.value)} className="w-full px-3.5 py-2.5 rounded-xl border border-gray-300 text-sm" />
                </div>
                <div>
                  <label className="block text-xs font-bold text-gray-700 mb-1">Konfirmasi Kata Sandi</label>
                  <input type="password" required minLength="8" value=${confirmPassword} onChange=${(e) => setConfirmPassword(e.target.value)} className="w-full px-3.5 py-2.5 rounded-xl border border-gray-300 text-sm" />
                </div>
              </div>

              ${regRole === 'pasien' &&
              html`
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 p-3.5 rounded-2xl bg-gray-50 border border-gray-200">
                  <div>
                    <label className="block text-xs font-bold text-gray-700 mb-1">Tanggal Lahir</label>
                    <input type="date" required value=${dob} onChange=${(e) => setDob(e.target.value)} className="w-full px-3 py-2 rounded-xl border border-gray-300 text-xs bg-white" />
                  </div>
                  <div>
                    <label className="block text-xs font-bold text-gray-700 mb-1">Jenis Kelamin</label>
                    <select value=${gender} onChange=${(e) => setGender(e.target.value)} className="w-full px-3 py-2 rounded-xl border border-gray-300 text-xs bg-white">
                      <option value="L">Laki-laki</option>
                      <option value="P">Perempuan</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs font-bold text-gray-700 mb-1">Riwayat Alergi</label>
                    <input type="text" value=${alergi} onChange=${(e) => setAlergi(e.target.value)} className="w-full px-3 py-2 rounded-xl border border-gray-300 text-xs bg-white" />
                  </div>
                </div>
              `}

              ${regRole === 'dokter' &&
              html`
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 p-3.5 rounded-2xl bg-blue-50/60 border border-blue-200">
                  <div>
                    <label className="block text-xs font-bold text-gray-700 mb-1">Spesialisasi</label>
                    <input type="text" required value=${spesialisasi} onChange=${(e) => setSpesialisasi(e.target.value)} className="w-full px-3 py-2 rounded-xl border border-gray-300 text-xs bg-white" />
                  </div>
                  <div>
                    <label className="block text-xs font-bold text-gray-700 mb-1">Tarif Konsultasi (Rp)</label>
                    <input type="number" min="0" value=${tarif} onChange=${(e) => setTarif(e.target.value)} className="w-full px-3 py-2 rounded-xl border border-gray-300 text-xs bg-white" />
                  </div>
                  <div>
                    <label className="block text-xs font-bold text-gray-700 mb-1">Nomor STR</label>
                    <input type="text" required value=${nomorStr} onChange=${(e) => setNomorStr(e.target.value)} placeholder="STR-3121..." className="w-full px-3 py-2 rounded-xl border border-gray-300 text-xs bg-white" />
                  </div>
                  <div>
                    <label className="block text-xs font-bold text-gray-700 mb-1">Nomor SIP</label>
                    <input type="text" required value=${nomorSip} onChange=${(e) => setNomorSip(e.target.value)} placeholder="SIP-..." className="w-full px-3 py-2 rounded-xl border border-gray-300 text-xs bg-white" />
                  </div>
                  <div>
                    <label className="block text-[11px] font-bold text-gray-700 mb-1">Berkas STR (PDF/JPG/PNG ≤ 10 MB)</label>
                    <input type="file" accept="application/pdf,image/jpeg,image/png" onChange=${(e) => setStrFile(e.target.files?.[0] || null)} className="w-full text-[11px] bg-white rounded-lg p-1 border border-gray-300" />
                  </div>
                  <div>
                    <label className="block text-[11px] font-bold text-gray-700 mb-1">Berkas SIP (PDF/JPG/PNG ≤ 10 MB)</label>
                    <input type="file" accept="application/pdf,image/jpeg,image/png" onChange=${(e) => setSipFile(e.target.files?.[0] || null)} className="w-full text-[11px] bg-white rounded-lg p-1 border border-gray-300" />
                  </div>
                  <p className="sm:col-span-2 text-[11px] text-blue-800">
                    ℹ️ Berkas STR/SIP akan ditinjau oleh Admin Operasional sebelum akun dokter diaktifkan (UC13 / FR-01.5).
                  </p>
                </div>
              `}

              ${regRole === 'mitra' &&
              html`
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 p-3.5 rounded-2xl bg-purple-50/60 border border-purple-200">
                  <div>
                    <label className="block text-xs font-bold text-gray-700 mb-1">Jenis Mitra</label>
                    <select value=${jenisMitra} onChange=${(e) => setJenisMitra(e.target.value)} className="w-full px-3 py-2 rounded-xl border border-gray-300 text-xs bg-white">
                      <option value="apotek">Apotek</option>
                      <option value="laboratorium">Laboratorium Klinik</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs font-bold text-gray-700 mb-1">Nama Mitra Resmi</label>
                    <input type="text" required value=${namaMitra} onChange=${(e) => setNamaMitra(e.target.value)} placeholder="Apotek / Lab ..." className="w-full px-3 py-2 rounded-xl border border-gray-300 text-xs bg-white" />
                  </div>
                </div>
              `}

              <label className="flex items-start gap-2.5 text-xs text-gray-600 cursor-pointer">
                <input type="checkbox" checked=${consent} onChange=${(e) => setConsent(e.target.checked)} className="accent-halo-primary mt-0.5 w-4 h-4" />
                <span>
                  Saya menyetujui <strong>Kebijakan Privasi & Pemrosesan Data Kesehatan (UU PDP No. 27/2022 versi v1.2)</strong>. Persetujuan akan dicatat secara permanen di database.
                </span>
              </label>

              <button
                type="submit"
                disabled=${submitting}
                className="w-full py-3.5 rounded-xl bg-halo-primary hover:bg-halo-primaryHover disabled:opacity-60 text-white font-extrabold text-sm shadow-sm transition-colors"
              >
                ${submitting ? 'Mendaftarkan...' : 'Buat Akun Halodoc MMIS'}
              </button>
            </form>
          `}
        </section>
      </main>

      <footer className="py-4 text-center text-xs text-gray-500">
        © 2026 Halodoc MMIS Full-Stack — OTP 6 Digit • 2FA Staf • Sesi 30 Menit • Proteksi SQL Injection • RBAC
      </footer>
    </div>
  `;
}
