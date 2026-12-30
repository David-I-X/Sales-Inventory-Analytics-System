import { Routes, Route, Navigate } from 'react-router-dom';
import { AppLayout } from './components/layout/AppLayout';
import Login from './pages/Login';
import Dashboard from './pages/Dashboard';
import Contacts from './pages/Contacts';
import Invoices from './pages/Invoices';
import Inventory from './pages/Inventory';
import Purchases from './pages/Purchases';
import Accounting from './pages/Accounting';
import MlEngine from './pages/MlEngine';
import Users from './pages/Users';
import Profile from './pages/Profile';
import Modules from './pages/Modules';
import Quotes from './pages/Quotes';
import Receivables from './pages/Receivables';
import PublicPayment from './pages/PublicPayment';
import PublicQuoteApproval from './pages/PublicQuoteApproval';
import PublicAccountantPortal from './pages/PublicAccountantPortal';
import Inbox from './pages/Inbox';
import FiscalCenter from './pages/FiscalCenter';

function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/pagar/:reference" element={<PublicPayment />} />
      <Route path="/aprobar/:token" element={<PublicQuoteApproval />} />
      <Route path="/portal-contador/:token" element={<PublicAccountantPortal />} />

      <Route path="/" element={
        <AppLayout title="Hoy en tu negocio">
          <Dashboard />
        </AppLayout>
      } />

      <Route path="/contacts" element={
        <AppLayout title="Contactos">
          <Contacts />
        </AppLayout>
      } />

      <Route path="/inbox" element={
        <AppLayout title="Bandeja WhatsApp">
          <Inbox />
        </AppLayout>
      } />

      <Route path="/quotes" element={
        <AppLayout title="Cotizaciones & Presupuestos">
          <Quotes />
        </AppLayout>
      } />

      <Route path="/invoices" element={
        <AppLayout title="Facturas DIAN">
          <Invoices />
        </AppLayout>
      } />

      <Route path="/fiscal" element={
        <AppLayout title="Centro Fiscal DIAN">
          <FiscalCenter />
        </AppLayout>
      } />

      <Route path="/receivables" element={
        <AppLayout title="Cartera y Pagos">
          <Receivables />
        </AppLayout>
      } />

      <Route path="/inventory" element={
        <AppLayout title="Inventario & Stock">
          <Inventory />
        </AppLayout>
      } />

      <Route path="/purchases" element={
        <AppLayout title="Compras a Proveedores">
          <Purchases />
        </AppLayout>
      } />

      <Route path="/accounting" element={
        <AppLayout title="Contabilidad & Flujo de Caja">
          <Accounting />
        </AppLayout>
      } />

      <Route path="/ml" element={
        <AppLayout title="Motor Predictivo IA">
          <MlEngine />
        </AppLayout>
      } />

      <Route path="/modules" element={
        <AppLayout title="Herramientas & Módulos">
          <Modules />
        </AppLayout>
      } />

      <Route path="/users" element={
        <AppLayout title="Usuarios">
          <Users />
        </AppLayout>
      } />

      <Route path="/profile" element={
        <AppLayout title="Mi Perfil">
          <Profile />
        </AppLayout>
      } />

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export default App;
