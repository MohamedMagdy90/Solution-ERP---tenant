import { useEffect, useState } from 'react';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
// import { analyticsApi } from '@/services/api';
import { Building2, Users, Activity, CheckCircle } from 'lucide-react';

export function Dashboard() {
  const [stats, setStats] = useState({
    total_tenants: 12,
    active_users: 48,
    api_calls_today: 1250,
    uptime_percentage: 99.9
  });
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    loadDashboardStats();
  }, []);

  const loadDashboardStats = async () => {
    try {
      // const data = await analyticsApi.getOverview();
      // For now, using demo data
      setStats({
        total_tenants: 12,
        active_users: 48,
        api_calls_today: 1250,
        storage_used_gb: 324
      });
    } catch (error) {
      // Use demo data if API fails
    } finally {
      setLoading(false);
    }
  };

  const statCards = [
    { title: 'Total Tenants', value: stats.total_tenants, icon: Building2, color: 'text-blue-600' },
    { title: 'Active Users', value: stats.active_users, icon: Users, color: 'text-green-600' },
    { title: 'API Calls Today', value: stats.api_calls_today, icon: Activity, color: 'text-purple-600' },
    { title: 'System Health', value: `${stats.uptime_percentage}%`, icon: CheckCircle, color: 'text-emerald-600' }
  ];

  if (loading) {
    return <div className="flex items-center justify-center h-64">Loading...</div>;
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-bold">Dashboard</h1>
        <p className="text-muted-foreground">Monitor your tenant management system</p>
      </div>
      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
        {statCards.map((stat, index) => {
          const Icon = stat.icon;
          return (
            <Card key={index}>
              <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
                <CardTitle className="text-sm font-medium">{stat.title}</CardTitle>
                <Icon className={`h-4 w-4 ${stat.color}`} />
              </CardHeader>
              <CardContent>
                <div className="text-2xl font-bold">{stat.value}</div>
              </CardContent>
            </Card>
          );
        })}
      </div>
    </div>
  );
}
