#!/usr/bin/env python3
"""
Comprehensive test script for the Tenant Management System.
Tests all implemented endpoints and features.
"""

import asyncio
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Optional
import uuid

# Add parent directory to path
sys.path.append(str(Path(__file__).parent.parent))

import httpx
from rich.console import Console
from rich.table import Table
from rich.progress import track
import click

console = Console()

# Test configuration
BASE_URL = "http://localhost:8000"
TEST_ADMIN_EMAIL = "admin@erp-platform.com"
TEST_ADMIN_PASSWORD = "SuperAdmin@2025#Secure"


class TenantManagementTester:
    """Comprehensive system tester."""

    def __init__(self, base_url: str = BASE_URL):
        self.base_url = base_url
        self.client = httpx.AsyncClient(base_url=base_url, timeout=30.0)
        self.access_token: Optional[str] = None
        self.refresh_token: Optional[str] = None
        self.test_tenant_id: Optional[str] = None
        self.results = []

    async def close(self):
        """Close HTTP client."""
        await self.client.aclose()

    def _log_result(self, test_name: str, passed: bool, message: str = ""):
        """Log test result."""
        self.results.append({
            "test": test_name,
            "passed": passed,
            "message": message
        })

        if passed:
            console.print(f"✅ {test_name}", style="green")
        else:
            console.print(f"❌ {test_name}: {message}", style="red")

    async def test_health_endpoints(self):
        """Test health check endpoints."""
        console.print("\n[bold cyan]Testing Health Endpoints...[/bold cyan]")

        # Test basic health
        try:
            response = await self.client.get("/health")
            if response.status_code == 200:
                data = response.json()
                self._log_result("Basic health check", True, f"Status: {data.get('status')}")
            else:
                self._log_result("Basic health check", False, f"Status code: {response.status_code}")
        except Exception as e:
            self._log_result("Basic health check", False, str(e))

        # Test readiness
        try:
            response = await self.client.get("/health/ready")
            if response.status_code == 200:
                data = response.json()
                self._log_result("Readiness check", True, f"Status: {data.get('status')}")
            else:
                self._log_result("Readiness check", False, f"Status code: {response.status_code}")
        except Exception as e:
            self._log_result("Readiness check", False, str(e))

        # Test liveness
        try:
            response = await self.client.get("/health/live")
            if response.status_code == 200:
                self._log_result("Liveness check", True)
            else:
                self._log_result("Liveness check", False, f"Status code: {response.status_code}")
        except Exception as e:
            self._log_result("Liveness check", False, str(e))

    async def test_authentication(self):
        """Test authentication endpoints."""
        console.print("\n[bold cyan]Testing Authentication...[/bold cyan]")

        # Test login
        try:
            response = await self.client.post(
                "/api/v1/auth/login",
                data={
                    "username": TEST_ADMIN_EMAIL,
                    "password": TEST_ADMIN_PASSWORD
                }
            )

            if response.status_code == 200:
                data = response.json()
                self.access_token = data.get("access_token")
                self.refresh_token = data.get("refresh_token")
                self._log_result("Admin login", True, "Tokens received")

                # Set authorization header for future requests
                self.client.headers["Authorization"] = f"Bearer {self.access_token}"
            else:
                self._log_result("Admin login", False, f"Status code: {response.status_code}")
                console.print(f"Response: {response.text}", style="yellow")
        except Exception as e:
            self._log_result("Admin login", False, str(e))
            return False

        # Test get current user
        try:
            response = await self.client.get("/api/v1/auth/me")
            if response.status_code == 200:
                data = response.json()
                self._log_result("Get current user", True, f"User: {data.get('email')}")
            else:
                self._log_result("Get current user", False, f"Status code: {response.status_code}")
        except Exception as e:
            self._log_result("Get current user", False, str(e))

        # Test token refresh
        try:
            response = await self.client.post(
                "/api/v1/auth/refresh",
                json={"refresh_token": self.refresh_token}
            )
            if response.status_code == 200:
                data = response.json()
                self.access_token = data.get("access_token")
                self.client.headers["Authorization"] = f"Bearer {self.access_token}"
                self._log_result("Token refresh", True)
            else:
                self._log_result("Token refresh", False, f"Status code: {response.status_code}")
        except Exception as e:
            self._log_result("Token refresh", False, str(e))

        return True

    async def test_tenant_management(self):
        """Test tenant CRUD operations."""
        console.print("\n[bold cyan]Testing Tenant Management...[/bold cyan]")

        # Create a test tenant
        test_tenant_data = {
            "company_name": f"Test Company {datetime.now().strftime('%Y%m%d_%H%M%S')}",
            "subdomain": f"test{uuid.uuid4().hex[:8]}",
            "company_email": f"test{uuid.uuid4().hex[:8]}@example.com",
            "company_phone": "+1-555-0123",
            "admin_name": "Test Admin",
            "admin_email": f"admin{uuid.uuid4().hex[:8]}@example.com",
            "subscription_plan": "trial",
            "billing_cycle": "monthly"
        }

        try:
            response = await self.client.post(
                "/api/v1/tenants",
                json=test_tenant_data
            )

            if response.status_code == 201:
                data = response.json()
                self.test_tenant_id = data.get("id")
                self._log_result("Create tenant", True, f"ID: {self.test_tenant_id}")
            else:
                self._log_result("Create tenant", False, f"Status code: {response.status_code}")
                console.print(f"Response: {response.text}", style="yellow")
        except Exception as e:
            self._log_result("Create tenant", False, str(e))

        # List tenants
        try:
            response = await self.client.get("/api/v1/tenants?page=1&size=10")
            if response.status_code == 200:
                data = response.json()
                self._log_result("List tenants", True, f"Count: {len(data.get('items', []))}")
            else:
                self._log_result("List tenants", False, f"Status code: {response.status_code}")
        except Exception as e:
            self._log_result("List tenants", False, str(e))

        # Get tenant details
        if self.test_tenant_id:
            try:
                response = await self.client.get(f"/api/v1/tenants/{self.test_tenant_id}")
                if response.status_code == 200:
                    data = response.json()
                    self._log_result("Get tenant details", True, f"Company: {data.get('company_name')}")
                else:
                    self._log_result("Get tenant details", False, f"Status code: {response.status_code}")
            except Exception as e:
                self._log_result("Get tenant details", False, str(e))

            # Update tenant
            try:
                response = await self.client.patch(
                    f"/api/v1/tenants/{self.test_tenant_id}",
                    json={"company_phone": "+1-555-9999"}
                )
                if response.status_code == 200:
                    self._log_result("Update tenant", True)
                else:
                    self._log_result("Update tenant", False, f"Status code: {response.status_code}")
            except Exception as e:
                self._log_result("Update tenant", False, str(e))

            # Get tenant stats
            try:
                response = await self.client.get(f"/api/v1/tenants/{self.test_tenant_id}/stats")
                if response.status_code == 200:
                    self._log_result("Get tenant stats", True)
                else:
                    self._log_result("Get tenant stats", False, f"Status code: {response.status_code}")
            except Exception as e:
                self._log_result("Get tenant stats", False, str(e))

            # Suspend tenant
            try:
                response = await self.client.post(
                    f"/api/v1/tenants/{self.test_tenant_id}/suspend",
                    json={"reason": "Testing suspension"}
                )
                if response.status_code == 200:
                    self._log_result("Suspend tenant", True)
                else:
                    self._log_result("Suspend tenant", False, f"Status code: {response.status_code}")
            except Exception as e:
                self._log_result("Suspend tenant", False, str(e))

            # Activate tenant
            try:
                response = await self.client.post(f"/api/v1/tenants/{self.test_tenant_id}/activate")
                if response.status_code == 200:
                    self._log_result("Activate tenant", True)
                else:
                    self._log_result("Activate tenant", False, f"Status code: {response.status_code}")
            except Exception as e:
                self._log_result("Activate tenant", False, str(e))

    async def test_usage_tracking(self):
        """Test usage tracking endpoints."""
        console.print("\n[bold cyan]Testing Usage Tracking...[/bold cyan]")

        if not self.test_tenant_id:
            self._log_result("Usage tracking", False, "No test tenant available")
            return

        # Get current usage
        try:
            response = await self.client.get(f"/api/v1/tenants/{self.test_tenant_id}/usage")
            if response.status_code == 200:
                data = response.json()
                self._log_result("Get current usage", True, f"Month: {data.get('month')}")
            else:
                self._log_result("Get current usage", False, f"Status code: {response.status_code}")
        except Exception as e:
            self._log_result("Get current usage", False, str(e))

        # Track usage event
        try:
            response = await self.client.post(
                f"/api/v1/tenants/{self.test_tenant_id}/usage/track",
                json={
                    "event_type": "api_call",
                    "quantity": 10
                }
            )
            if response.status_code == 200:
                self._log_result("Track usage event", True)
            else:
                self._log_result("Track usage event", False, f"Status code: {response.status_code}")
        except Exception as e:
            self._log_result("Track usage event", False, str(e))

        # Get usage history
        try:
            today = datetime.now().date()
            start_date = (today - timedelta(days=30)).isoformat()
            end_date = today.isoformat()

            response = await self.client.get(
                f"/api/v1/tenants/{self.test_tenant_id}/usage/history",
                params={"start_date": start_date, "end_date": end_date}
            )
            if response.status_code == 200:
                self._log_result("Get usage history", True)
            else:
                self._log_result("Get usage history", False, f"Status code: {response.status_code}")
        except Exception as e:
            self._log_result("Get usage history", False, str(e))

        # Check usage limits
        try:
            response = await self.client.get(f"/api/v1/tenants/{self.test_tenant_id}/usage/limits")
            if response.status_code == 200:
                data = response.json()
                self._log_result("Check usage limits", True, f"Limits OK: {data.get('limits_ok')}")
            else:
                self._log_result("Check usage limits", False, f"Status code: {response.status_code}")
        except Exception as e:
            self._log_result("Check usage limits", False, str(e))

    async def test_admin_dashboard(self):
        """Test admin dashboard endpoints."""
        console.print("\n[bold cyan]Testing Admin Dashboard...[/bold cyan]")

        # Get dashboard stats
        try:
            response = await self.client.get("/api/v1/admin/dashboard/stats")
            if response.status_code == 200:
                data = response.json()
                self._log_result("Dashboard stats", True, f"Total tenants: {data.get('total_tenants')}")
            else:
                self._log_result("Dashboard stats", False, f"Status code: {response.status_code}")
        except Exception as e:
            self._log_result("Dashboard stats", False, str(e))

        # Get revenue metrics
        try:
            response = await self.client.get("/api/v1/admin/dashboard/revenue")
            if response.status_code == 200:
                data = response.json()
                self._log_result("Revenue metrics", True, f"MRR: ${data.get('mrr', 0):.2f}")
            else:
                self._log_result("Revenue metrics", False, f"Status code: {response.status_code}")
        except Exception as e:
            self._log_result("Revenue metrics", False, str(e))

        # Get growth metrics
        try:
            response = await self.client.get("/api/v1/admin/dashboard/growth?days=30")
            if response.status_code == 200:
                data = response.json()
                self._log_result("Growth metrics", True, f"Growth rate: {data.get('growth_rate', 0):.1f}%")
            else:
                self._log_result("Growth metrics", False, f"Status code: {response.status_code}")
        except Exception as e:
            self._log_result("Growth metrics", False, str(e))

        # Get system health
        try:
            response = await self.client.get("/api/v1/admin/system/health")
            if response.status_code == 200:
                data = response.json()
                self._log_result("System health", True, f"Status: {data.get('status')}")
            else:
                self._log_result("System health", False, f"Status code: {response.status_code}")
        except Exception as e:
            self._log_result("System health", False, str(e))

        # Get audit logs
        try:
            response = await self.client.get("/api/v1/admin/audit-logs?days=7&page=1&size=10")
            if response.status_code == 200:
                data = response.json()
                self._log_result("Audit logs", True, f"Logs retrieved: {len(data)}")
            else:
                self._log_result("Audit logs", False, f"Status code: {response.status_code}")
        except Exception as e:
            self._log_result("Audit logs", False, str(e))

        # Get system alerts
        try:
            response = await self.client.get("/api/v1/admin/alerts")
            if response.status_code == 200:
                data = response.json()
                self._log_result("System alerts", True, f"Active alerts: {len(data)}")
            else:
                self._log_result("System alerts", False, f"Status code: {response.status_code}")
        except Exception as e:
            self._log_result("System alerts", False, str(e))

    async def cleanup(self):
        """Clean up test data."""
        console.print("\n[bold cyan]Cleaning up...[/bold cyan]")

        if self.test_tenant_id:
            try:
                response = await self.client.delete(f"/api/v1/tenants/{self.test_tenant_id}")
                if response.status_code == 204:
                    self._log_result("Delete test tenant", True)
                else:
                    self._log_result("Delete test tenant", False, f"Status code: {response.status_code}")
            except Exception as e:
                self._log_result("Delete test tenant", False, str(e))

    def print_summary(self):
        """Print test summary."""
        console.print("\n[bold cyan]Test Summary[/bold cyan]")

        table = Table(title="Test Results")
        table.add_column("Test", style="cyan")
        table.add_column("Result", style="green")
        table.add_column("Message", style="yellow")

        passed_count = 0
        failed_count = 0

        for result in self.results:
            status = "✅ PASSED" if result["passed"] else "❌ FAILED"
            style = "green" if result["passed"] else "red"
            table.add_row(
                result["test"],
                f"[{style}]{status}[/{style}]",
                result["message"]
            )

            if result["passed"]:
                passed_count += 1
            else:
                failed_count += 1

        console.print(table)

        console.print(f"\n[bold]Total Tests: {len(self.results)}[/bold]")
        console.print(f"[green]Passed: {passed_count}[/green]")
        console.print(f"[red]Failed: {failed_count}[/red]")

        if failed_count == 0:
            console.print("\n[bold green]🎉 All tests passed![/bold green]")
        else:
            console.print(f"\n[bold red]⚠️  {failed_count} tests failed[/bold red]")

        return failed_count == 0


async def main():
    """Run all tests."""
    console.print("[bold magenta]Tenant Management System - Comprehensive Test Suite[/bold magenta]")
    console.print("=" * 60)

    tester = TenantManagementTester()

    try:
        # Check if API is running
        console.print("\n[bold]Checking API availability...[/bold]")
        try:
            response = await tester.client.get("/health")
            if response.status_code != 200:
                console.print("[red]❌ API is not responding. Please start the API first.[/red]")
                console.print("\nRun: [cyan]docker-compose up api[/cyan]")
                return
        except Exception as e:
            console.print(f"[red]❌ Cannot connect to API: {e}[/red]")
            console.print("\nMake sure the API is running on http://localhost:8000")
            return

        console.print("[green]✅ API is running[/green]")

        # Run all tests
        await tester.test_health_endpoints()

        # Authentication is required for other tests
        if await tester.test_authentication():
            await tester.test_tenant_management()
            await tester.test_usage_tracking()
            await tester.test_admin_dashboard()
            await tester.cleanup()
        else:
            console.print("\n[red]Authentication failed. Cannot continue with tests.[/red]")
            console.print("Please check:")
            console.print("1. Database is initialized with super admin")
            console.print("2. Credentials in .env match test credentials")

        # Print summary
        success = tester.print_summary()

        if success:
            console.print("\n[bold green]✅ System is fully operational![/bold green]")
        else:
            console.print("\n[bold yellow]⚠️  Some issues need attention[/bold yellow]")

    finally:
        await tester.close()


@click.command()
@click.option('--url', default=BASE_URL, help='API base URL')
@click.option('--email', default=TEST_ADMIN_EMAIL, help='Admin email')
@click.option('--password', default=TEST_ADMIN_PASSWORD, help='Admin password')
def run_tests(url, email, password):
    """Run comprehensive system tests."""
    global BASE_URL, TEST_ADMIN_EMAIL, TEST_ADMIN_PASSWORD
    BASE_URL = url
    TEST_ADMIN_EMAIL = email
    TEST_ADMIN_PASSWORD = password

    asyncio.run(main())


if __name__ == "__main__":
    run_tests()
