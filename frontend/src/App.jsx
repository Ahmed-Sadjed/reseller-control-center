import { lazy, Suspense } from 'react';
import { createBrowserRouter, RouterProvider, Navigate, Outlet } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext';
import { ToastProvider } from './context/ToastContext';
import { productsLoader } from './api/loaders';

const LoginPage = lazy(() => import('./pages/LoginPage'));
const DashboardPage = lazy(() => import('./pages/DashboardPage'));
const CatalogPage = lazy(() => import('./pages/CatalogPage'));
const ProductsPage = lazy(() => import('./pages/ProductsPage'));
const ReceiptPage = lazy(() => import('./pages/ReceiptPage'));
const ProcessingPage = lazy(() => import('./pages/ProcessingPage'));
const OrdersHistory = lazy(() => import('./pages/OrdersHistory'));

const AdminDashboard = lazy(() => import('./pages/admin/AdminDashboard'));
const AdminResellers = lazy(() => import('./pages/admin/AdminResellers'));
const AdminResellerDetail = lazy(() => import('./pages/admin/AdminResellerDetail'));
const AdminProducts = lazy(() => import('./pages/admin/AdminProducts'));
const AdminProductDetail = lazy(() => import('./pages/admin/AdminProductDetail'));
const AdminActivationCodes = lazy(() => import('./pages/admin/AdminActivationCodes'));
const AdminWhatsAppOrders = lazy(() => import('./pages/admin/AdminWhatsAppOrders'));
const AdminSettings = lazy(() => import('./pages/admin/AdminSettings'));

const LoadingFallback = () => (
  <div className="min-h-screen flex items-center justify-center bg-gray-100">
    <div className="text-gray-500">Loading...</div>
  </div>
);

function ProtectedRoute({ children }) {
  const { user, loading } = useAuth();
  if (loading) return <LoadingFallback />;
  if (!user) return <Navigate to="/login" replace />;
  return children;
}

function AdminRoute({ children }) {
  const { user, loading } = useAuth();
  if (loading) return <div className="admin-loading"><div className="admin-spinner"></div>Loading...</div>;
  if (!user) return <Navigate to="/login" replace />;
  if (user.role !== 'ADMIN') return <Navigate to="/catalog" replace />;
  return children;
}

function PublicRoute({ children }) {
  const { user, loading } = useAuth();
  if (loading) return <LoadingFallback />;
  if (user) return <Navigate to="/catalog" replace />;
  return children;
}

function AppLayout() {
  return (
    <AuthProvider>
      <ToastProvider>
        <Suspense fallback={<LoadingFallback />}>
          <Outlet />
        </Suspense>
      </ToastProvider>
    </AuthProvider>
  );
}

const router = createBrowserRouter([
  {
    element: <AppLayout />,
    children: [
      { path: 'login', element: <PublicRoute><LoginPage /></PublicRoute> },
      {
        element: <ProtectedRoute><Outlet /></ProtectedRoute>,
        children: [
          { path: 'dashboard', element: <DashboardPage /> },
          { path: 'catalog', element: <CatalogPage /> },
          { path: 'products', element: <ProductsPage />, loader: productsLoader },
          { path: 'receipt/:orderId', element: <ReceiptPage /> },
          { path: 'processing/:orderId', element: <ProcessingPage /> },
          { path: 'orders', element: <OrdersHistory /> },
        ],
      },
      {
        element: <AdminRoute><Outlet /></AdminRoute>,
        children: [
          { path: 'admin', element: <AdminDashboard /> },
          { path: 'admin/resellers', element: <AdminResellers /> },
          { path: 'admin/resellers/:id', element: <AdminResellerDetail /> },
          { path: 'admin/products', element: <AdminProducts /> },
          { path: 'admin/products/:id', element: <AdminProductDetail /> },
          { path: 'admin/codes', element: <AdminActivationCodes /> },
          { path: 'admin/whatsapp', element: <AdminWhatsAppOrders /> },
          { path: 'admin/settings', element: <AdminSettings /> },
        ],
      },
      { path: '/', element: <Navigate to="/catalog" replace /> },
      { path: '*', element: <Navigate to="/catalog" replace /> },
    ],
  },
]);

export default function App() {
  return <RouterProvider router={router} fallbackElement={<LoadingFallback />} />;
}
