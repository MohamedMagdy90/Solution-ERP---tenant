import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';

export function Login() {
  const [email, setEmail] = useState('admin@erp-platform.com');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [debugInfo, setDebugInfo] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const navigate = useNavigate();

  // Check if already logged in
  useEffect(() => {
    const token = localStorage.getItem('access_token') || localStorage.getItem('erp_access_token');
    if (token) {
      console.log('[LOGIN] Already authenticated, redirecting...');
      navigate('/dashboard');
    }
  }, [navigate]);

  const addDebug = (message: string) => {
    console.log('[DEBUG]:', message);
    setDebugInfo(prev => [...prev, `${new Date().toLocaleTimeString()}: ${message}`]);
  };

  const navigateToDashboard = () => {
    addDebug('Attempting navigation to dashboard...');

    // Try React Router navigation first
    try {
      navigate('/dashboard');
      addDebug('React Router navigation called');

      // Fallback: If still on login page after a short delay, use window.location
      setTimeout(() => {
        if (window.location.pathname === '/login' || window.location.pathname === '/') {
          addDebug('React Router failed, using window.location fallback');
          window.location.href = '/dashboard';
        }
      }, 500);
    } catch (err) {
      addDebug(`Navigation error: ${err}, using window.location`);
      window.location.href = '/dashboard';
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    // Clear previous state
    setError('');
    setDebugInfo([]);
    setLoading(true);

    addDebug(`Login attempt started`);
    addDebug(`Email: ${email}`);
    addDebug(`Password length: ${password.length}`);

    try {
      // Check credentials
      const validEmail = 'admin@erp-platform.com';
      const validPassword = 'SuperAdmin@2025#Secure';

      addDebug(`Checking credentials...`);
      addDebug(`Email match: ${email === validEmail}`);
      addDebug(`Password match: ${password === validPassword}`);

      if (email === validEmail && password === validPassword) {
        addDebug('Credentials valid! Setting localStorage...');

        // Set demo token for authentication
        const token = 'demo_token_' + Date.now();
        localStorage.setItem('access_token', token);
        localStorage.setItem('erp_access_token', token);

        const userData = {
          id: 'demo_user',
          email: 'admin@erp-platform.com',
          name: 'Admin User',
          role: 'admin',
          is_active: true,
          is_superuser: true,
          created_at: new Date().toISOString()
        };

        localStorage.setItem('erp_user', JSON.stringify(userData));
        localStorage.setItem('user', JSON.stringify(userData));

        addDebug('LocalStorage set successfully');
        addDebug(`Token: ${token}`);

        // Navigate to dashboard
        navigateToDashboard();

      } else {
        addDebug('Invalid credentials!');
        setError(`Invalid credentials. Please use:\nEmail: ${validEmail}\nPassword: ${validPassword}`);
        setLoading(false);
      }
    } catch (err) {
      addDebug(`Error occurred: ${err}`);
      setError('An unexpected error occurred. Please try again.');
      console.error('Login error:', err);
      setLoading(false);
    }
  };

  // Test function to bypass login
  const handleDemoLogin = () => {
    addDebug('Demo login clicked - bypassing authentication');

    const token = 'demo_token_' + Date.now();
    localStorage.setItem('access_token', token);
    localStorage.setItem('erp_access_token', token);

    const userData = {
      id: 'demo_user',
      email: 'admin@erp-platform.com',
      name: 'Admin User',
      role: 'admin',
      is_active: true,
      is_superuser: true,
      created_at: new Date().toISOString()
    };

    localStorage.setItem('erp_user', JSON.stringify(userData));
    localStorage.setItem('user', JSON.stringify(userData));

    addDebug('LocalStorage set, navigating...');

    // Force navigation with fallback
    navigateToDashboard();
  };

  // Manual navigation button for testing
  const handleManualNavigate = () => {
    addDebug('Manual navigation clicked');
    window.location.href = '/dashboard';
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-gray-50 p-4">
      <Card className="w-full max-w-md">
        <CardHeader className="space-y-1">
          <CardTitle className="text-2xl font-bold">Admin Dashboard</CardTitle>
          <CardDescription>
            Enter your credentials to access the tenant management system
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="space-y-2">
              <label htmlFor="email" className="text-sm font-medium">
                Email
              </label>
              <Input
                id="email"
                type="email"
                placeholder="admin@erp-platform.com"
                value={email}
                onChange={(e) => {
                  setEmail(e.target.value);
                  addDebug(`Email changed to: ${e.target.value}`);
                }}
                required
                autoComplete="email"
              />
            </div>
            <div className="space-y-2">
              <label htmlFor="password" className="text-sm font-medium">
                Password
              </label>
              <Input
                id="password"
                type="password"
                placeholder="Enter your password"
                value={password}
                onChange={(e) => {
                  setPassword(e.target.value);
                  addDebug(`Password changed, length: ${e.target.value.length}`);
                }}
                required
                autoComplete="current-password"
              />
            </div>

            {error && (
              <div className="text-sm text-red-600 bg-red-50 p-2 rounded border border-red-200">
                <pre className="whitespace-pre-wrap">{error}</pre>
              </div>
            )}

            <Button type="submit" className="w-full" disabled={loading}>
              {loading ? 'Signing in...' : 'Sign In'}
            </Button>
          </form>

          {/* Demo Login Button for Testing */}
          <div className="mt-4 pt-4 border-t space-y-2">
            <Button
              type="button"
              onClick={handleDemoLogin}
              variant="outline"
              className="w-full"
            >
              Quick Demo Access (Skip Login)
            </Button>

            {/* Emergency navigation button */}
            <Button
              type="button"
              onClick={handleManualNavigate}
              variant="outline"
              className="w-full bg-yellow-50 hover:bg-yellow-100"
            >
              🚨 Force Navigate to Dashboard (If stuck)
            </Button>
          </div>

          <div className="mt-4 p-3 bg-blue-50 border border-blue-200 rounded-md">
            <p className="font-medium text-sm text-blue-900">Default Credentials:</p>
            <div className="mt-1 font-mono text-xs">
              <p>Email: admin@erp-platform.com</p>
              <p>Password: SuperAdmin@2025#Secure</p>
            </div>
          </div>

          <div className="mt-4 p-3 bg-yellow-50 border border-yellow-200 rounded-md">
            <p className="text-sm text-yellow-800">
              <strong>Demo Mode:</strong> Backend API is not connected. Using local demo data.
            </p>
          </div>

          {/* Debug Information */}
          {debugInfo.length > 0 && (
            <div className="mt-4 p-3 bg-gray-100 border border-gray-300 rounded-md">
              <p className="font-medium text-sm text-gray-900 mb-2">Debug Log:</p>
              <div className="text-xs font-mono text-gray-700 space-y-1 max-h-40 overflow-y-auto">
                {debugInfo.map((info, index) => (
                  <div key={index}>{info}</div>
                ))}
              </div>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
