import { html } from './utils/html.js';
import { AppProvider, useApp } from './context/AppContext.js';
import { Navbar } from './components/Navbar.js?v=20261225';
import { Footer } from './components/Footer.js?v=20261225';
import { CartDrawer } from './components/CartDrawer.js?v=20261226';
import { PaymentModal } from './components/PaymentModal.js';
import { HildaAssistant } from './components/HildaAssistant.js';
import { HalodocLogo } from './components/Icons.js';

import { AuthPage } from './pages/AuthPage.js?v=20261226';
import { HomePage } from './pages/HomePage.js?v=20261225';
import { DoctorsPage } from './pages/DoctorsPage.js?v=20261226';
import { PharmacyPage } from './pages/PharmacyPage.js';
import { HomecareBookingPage } from './pages/HomecareBookingPage.js?v=20261226';
import { ArticlesPage } from './pages/ArticlesPage.js?v=20261226';
import { DashboardPage } from './pages/DashboardPage.js?v=20261226';
import { PortalPage } from './pages/PortalPage.js?v=20261226';
import { PredictionsPage } from './pages/PredictionsPage.js?v=20261225';

function AppShell() {
  const { user, authLoading, activePage, toast } = useApp();

  if (authLoading) {
    return html`
      <div className="min-h-screen flex flex-col items-center justify-center bg-[#F8F9FA] gap-4">
        <${HalodocLogo} />
        <div className="flex items-center gap-2 text-xs font-semibold text-gray-500">
          <span className="w-3 h-3 rounded-full bg-halo-primary animate-ping"></span>
          Memverifikasi sesi keamanan...
        </div>
      </div>
    `;
  }

  // Protected routes: unauthenticated users are strictly gated at AuthPage
  if (!user) {
    return html`
      <${AuthPage} />
      ${toast &&
      html`
        <div
          className=${`fixed top-5 right-4 z-50 px-4 py-3 rounded-xl shadow-halo-elevated text-xs font-bold text-white ${
            toast.type === 'error' ? 'bg-red-600' : 'bg-gray-900'
          }`}
          role="status"
        >
          ${toast.message}
        </div>
      `}
    `;
  }

  const renderPage = () => {
    switch (activePage) {
      case 'home':
        return html`<${HomePage} />`;
      case 'doctors':
        return html`<${DoctorsPage} />`;
      case 'pharmacy':
        return html`<${PharmacyPage} />`;
      case 'homecare':
        return html`<${HomecareBookingPage} />`;
      case 'articles':
        return html`<${ArticlesPage} />`;
      case 'predictions':
        return html`<${PredictionsPage} />`;
      case 'insights':
      case 'dashboard':
        return html`<${DashboardPage} />`;
      case 'portal':
        return user.peran === 'pasien' ? html`<${HomePage} />` : html`<${PortalPage} />`;
      default:
        return user.peran === 'pasien' ? html`<${HomePage} />` : html`<${PortalPage} />`;
    }
  };

  return html`
    <div className="min-h-screen flex flex-col bg-[#F8F9FA]">
      <${Navbar} />
      <main className="flex-1">
        ${renderPage()}
      </main>
      <${Footer} />
      ${user.peran === 'pasien' && html`<${CartDrawer} />`}
      ${user.peran === 'pasien' && html`<${PaymentModal} />`}
      <${HildaAssistant} />

      ${toast &&
      html`
        <div
          className=${`fixed top-20 right-4 z-50 px-4 py-3 rounded-xl shadow-halo-elevated text-xs font-bold text-white transition-all ${
            toast.type === 'error' ? 'bg-red-600' : 'bg-gray-900'
          }`}
          role="status"
        >
          ${toast.message}
        </div>
      `}
    </div>
  `;
}

export function App() {
  return html`
    <${AppProvider}>
      <${AppShell} />
    <//>
  `;
}
