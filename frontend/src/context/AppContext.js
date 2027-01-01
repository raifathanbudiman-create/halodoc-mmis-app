import React, { createContext, useContext, useState, useEffect, useCallback } from 'https://esm.sh/react@18.3.1';
import { html } from '../utils/html.js';
import { api } from '../api/client.js';

const AppContext = createContext(null);

export function AppProvider({ children }) {
  const [user, setUser] = useState(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [activePage, setActivePage] = useState('home');
  const [globalSearch, setGlobalSearch] = useState('');

  // Persisted DB-backed global collections
  const [addresses, setAddresses] = useState([]);
  const [activeAddressId, setActiveAddressId] = useState(null);
  const [notifications, setNotifications] = useState([]);
  const [unreadNotifCount, setUnreadNotifCount] = useState(0);

  // Cart & Checkout
  const [cart, setCart] = useState([]);
  const [isCartOpen, setIsCartOpen] = useState(false);
  const [pendingPayment, setPendingPayment] = useState(null);
  const [paymentSubmitting, setPaymentSubmitting] = useState(false);

  // Active Consultation ID to open immediately in DoctorsPage
  const [activeConsultationId, setActiveConsultationId] = useState(null);

  // Toast feedback
  const [toast, setToast] = useState(null);
  const showToast = useCallback((message, type = 'success') => {
    const id = Date.now();
    setToast({ message, type, id });
    setTimeout(() => {
      setToast((prev) => (prev && prev.id === id ? null : prev));
    }, 3500);
  }, []);

  const refreshUserMeta = useCallback(async (currentUser) => {
    if (!currentUser) return;
    try {
      const [notifRes, addrRes] = await Promise.all([
        api.get('/api/notifications'),
        currentUser.peran === 'pasien' ? api.get('/api/addresses') : Promise.resolve({ addresses: [] }),
      ]);
      const notifs = notifRes.notifications || [];
      setNotifications(notifs);
      setUnreadNotifCount(notifs.length > 0 ? Math.min(notifs.length, 3) : 0);

      const addrs = addrRes.addresses || [];
      setAddresses(addrs);
      if (addrs.length > 0) {
        setActiveAddressId((prev) => (addrs.some((a) => a.id_alamat === prev) ? prev : addrs[0].id_alamat));
      }
    } catch {
      // Ignore secondary refresh errors
    }
  }, []);

  const refreshProfile = useCallback(async () => {
    try {
      const res = await api.get('/api/auth/me');
      setUser(res.user);
      await refreshUserMeta(res.user);
      return res.user;
    } catch {
      setUser(null);
      return null;
    }
  }, [refreshUserMeta]);

  // Check active session cookie on initial load
  useEffect(() => {
    (async () => {
      setAuthLoading(true);
      try {
        const res = await api.get('/api/auth/me');
        setUser(res.user);
        setActivePage(res.user.default_page || 'home');
        await refreshUserMeta(res.user);
      } catch {
        setUser(null);
      } finally {
        setAuthLoading(false);
      }
    })();
  }, [refreshUserMeta]);

  const navigate = useCallback((page, searchTerm = undefined) => {
    // RBAC route guard on client side (backend enforces too)
    if (page === 'portal' && user && user.peran === 'pasien') {
      showToast('Halaman Portal MMIS khusus untuk Dokter, Mitra, atau Admin.', 'error');
      return;
    }
    setActivePage(page);
    if (searchTerm !== undefined) {
      setGlobalSearch(searchTerm);
    }
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }, [user, showToast]);

  const handleAuthSuccess = useCallback(async (loggedInUser, message) => {
    setUser(loggedInUser);
    setActivePage(loggedInUser.default_page || 'home');
    setCart([]);
    setActiveConsultationId(null);
    await refreshUserMeta(loggedInUser);
    showToast(message || `Selamat datang, ${loggedInUser.nama}!`);
  }, [refreshUserMeta, showToast]);

  const logout = useCallback(async () => {
    try {
      await api.post('/api/auth/logout');
    } catch {
      // Proceed clearing local state
    }
    setUser(null);
    setAddresses([]);
    setNotifications([]);
    setCart([]);
    setPendingPayment(null);
    setActiveConsultationId(null);
    setActivePage('home');
    showToast('Anda telah keluar dari akun.');
  }, [showToast]);

  // Cart operations
  const addToCart = useCallback((product, qty = 1) => {
    if (product.stock <= 0) {
      showToast('Maaf, stok produk sedang habis.', 'error');
      return;
    }
    setCart((prev) => {
      const existing = prev.find((i) => i.id === product.id);
      if (existing) {
        if (existing.qty + qty > product.stock) {
          showToast(`Stok tersedia hanya ${product.stock}.`, 'error');
          return prev;
        }
        return prev.map((i) => (i.id === product.id ? { ...i, qty: i.qty + qty } : i));
      }
      return [...prev, { ...product, qty }];
    });
    showToast(`${product.name} ditambahkan ke keranjang`);
  }, [showToast]);

  const updateCartQty = useCallback((id, delta) => {
    setCart((prev) =>
      prev
        .map((i) => (i.id === id ? { ...i, qty: i.qty + delta } : i))
        .filter((i) => i.qty > 0)
    );
  }, []);

  const clearCart = useCallback(() => setCart([]), []);

  const requestPayment = useCallback((orderPayload) => {
    setPendingPayment({ ...orderPayload, createdAt: Date.now() });
  }, []);

  const completePayment = useCallback(async (method) => {
    if (!pendingPayment || paymentSubmitting) return;
    setPaymentSubmitting(true);
    try {
      if (pendingPayment.type === 'Konsultasi') {
        const res = await api.post('/api/consultations/book', {
          id_dokter: pendingPayment.meta.id_dokter,
          id_slot: pendingPayment.meta.id_slot || null,
          jenis: pendingPayment.meta.jenis || 'chat',
          metode_bayar: method,
          require_doctor_accept: !!pendingPayment.meta.require_doctor_accept,
        });
        setActiveConsultationId(res.consultation_id);
        setActivePage('doctors');
        showToast(res.message);
      } else if (pendingPayment.type === 'Obat') {
        const res = await api.post('/api/pharmacy/checkout', {
          items: pendingPayment.meta.items.map((i) => ({ id_produk: i.id, qty: i.qty })),
          id_alamat: pendingPayment.meta.id_alamat,
          id_mitra: pendingPayment.meta.id_mitra || null,
          id_resep: pendingPayment.meta.id_resep || null,
          use_coins: !!pendingPayment.meta.use_coins,
          metode_bayar: method,
        });
        clearCart();
        setIsCartOpen(false);
        showToast(res.message);
        setActivePage('dashboard');
      } else if (pendingPayment.type === 'Lab' || pendingPayment.type === 'Janji RS') {
        const res = await api.post('/api/lab/orders', {
          id_layanan: pendingPayment.meta.id_layanan,
          tanggal: pendingPayment.meta.tanggal,
          jam: pendingPayment.meta.jam,
          metode: pendingPayment.meta.metode || 'sampel_di_rumah',
          id_mitra: pendingPayment.meta.id_mitra || null,
          id_dokter: pendingPayment.meta.id_dokter || null,
          metode_bayar: method,
        });
        showToast(res.message);
        setActivePage('dashboard');
      }
      setPendingPayment(null);
      await refreshProfile();
    } catch (err) {
      showToast(err.message || 'Pembayaran gagal diproses.', 'error');
    } finally {
      setPaymentSubmitting(false);
    }
  }, [pendingPayment, paymentSubmitting, clearCart, refreshProfile, showToast]);

  const activeAddress = addresses.find((a) => a.id_alamat === activeAddressId) || addresses[0] || null;

  const value = {
    user,
    setUser,
    authLoading,
    handleAuthSuccess,
    logout,
    refreshProfile,
    refreshUserMeta,
    activePage,
    setActivePage,
    navigate,
    globalSearch,
    setGlobalSearch,
    addresses,
    setAddresses,
    activeAddress,
    activeAddressId,
    setActiveAddressId,
    notifications,
    unreadNotifCount,
    setUnreadNotifCount,
    cart,
    addToCart,
    updateCartQty,
    clearCart,
    isCartOpen,
    setIsCartOpen,
    pendingPayment,
    setPendingPayment,
    paymentSubmitting,
    requestPayment,
    completePayment,
    activeConsultationId,
    setActiveConsultationId,
    toast,
    showToast,
  };

  return html`<${AppContext.Provider} value=${value}>${children}<//>`;
}

export function useApp() {
  return useContext(AppContext);
}
