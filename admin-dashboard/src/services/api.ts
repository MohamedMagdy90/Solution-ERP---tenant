import axios, { AxiosInstance, AxiosError, InternalAxiosRequestConfig } from 'axios';

// API Configuration
const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000/api/v1';
const MAX_RETRY_ATTEMPTS = 3;
const RETRY_DELAY = 1000; // Base delay in milliseconds

// Token storage keys
const ACCESS_TOKEN_KEY = 'erp_access_token';
const REFRESH_TOKEN_KEY = 'erp_refresh_token';
const USER_KEY = 'erp_user';

// Type definitions
export interface ApiResponse<T = any> {
  data: T;
  message?: string;
  status: number;
}

export interface ApiError {
  message: string;
  code?: string;
  status?: number;
  details?: any;
}

export interface LoginCredentials {
  email: string;
  password: string;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

export interface User {
  id: string;
  email: string;
  name: string;
  role: string;
  is_active: boolean;
  is_superuser: boolean;
  created_at: string;
  last_login?: string;
}

export interface Tenant {
  id: string;
  name: string;
  slug: string;
  domain?: string;
  status: 'active' | 'suspended' | 'inactive' | 'trial';
  database_name: string;
  schema_name?: string;
  settings: Record<string, any>;
  features: string[];
  max_users: number;
  storage_quota_gb: number;
  api_rate_limit: number;
  created_at: string;
  updated_at: string;
  expires_at?: string;
  owner_email: string;
  primary_contact?: string;
  billing_email?: string;
}

export interface CreateTenantDto {
  name: string;
  owner_email: string;
  domain?: string;
  settings?: Record<string, any>;
  features?: string[];
  max_users?: number;
  storage_quota_gb?: number;
  api_rate_limit?: number;
}

export interface UpdateTenantDto extends Partial<CreateTenantDto> {
  status?: 'active' | 'suspended' | 'inactive' | 'trial';
}

export interface UsageStats {
  tenant_id: string;
  period: string;
  api_calls: number;
  storage_used_gb: number;
  active_users: number;
  database_size_mb: number;
  bandwidth_gb: number;
  compute_hours: number;
  estimated_cost: number;
}

// Create axios instance with default config
const axiosInstance: AxiosInstance = axios.create({
  baseURL: API_BASE_URL,
  timeout: 30000,
  headers: {
    'Content-Type': 'application/json',
  },
});

// Request interceptor for authentication
axiosInstance.interceptors.request.use(
  (config: InternalAxiosRequestConfig) => {
    const token = localStorage.getItem(ACCESS_TOKEN_KEY);
    if (token && config.headers) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error: AxiosError) => {
    return Promise.reject(error);
  }
);

// Response interceptor for error handling and token refresh
axiosInstance.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const originalRequest = error.config as InternalAxiosRequestConfig & { _retry?: boolean };

    // Handle 401 Unauthorized - try to refresh token
    if (error.response?.status === 401 && !originalRequest._retry) {
      originalRequest._retry = true;

      try {
        const refreshToken = localStorage.getItem(REFRESH_TOKEN_KEY);
        if (refreshToken) {
          const response = await axios.post(`${API_BASE_URL}/auth/refresh`, {
            refresh_token: refreshToken,
          });

          const { access_token, refresh_token: newRefreshToken } = response.data;
          localStorage.setItem(ACCESS_TOKEN_KEY, access_token);
          localStorage.setItem(REFRESH_TOKEN_KEY, newRefreshToken);

          // Retry original request with new token
          originalRequest.headers.Authorization = `Bearer ${access_token}`;
          return axiosInstance(originalRequest);
        }
      } catch (refreshError) {
        // Refresh failed, redirect to login
        localStorage.removeItem(ACCESS_TOKEN_KEY);
        localStorage.removeItem(REFRESH_TOKEN_KEY);
        localStorage.removeItem(USER_KEY);
        window.location.href = '/login';
        return Promise.reject(refreshError);
      }
    }

    // Handle other errors
    return Promise.reject(error);
  }
);

// Utility function for retry logic with exponential backoff
async function retryWithBackoff<T>(
  fn: () => Promise<T>,
  retries = MAX_RETRY_ATTEMPTS,
  delay = RETRY_DELAY
): Promise<T> {
  try {
    return await fn();
  } catch (error) {
    if (retries === 0) throw error;

    // Don't retry on client errors (4xx)
    if (axios.isAxiosError(error) && error.response?.status && error.response.status >= 400 && error.response.status < 500) {
      throw error;
    }

    await new Promise(resolve => setTimeout(resolve, delay));
    return retryWithBackoff(fn, retries - 1, delay * 2);
  }
}

// Error handler utility
function handleApiError(error: any): ApiError {
  if (axios.isAxiosError(error)) {
    const axiosError = error as AxiosError<any>;
    return {
      message: axiosError.response?.data?.detail || axiosError.response?.data?.message || axiosError.message || 'An unexpected error occurred',
      code: axiosError.code,
      status: axiosError.response?.status,
      details: axiosError.response?.data,
    };
  }
  return {
    message: error.message || 'An unexpected error occurred',
  };
}

// Authentication API
export const authApi = {
  async login(credentials: LoginCredentials): Promise<TokenResponse> {
    try {
      const formData = new FormData();
      formData.append('username', credentials.email);
      formData.append('password', credentials.password);

      const response = await axios.post(`${API_BASE_URL}/auth/login`, formData, {
        headers: {
          'Content-Type': 'multipart/form-data',
        },
      });

      const tokenData = response.data;

      // Store tokens and user data
      localStorage.setItem(ACCESS_TOKEN_KEY, tokenData.access_token);
      localStorage.setItem(REFRESH_TOKEN_KEY, tokenData.refresh_token);
      localStorage.setItem(USER_KEY, JSON.stringify(tokenData.user));

      return tokenData;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  async logout(): Promise<void> {
    try {
      await axiosInstance.post('/auth/logout');
    } catch (error) {
      // Continue with local logout even if API call fails
      console.error('Logout API error:', error);
    } finally {
      localStorage.removeItem(ACCESS_TOKEN_KEY);
      localStorage.removeItem(REFRESH_TOKEN_KEY);
      localStorage.removeItem(USER_KEY);
      window.location.href = '/login';
    }
  },

  async refreshToken(): Promise<TokenResponse> {
    const refreshToken = localStorage.getItem(REFRESH_TOKEN_KEY);
    if (!refreshToken) {
      throw new Error('No refresh token available');
    }

    try {
      const response = await axios.post(`${API_BASE_URL}/auth/refresh`, {
        refresh_token: refreshToken,
      });

      const tokenData = response.data;

      localStorage.setItem(ACCESS_TOKEN_KEY, tokenData.access_token);
      localStorage.setItem(REFRESH_TOKEN_KEY, tokenData.refresh_token);

      return tokenData;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  getCurrentUser(): User | null {
    const userStr = localStorage.getItem(USER_KEY);
    return userStr ? JSON.parse(userStr) : null;
  },

  isAuthenticated(): boolean {
    return !!localStorage.getItem(ACCESS_TOKEN_KEY);
  },
};

// Tenants API
export const tenantsApi = {
  async getAll(params?: {
    skip?: number;
    limit?: number;
    status?: string;
    search?: string;
  }): Promise<{ tenants: Tenant[]; total: number }> {
    // Return demo data immediately in demo mode
    if (IS_DEMO_MODE) {
      return Promise.resolve({
        tenants: [],
        total: 0
      });
    }

    try {
      const response = await retryWithBackoff(() =>
        axiosInstance.get('/tenants', { params })
      );
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  async getById(id: string): Promise<Tenant> {
    try {
      const response = await retryWithBackoff(() =>
        axiosInstance.get(`/tenants/${id}`)
      );
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  async create(data: CreateTenantDto): Promise<Tenant> {
    try {
      const response = await axiosInstance.post('/tenants', data);
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  async update(id: string, data: UpdateTenantDto): Promise<Tenant> {
    try {
      const response = await axiosInstance.put(`/tenants/${id}`, data);
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  async delete(id: string): Promise<void> {
    try {
      await axiosInstance.delete(`/tenants/${id}`);
    } catch (error) {
      throw handleApiError(error);
    }
  },

  async suspend(id: string): Promise<Tenant> {
    try {
      const response = await axiosInstance.post(`/tenants/${id}/suspend`);
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  async activate(id: string): Promise<Tenant> {
    try {
      const response = await axiosInstance.post(`/tenants/${id}/activate`);
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  async getUsage(id: string, period?: string): Promise<UsageStats> {
    try {
      const response = await retryWithBackoff(() =>
        axiosInstance.get(`/tenants/${id}/usage`, { params: { period } })
      );
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },
};

// Users API
export const usersApi = {
  async getAll(params?: {
    skip?: number;
    limit?: number;
    tenant_id?: string;
    role?: string;
    is_active?: boolean;
    search?: string;
  }): Promise<{ users: User[]; total: number }> {
    // Return demo data immediately in demo mode
    if (IS_DEMO_MODE) {
      return Promise.resolve({
        users: [],
        total: 0
      });
    }

    try {
      const response = await retryWithBackoff(() =>
        axiosInstance.get('/users', { params })
      );
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  async getById(id: string): Promise<User> {
    try {
      const response = await retryWithBackoff(() =>
        axiosInstance.get(`/users/${id}`)
      );
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  async create(data: {
    email: string;
    password: string;
    name: string;
    role: string;
    tenant_id?: string;
  }): Promise<User> {
    try {
      const response = await axiosInstance.post('/users', data);
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  async update(id: string, data: Partial<User>): Promise<User> {
    try {
      const response = await axiosInstance.put(`/users/${id}`, data);
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  async delete(id: string): Promise<void> {
    try {
      await axiosInstance.delete(`/users/${id}`);
    } catch (error) {
      throw handleApiError(error);
    }
  },

  async resetPassword(id: string): Promise<{ message: string; temporary_password: string }> {
    try {
      const response = await axiosInstance.post(`/users/${id}/reset-password`);
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  async changePassword(id: string, oldPassword: string, newPassword: string): Promise<void> {
    try {
      await axiosInstance.post(`/users/${id}/change-password`, {
        old_password: oldPassword,
        new_password: newPassword,
      });
    } catch (error) {
      throw handleApiError(error);
    }
  },
};

// Usage Analytics API
export const analyticsApi = {
  async getOverview(params?: {
    start_date?: string;
    end_date?: string;
  }): Promise<{
    total_tenants: number;
    active_tenants: number;
    total_users: number;
    total_api_calls: number;
    total_storage_gb: number;
    total_revenue: number;
  }> {
    try {
      const response = await retryWithBackoff(() =>
        axiosInstance.get('/usage/overview', { params })
      );
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  async getTenantUsage(tenantId: string, params?: {
    start_date?: string;
    end_date?: string;
    granularity?: 'hour' | 'day' | 'week' | 'month';
  }): Promise<UsageStats[]> {
    try {
      const response = await retryWithBackoff(() =>
        axiosInstance.get(`/usage/tenants/${tenantId}`, { params })
      );
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  async getSystemMetrics(): Promise<{
    cpu_usage: number;
    memory_usage: number;
    disk_usage: number;
    active_connections: number;
    request_rate: number;
    error_rate: number;
  }> {
    try {
      const response = await retryWithBackoff(() =>
        axiosInstance.get('/usage/system-metrics')
      );
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  async exportUsageReport(params: {
    format: 'csv' | 'pdf' | 'excel';
    start_date: string;
    end_date: string;
    tenant_id?: string;
  }): Promise<Blob> {
    try {
      const response = await axiosInstance.get('/usage/export', {
        params,
        responseType: 'blob',
      });
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },
};

// Admin API
export const adminApi = {
  async getDashboardStats(): Promise<{
    tenants: { total: number; active: number; trial: number; suspended: number };
    users: { total: number; active: number; admins: number };
    usage: { api_calls: number; storage_gb: number; bandwidth_gb: number };
    revenue: { monthly: number; annual: number; growth: number };
  }> {
    try {
      const response = await retryWithBackoff(() =>
        axiosInstance.get('/admin/dashboard-stats')
      );
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  async getSystemHealth(): Promise<{
    status: 'healthy' | 'degraded' | 'critical';
    services: Array<{
      name: string;
      status: 'up' | 'down';
      response_time_ms: number;
    }>;
    database: {
      connected: boolean;
      response_time_ms: number;
      active_connections: number;
    };
    cache: {
      connected: boolean;
      hit_rate: number;
      memory_usage_mb: number;
    };
  }> {
    try {
      const response = await retryWithBackoff(() =>
        axiosInstance.get('/admin/health')
      );
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  async getAuditLogs(params?: {
    skip?: number;
    limit?: number;
    user_id?: string;
    action?: string;
    start_date?: string;
    end_date?: string;
  }): Promise<{
    logs: Array<{
      id: string;
      timestamp: string;
      user_id: string;
      user_email: string;
      action: string;
      resource: string;
      details: Record<string, any>;
      ip_address: string;
      user_agent: string;
    }>;
    total: number;
  }> {
    try {
      const response = await retryWithBackoff(() =>
        axiosInstance.get('/admin/audit-logs', { params })
      );
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  async getSystemSettings(): Promise<Record<string, any>> {
    try {
      const response = await retryWithBackoff(() =>
        axiosInstance.get('/admin/settings')
      );
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  async updateSystemSettings(settings: Record<string, any>): Promise<void> {
    try {
      await axiosInstance.put('/admin/settings', settings);
    } catch (error) {
      throw handleApiError(error);
    }
  },
};

// Export the axios instance for custom requests
export default axiosInstance;
