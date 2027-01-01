import React, { useState } from 'https://esm.sh/react@18.3.1';
import { html } from '../utils/html.js';
import { useApp } from '../context/AppContext.js';
import { HalodocLogo, PinIcon, CartIcon, BellIcon } from './Icons.js';

export function Navbar() {
  const {
    user,
    logout,
    activePage,
    navigate,
    addresses,
    activeAddress,
    setActiveAddressId,
    cart,
    setIsCartOpen,
    notifications,
    unreadNotifCount,
    setUnreadNotifCount,
  } = useApp();

  const [showNotif, setShowNotif] = useState(false);
  const [showUserMenu, setShowUserMenu] = useState(false);

  const cartCount = cart.reduce((sum, i) => sum + i.qty, 0);
  const isPasien = user.peran === 'pasien';

  const navItems = isPasien
    ? [
        { id: 'home', label: 'Beranda' },
        { id: 'predictions', label: '✨ Prediksi AI' },
        { id: 'doctors', label: 'Chat Dokter' },
        { id: 'pharmacy', label: 'Toko Kesehatan' },
        { id: 'homecare', label: 'Homecare & Janji' },
        { id: 'articles', label: 'Artikel' },
        { id: 'dashboard', label: 'Profil & Analitik' },
      ]
    : [
        { id: 'portal', label: user.peran === 'admin' ? 'Konsol Admin & BI' : user.peran === 'dokter' ? 'Dasbor Dokter' : 'Portal Mitra' },
        { id: 'predictions', label: '✨ Prediksi AI' },
        { id: 'articles', label: 'Artikel' },
        { id: 'dashboard', label: 'Profil & Analitik' },
        ...(user.peran === 'dokter' ? [{ id: 'doctors', label: 'Ruang Konsultasi' }] : []),
      ];

  const roleLabel =
    user.peran === 'admin'
      ? `Admin ${user.admin?.peran_admin || ''}`
      : user.peran === 'dokter'
      ? 'Dokter'
      : user.peran === 'mitra'
      ? `Mitra ${user.mitra?.jenis || ''}`
      : 'Pasien';

  return html`
    <header className="sticky top-0 z-40 bg-white border-b border-gray-200/80 shadow-sm">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-3">
        <!-- Left: Logo + Nav -->
        <div className="flex items-center gap-6">
          <button
            onClick=${() => navigate(isPasien ? 'home' : 'portal')}
            className="focus:outline-none focus-visible:ring-2 focus-visible:ring-halo-primary rounded-lg"
            aria-label="Halodoc Beranda"
          >
            <${HalodocLogo} />
          </button>

          <nav className="hidden lg:flex items-center gap-1" aria-label="Navigasi Utama">
            ${navItems.map(
              (item) => html`
                <button
                  key=${item.id}
                  onClick=${() => navigate(item.id)}
                  className=${`px-3 py-2 rounded-lg text-sm font-semibold transition-colors ${
                    activePage === item.id
                      ? 'bg-halo-primarySoft text-halo-primary'
                      : 'text-gray-600 hover:text-gray-900 hover:bg-gray-100'
                  }`}
                >
                  ${item.label}
                </button>
              `
            )}
          </nav>
        </div>

        <!-- Right: Location (Pasien), Notifications, Cart (Pasien), Account Menu -->
        <div className="flex items-center gap-2 sm:gap-3">
          ${isPasien &&
          addresses.length > 0 &&
          html`
            <div className="hidden md:flex items-center gap-1.5 bg-gray-50 border border-gray-200 rounded-full px-3 py-1.5 text-xs">
              <${PinIcon} className="w-4 h-4 text-halo-primary shrink-0" />
              <select
                aria-label="Pilih alamat pengiriman"
                value=${activeAddress ? activeAddress.id_alamat : ''}
                onChange=${(e) => setActiveAddressId(Number(e.target.value))}
                className="bg-transparent font-medium text-gray-700 focus:outline-none max-w-[150px] truncate cursor-pointer"
              >
                ${addresses.map(
                  (addr) => html`<option key=${addr.id_alamat} value=${addr.id_alamat}>${addr.label} • ${addr.alamat_lengkap.slice(0, 18)}...</option>`
                )}
              </select>
            </div>
          `}

          <!-- Notification Bell -->
          <div className="relative">
            <button
              onClick=${() => {
                setShowNotif((v) => !v);
                setShowUserMenu(false);
                setUnreadNotifCount(0);
              }}
              className="relative p-2 rounded-full hover:bg-gray-100 text-gray-700 transition-colors"
              aria-label="Notifikasi"
            >
              <${BellIcon} className="w-5 h-5" />
              ${unreadNotifCount > 0 &&
              html`<span className="absolute top-1 right-1 w-2.5 h-2.5 bg-halo-primary rounded-full ring-2 ring-white"></span>`}
            </button>

            ${showNotif &&
            html`
              <div className="absolute right-0 mt-2 w-80 bg-white rounded-2xl shadow-halo-elevated border border-gray-100 p-3 z-50">
                <div className="flex items-center justify-between pb-2 mb-2 border-b border-gray-100">
                  <span className="font-bold text-sm text-gray-900">Notifikasi (Privasi Terjaga)</span>
                  <button onClick=${() => setShowNotif(false)} className="text-xs text-gray-500 hover:text-gray-800">Tutup</button>
                </div>
                <div className="space-y-2 max-h-64 overflow-y-auto">
                  ${notifications.length === 0
                    ? html`<p className="text-xs text-gray-400 text-center py-4">Belum ada notifikasi.</p>`
                    : notifications.map(
                        (n) => html`
                          <div key=${n.id_notifikasi} className="p-2.5 rounded-xl bg-gray-50 hover:bg-gray-100 transition-colors">
                            <div className="flex justify-between items-center">
                              <span className="text-xs font-bold uppercase text-halo-primary">${n.jenis}</span>
                              <span className="text-[11px] text-gray-400">${n.waktu}</span>
                            </div>
                            <p className="text-xs text-gray-600 mt-0.5">${n.isi_singkat}</p>
                          </div>
                        `
                      )}
                </div>
              </div>
            `}
          </div>

          ${isPasien &&
          html`
            <button
              onClick=${() => setIsCartOpen(true)}
              className="relative p-2 rounded-full hover:bg-gray-100 text-gray-700 transition-colors"
              aria-label="Keranjang Belanja"
            >
              <${CartIcon} className="w-5 h-5" />
              ${cartCount > 0 &&
              html`<span className="absolute -top-0.5 -right-0.5 min-w-[18px] h-[18px] px-1 bg-halo-primary text-white text-[11px] font-bold rounded-full flex items-center justify-center">
                ${cartCount}
              </span>`}
            </button>
          `}

          <!-- User Account Menu -->
          <div className="relative">
            <button
              onClick=${() => {
                setShowUserMenu((v) => !v);
                setShowNotif(false);
              }}
              className="flex items-center gap-2 pl-1.5 pr-3 py-1 rounded-full border border-gray-200 hover:border-halo-primary/40 bg-white transition-colors"
            >
              <div className="w-7 h-7 rounded-full bg-halo-tintBlue text-[#1E3A8A] font-bold text-xs flex items-center justify-center">
                ${user.nama.charAt(0).toUpperCase()}
              </div>
              <div className="hidden sm:block text-left">
                <div className="text-xs font-bold text-gray-800 max-w-[120px] truncate leading-tight">${user.nama}</div>
                <div className="text-[10px] font-semibold text-halo-primary leading-tight">${roleLabel}</div>
              </div>
              <svg className="w-3.5 h-3.5 text-gray-500" viewBox="0 0 20 20" fill="currentColor">
                <path fillRule="evenodd" d="M5.23 7.21a.75.75 0 011.06.02L10 11.168l3.71-3.938a.75.75 0 111.08 1.04l-4.25 4.5a.75.75 0 01-1.08 0l-4.25-4.5a.75.75 0 01.02-1.06z" clipRule="evenodd" />
              </svg>
            </button>

            ${showUserMenu &&
            html`
              <div className="absolute right-0 mt-2 w-64 bg-white rounded-2xl shadow-halo-elevated border border-gray-100 p-2 z-50 space-y-1">
                <div className="px-3 py-2 border-b border-gray-100">
                  <div className="font-bold text-xs text-gray-900 truncate">${user.nama}</div>
                  <div className="text-[11px] text-gray-500 truncate">${user.email}</div>
                  <span className="inline-block mt-1 px-2 py-0.5 rounded-full bg-halo-primarySoft text-halo-primary text-[10px] font-bold">
                    ${roleLabel}
                  </span>
                </div>

                <button
                  onClick=${() => {
                    navigate('dashboard');
                    setShowUserMenu(false);
                  }}
                  className="w-full text-left px-3 py-2 rounded-xl text-xs font-semibold text-gray-700 hover:bg-gray-50"
                >
                  📊 Profil & Visualisasi Data
                </button>
                ${!isPasien &&
                html`
                  <button
                    onClick=${() => {
                      navigate('portal');
                      setShowUserMenu(false);
                    }}
                    className="w-full text-left px-3 py-2 rounded-xl text-xs font-semibold text-gray-700 hover:bg-gray-50"
                  >
                    🛡️ Buka Portal ${roleLabel}
                  </button>
                `}

                <button
                  onClick=${() => {
                    setShowUserMenu(false);
                    logout();
                  }}
                  className="w-full text-left px-3 py-2 rounded-xl text-xs font-bold text-red-600 hover:bg-red-50"
                >
                  🚪 Keluar (Logout)
                </button>
              </div>
            `}
          </div>
        </div>
      </div>

      <!-- Mobile Bottom Navigation Bar -->
      <nav
        className="lg:hidden fixed bottom-0 left-0 right-0 z-40 bg-white border-t border-gray-200 px-2 py-1.5 flex items-center justify-around shadow-[0_-2px_10px_rgba(0,0,0,0.05)]"
        aria-label="Navigasi Mobile"
      >
        ${(isPasien
          ? [
              { id: 'home', label: 'Beranda' },
              { id: 'predictions', label: 'Prediksi' },
              { id: 'doctors', label: 'Dokter' },
              { id: 'pharmacy', label: 'Toko' },
              { id: 'dashboard', label: 'Profil' },
            ]
          : [
              { id: 'portal', label: 'Portal' },
              { id: 'predictions', label: 'Prediksi' },
              { id: 'articles', label: 'Artikel' },
              { id: 'dashboard', label: 'Profil' },
            ]
        ).map(
          (tab) => html`
            <button
              key=${tab.id}
              onClick=${() => navigate(tab.id)}
              className=${`flex flex-col items-center px-2 py-1 rounded-lg text-[11px] font-semibold ${
                activePage === tab.id ? 'text-halo-primary' : 'text-gray-500'
              }`}
            >
              <span className=${`w-1.5 h-1.5 rounded-full mb-1 ${activePage === tab.id ? 'bg-halo-primary' : 'bg-transparent'}`}></span>
              ${tab.label}
            </button>
          `
        )}
      </nav>
    </header>
  `;
}
