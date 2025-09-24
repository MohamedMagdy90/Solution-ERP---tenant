import { Routes, Route, Navigate, useLocation } from 'react-router-dom';
import { useEffect, useState } from 'react';
import { Login } from './pages/Login';
import { Dashboard } from './pages/Dashboard';
import { Tenants } from './pages/Tenants';
import Users from './pages/Users';
import UsageAnalytics from './pages/UsageAnalytics';
import { Settings } from './pages/Settings';
import { AppLayout } from './components/layout/AppLayout';

function App() {
  const location = useLocation();
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    // Check authentication status
    const checkAuth = () => {
      const token = localStorage.getItem('access_token') || localStorage.getItem('erp_access_token');
      console.log('[APP] Auth check - Token exists:', !!token, 'Path:', location.pathname);
      setIsAuthenticated(!!token);
      setIsLoading(false);
    };

    checkAuth();
  }, [location]);

  // Show loading while checking auth
  if (isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div className="text-lg">Loading...</div>
      </div>
    );
  }

  // Public routes (accessible without authentication)
  if (location.pathname === '/login') {
    return <Login />;
  }

  // Protected routes - redirect to login if not authenticated
  if (!isAuthenticated) {
    console.log('[APP] Not authenticated, redirecting to login');
    return <Navigate to="/login" replace />;
  }

  // Authenticated routes
  return (
    <AppLayout>
      <Routes>
        <Route path="/" element={<Navigate to="/dashboard" replace />} />
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/tenants" element={<Tenants />} />
        <Route path="/users" element={<Users />} />
        <Route path="/usage" element={<UsageAnalytics />} />
        <Route path="/settings" element={<Settings />} />
        <Route path="*" element={<Navigate to="/dashboard" replace />} />
      </Routes>
    </AppLayout>
  );
}

export default App;
