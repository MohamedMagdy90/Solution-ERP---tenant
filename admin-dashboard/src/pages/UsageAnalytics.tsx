import React, { useState, useEffect } from 'react';
import {
  TrendingUp,
  HardDrive,
  Users,
  Activity,
  Download,
  RefreshCw,
  DollarSign,
  Server,
  Globe
} from 'lucide-react';
import {
  LineChart,
  Line,
  AreaChart,
  Area,
  BarChart,
  Bar,
  PieChart,
  Pie,
  Cell,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer
} from 'recharts';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { LoadingState } from '@/components/ui/loading';
import { analyticsApi } from '@/services/api';
import { format, subDays, startOfMonth } from 'date-fns';
import { toastSuccess, toastError } from '@/hooks/use-toast';

const UsageAnalytics: React.FC = () => {
  // State management
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<Error | null>(null);
  const [timeRange, setTimeRange] = useState('7days');
  const [refreshing, setRefreshing] = useState(false);

  // Analytics data
  const [overview, setOverview] = useState({
    total_tenants: 0,
    active_tenants: 0,
    total_users: 0,
    total_api_calls: 0,
    total_storage_gb: 0,
    total_revenue: 0,
  });

  const [systemMetrics, setSystemMetrics] = useState({
    cpu_usage: 0,
    memory_usage: 0,
    disk_usage: 0,
    active_connections: 0,
    request_rate: 0,
    error_rate: 0,
  });

  // Chart data
  const [apiUsageData, setApiUsageData] = useState<any[]>([]);
  const [storageData, setStorageData] = useState<any[]>([]);
  const [costData, setCostData] = useState<any[]>([]);
  const [tenantDistribution, setTenantDistribution] = useState<any[]>([]);

  // Calculate date range
  const getDateRange = () => {
    const end = new Date();
    let start = new Date();

    switch (timeRange) {
      case '24hours':
        start = subDays(end, 1);
        break;
      case '7days':
        start = subDays(end, 7);
        break;
      case '30days':
        start = subDays(end, 30);
        break;
      case 'month':
        start = startOfMonth(end);
        break;
      default:
        start = subDays(end, 7);
    }

    return {
      start_date: format(start, 'yyyy-MM-dd'),
      end_date: format(end, 'yyyy-MM-dd'),
    };
  };

  // Fetch analytics data
  const fetchAnalytics = async () => {
    try {
      setIsLoading(true);
      setError(null);

      const dateRange = getDateRange();

      // Fetch overview stats
      const overviewData = await analyticsApi.getOverview(dateRange);
      setOverview(overviewData);

      // Fetch system metrics
      const metrics = await analyticsApi.getSystemMetrics();
      setSystemMetrics(metrics);

      // Generate mock chart data (replace with real API calls)
      generateChartData();

    } catch (err) {
      setError(err as Error);
      toastError('Failed to load analytics', (err as Error).message);
    } finally {
      setIsLoading(false);
    }
  };

  // Generate mock chart data
  const generateChartData = () => {
    // API Usage trend
    const apiData = [];
    for (let i = 6; i >= 0; i--) {
      const date = subDays(new Date(), i);
      apiData.push({
        date: format(date, 'MMM dd'),
        calls: Math.floor(Math.random() * 10000) + 5000,
        errors: Math.floor(Math.random() * 100),
      });
    }
    setApiUsageData(apiData);

    // Storage trend
    const storageData = [];
    for (let i = 6; i >= 0; i--) {
      const date = subDays(new Date(), i);
      storageData.push({
        date: format(date, 'MMM dd'),
        used: Math.floor(Math.random() * 50) + 100,
        quota: 200,
      });
    }
    setStorageData(storageData);

    // Cost breakdown
    setCostData([
      { category: 'Compute', amount: 1250, percentage: 35 },
      { category: 'Storage', amount: 850, percentage: 24 },
      { category: 'Bandwidth', amount: 650, percentage: 18 },
      { category: 'Database', amount: 550, percentage: 15 },
      { category: 'Other', amount: 300, percentage: 8 },
    ]);

    // Tenant distribution
    setTenantDistribution([
      { status: 'Active', count: 45, color: '#10b981' },
      { status: 'Trial', count: 12, color: '#3b82f6' },
      { status: 'Suspended', count: 3, color: '#ef4444' },
      { status: 'Inactive', count: 5, color: '#6b7280' },
    ]);
  };

  // Refresh data
  const handleRefresh = async () => {
    setRefreshing(true);
    await fetchAnalytics();
    setRefreshing(false);
    toastSuccess('Analytics refreshed');
  };

  // Export data
  const handleExport = async () => {
    try {
      const dateRange = getDateRange();
      const blob = await analyticsApi.exportUsageReport({
        format: 'csv',
        ...dateRange,
      });

      const url = window.URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `usage-analytics-${format(new Date(), 'yyyy-MM-dd')}.csv`;
      link.click();
      window.URL.revokeObjectURL(url);

      toastSuccess('Report exported successfully');
    } catch (err) {
      toastError('Failed to export report', (err as Error).message);
    }
  };

  useEffect(() => {
    fetchAnalytics();
  }, [timeRange]);

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold">Usage Analytics</h1>
          <p className="text-muted-foreground mt-1">
            Monitor system performance, usage trends, and costs
          </p>
        </div>
        <div className="flex gap-2">
          <Select value={timeRange} onValueChange={setTimeRange}>
            <SelectTrigger className="w-[150px]">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="24hours">Last 24 Hours</SelectItem>
              <SelectItem value="7days">Last 7 Days</SelectItem>
              <SelectItem value="30days">Last 30 Days</SelectItem>
              <SelectItem value="month">This Month</SelectItem>
            </SelectContent>
          </Select>
          <Button variant="outline" onClick={handleRefresh} disabled={refreshing}>
            <RefreshCw className={`h-4 w-4 mr-2 ${refreshing ? 'animate-spin' : ''}`} />
            Refresh
          </Button>
          <Button onClick={handleExport}>
            <Download className="h-4 w-4 mr-2" />
            Export
          </Button>
        </div>
      </div>

      <LoadingState
        isLoading={isLoading}
        error={error}
        isEmpty={false}
        onRetry={fetchAnalytics}
      >
        {/* Overview Stats */}
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
          <Card>
            <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
              <CardTitle className="text-sm font-medium">Total API Calls</CardTitle>
              <Activity className="h-4 w-4 text-muted-foreground" />
            </CardHeader>
            <CardContent>
              <div className="text-2xl font-bold">
                {overview.total_api_calls.toLocaleString()}
              </div>
              <p className="text-xs text-muted-foreground">
                <span className="text-green-600">+12.5%</span> from last period
              </p>
            </CardContent>
          </Card>
          <Card>
            <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
              <CardTitle className="text-sm font-medium">Storage Used</CardTitle>
              <HardDrive className="h-4 w-4 text-muted-foreground" />
            </CardHeader>
            <CardContent>
              <div className="text-2xl font-bold">
                {overview.total_storage_gb.toFixed(1)} GB
              </div>
              <p className="text-xs text-muted-foreground">
                <span className="text-yellow-600">85%</span> of quota used
              </p>
            </CardContent>
          </Card>
          <Card>
            <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
              <CardTitle className="text-sm font-medium">Active Users</CardTitle>
              <Users className="h-4 w-4 text-muted-foreground" />
            </CardHeader>
            <CardContent>
              <div className="text-2xl font-bold">{overview.total_users}</div>
              <p className="text-xs text-muted-foreground">
                Across {overview.active_tenants} active tenants
              </p>
            </CardContent>
          </Card>
          <Card>
            <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
              <CardTitle className="text-sm font-medium">Monthly Revenue</CardTitle>
              <DollarSign className="h-4 w-4 text-muted-foreground" />
            </CardHeader>
            <CardContent>
              <div className="text-2xl font-bold">
                ${overview.total_revenue.toLocaleString()}
              </div>
              <p className="text-xs text-muted-foreground">
                <span className="text-green-600">+8.2%</span> from last month
              </p>
            </CardContent>
          </Card>
        </div>

        <div className="grid gap-6 md:grid-cols-2">
          {/* API Usage Chart */}
          <Card>
            <CardHeader>
              <CardTitle>API Usage Trend</CardTitle>
              <CardDescription>
                Daily API calls and error rates
              </CardDescription>
            </CardHeader>
            <CardContent>
              <ResponsiveContainer width="100%" height={300}>
                <LineChart data={apiUsageData}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="date" />
                  <YAxis />
                  <Tooltip />
                  <Legend />
                  <Line
                    type="monotone"
                    dataKey="calls"
                    stroke="#3b82f6"
                    name="API Calls"
                    strokeWidth={2}
                  />
                  <Line
                    type="monotone"
                    dataKey="errors"
                    stroke="#ef4444"
                    name="Errors"
                    strokeWidth={2}
                  />
                </LineChart>
              </ResponsiveContainer>
            </CardContent>
          </Card>

          {/* Storage Usage Chart */}
          <Card>
            <CardHeader>
              <CardTitle>Storage Usage</CardTitle>
              <CardDescription>
                Storage consumption over time
              </CardDescription>
            </CardHeader>
            <CardContent>
              <ResponsiveContainer width="100%" height={300}>
                <AreaChart data={storageData}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="date" />
                  <YAxis />
                  <Tooltip />
                  <Legend />
                  <Area
                    type="monotone"
                    dataKey="used"
                    stackId="1"
                    stroke="#10b981"
                    fill="#10b981"
                    name="Used (GB)"
                  />
                  <Area
                    type="monotone"
                    dataKey="quota"
                    stackId="2"
                    stroke="#e5e7eb"
                    fill="#e5e7eb"
                    name="Quota (GB)"
                  />
                </AreaChart>
              </ResponsiveContainer>
            </CardContent>
          </Card>
        </div>

        <div className="grid gap-6 md:grid-cols-2">
          {/* Cost Breakdown */}
          <Card>
            <CardHeader>
              <CardTitle>Cost Breakdown</CardTitle>
              <CardDescription>
                Monthly cost distribution by category
              </CardDescription>
            </CardHeader>
            <CardContent>
              <ResponsiveContainer width="100%" height={300}>
                <BarChart data={costData}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="category" />
                  <YAxis />
                  <Tooltip formatter={(value) => `$${value}`} />
                  <Bar dataKey="amount" fill="#3b82f6" />
                </BarChart>
              </ResponsiveContainer>
              <div className="mt-4 space-y-2">
                {costData.map((item) => (
                  <div key={item.category} className="flex items-center justify-between text-sm">
                    <span className="text-muted-foreground">{item.category}</span>
                    <span className="font-medium">${item.amount} ({item.percentage}%)</span>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>

          {/* Tenant Distribution */}
          <Card>
            <CardHeader>
              <CardTitle>Tenant Distribution</CardTitle>
              <CardDescription>
                Breakdown of tenants by status
              </CardDescription>
            </CardHeader>
            <CardContent>
              <ResponsiveContainer width="100%" height={300}>
                <PieChart>
                  <Pie
                    data={tenantDistribution}
                    cx="50%"
                    cy="50%"
                    labelLine={false}
                    label={(entry) => `${entry.status}: ${entry.count}`}
                    outerRadius={80}
                    fill="#8884d8"
                    dataKey="count"
                  >
                    {tenantDistribution.map((entry, index) => (
                      <Cell key={`cell-${index}`} fill={entry.color} />
                    ))}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
              <div className="mt-4 grid grid-cols-2 gap-4">
                {tenantDistribution.map((item) => (
                  <div key={item.status} className="flex items-center gap-2">
                    <div
                      className="w-3 h-3 rounded-full"
                      style={{ backgroundColor: item.color }}
                    />
                    <span className="text-sm">
                      {item.status}: <strong>{item.count}</strong>
                    </span>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>
        </div>

        {/* System Metrics */}
        <Card>
          <CardHeader>
            <CardTitle>System Health Metrics</CardTitle>
            <CardDescription>
              Real-time system performance indicators
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="grid gap-4 md:grid-cols-3">
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-sm font-medium">CPU Usage</span>
                  <span className="text-sm text-muted-foreground">
                    {systemMetrics.cpu_usage}%
                  </span>
                </div>
                <div className="w-full bg-gray-200 rounded-full h-2">
                  <div
                    className="bg-blue-600 h-2 rounded-full"
                    style={{ width: `${systemMetrics.cpu_usage}%` }}
                  />
                </div>
              </div>
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-sm font-medium">Memory Usage</span>
                  <span className="text-sm text-muted-foreground">
                    {systemMetrics.memory_usage}%
                  </span>
                </div>
                <div className="w-full bg-gray-200 rounded-full h-2">
                  <div
                    className="bg-green-600 h-2 rounded-full"
                    style={{ width: `${systemMetrics.memory_usage}%` }}
                  />
                </div>
              </div>
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-sm font-medium">Disk Usage</span>
                  <span className="text-sm text-muted-foreground">
                    {systemMetrics.disk_usage}%
                  </span>
                </div>
                <div className="w-full bg-gray-200 rounded-full h-2">
                  <div
                    className="bg-yellow-600 h-2 rounded-full"
                    style={{ width: `${systemMetrics.disk_usage}%` }}
                  />
                </div>
              </div>
            </div>
            <div className="grid gap-4 md:grid-cols-3 mt-6">
              <div className="flex items-center justify-between p-3 bg-muted rounded-lg">
                <div className="flex items-center gap-2">
                  <Globe className="h-4 w-4 text-muted-foreground" />
                  <span className="text-sm font-medium">Active Connections</span>
                </div>
                <span className="text-lg font-bold">{systemMetrics.active_connections}</span>
              </div>
              <div className="flex items-center justify-between p-3 bg-muted rounded-lg">
                <div className="flex items-center gap-2">
                  <TrendingUp className="h-4 w-4 text-muted-foreground" />
                  <span className="text-sm font-medium">Request Rate</span>
                </div>
                <span className="text-lg font-bold">{systemMetrics.request_rate}/s</span>
              </div>
              <div className="flex items-center justify-between p-3 bg-muted rounded-lg">
                <div className="flex items-center gap-2">
                  <Server className="h-4 w-4 text-muted-foreground" />
                  <span className="text-sm font-medium">Error Rate</span>
                </div>
                <span className="text-lg font-bold">{systemMetrics.error_rate}%</span>
              </div>
            </div>
          </CardContent>
        </Card>
      </LoadingState>
    </div>
  );
};

export default UsageAnalytics;
