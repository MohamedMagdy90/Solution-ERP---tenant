#!/usr/bin/env python3
"""
Production System Testing Script
Comprehensive test suite for validating all API endpoints and system functionality.
"""

import asyncio
import httpx
import json
import sys
import time
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, List
from pathlib import Path
import structlog
from rich.console import Console
from rich.table import Table
from rich.progress import Progress, SpinnerColumn, TextColumn

# Add parent directory to path
sys.path.append(str(Path(__file__).parent.parent))

from app.core.config import get_settings

# Configure structured logging
structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.dev.ConsoleRenderer()
    ],
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
    cache_logger_on_first_use=True,
)

logger = structlog.get_logger(__name__)
console = Console()


class ProductionSystemTester:
    """Comprehensive API testing suite for production validation."""

    def __init__(self):
        self.settings = get_settings()
        self.base_url = f"http://localhost:{self.settings.API_PORT}"
        self.access_token = None
        self.refresh_token = None
        self.tenant_id = None
        self.test_results = []
        self.client = httpx.AsyncClient(timeout=30.0)

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.client.aclose()

    def add_result(self, category: str, test: str, passed: bool, details: str = "", duration: float = 0):
        """Add a test result to the results list."""
        self.test_results.append({
            "category": category,
            "test": test,
            "passed": passed,
            "details": details,
            "duration": duration
        })

        # Log the result
        if passed:
            logger.info(f"✅ {category}: {test}", duration=f"{duration:.2f}s")
        else:
            logger.error(f"❌ {category}: {test} - {details}")

    async def test_health_endpoints(self):
        """Test all health check endpoints."""
        console.print("\n[bold blue]Testing Health Endpoints...[/bold blue]")

        endpoints = [
            ("/health", "Basic Health"),
            ("/health/ready", "Readiness Probe"),
            ("/health/live", "Liveness Probe"),
            ("/health/db", "Database Health"),
            ("/health/redis", "Redis Health")
        ]

        for endpoint, name in endpoints:
            start_time = time.time()
            try:
                response = await self.client.get(f"{self.base_url}{endpoint}")
                duration = time.time() - start_time

                if response.status_code == 200:
                    data = response.json()
                    self.add_result("Health", name, True, f"Status: {data.get('status', 'OK')}", duration)
                else:
                    self.add_result("Health", name, False, f"Status code: {response.status_code}", duration)

            except Exception as e:
                duration = time.time() - start_time
                self.add_result("Health", name, False, str(e), duration)

    async def test_authentication(self):
        """Test authentication endpoints."""
        console.print("\n[bold blue]Testing Authentication...[/bold blue]")

        # Test login
        start_time = time.time()
        try:
            response = await self.client.post(
                f"{self.base_url}/api/v1/auth/login",
                data={
                    "username": self.settings.SUPER_ADMIN_EMAIL,
                    "password": self.settings.SUPER_ADMIN_PASSWORD,
                    "grant_type": "password"
                }
            )
            duration = time.time() - start_time

            if response.status_code == 200:
                data = response.json()
                self.access_token = data["access_token"]
                self.refresh_token = data.get("refresh_token")
                self.add_result("Authentication", "Login", True, "Tokens received", duration)

                # Test token info
                await self.test_token_info()

                # Test refresh token
                if self.refresh_token:
                    await self.test_refresh_token()

            else:
                self.add_result("Authentication", "Login", False, f"Status: {response.status_code}", duration)

        except Exception as e:
            duration = time.time() - start_time
            self.add_result("Authentication", "Login", False, str(e), duration)

    async def test_token_info(self):
        """Test token info endpoint."""
        start_time = time.time()
        try:
            response = await self.client.get(
                f"{self.base_url}/api/v1/auth/me",
                headers={"Authorization": f"Bearer {self.access_token}"}
            )
            duration = time.time() - start_time

            if response.status_code == 200:
                data = response.json()
                self.add_result("Authentication", "Token Info", True, f"User: {data.get('email')}", duration)
            else:
                self.add_result("Authentication", "Token Info", False, f"Status: {response.status_code}", duration)

        except Exception as e:
            duration = time.time() - start_time
            self.add_result("Authentication", "Token Info", False, str(e), duration)

    async def test_refresh_token(self):
        """Test token refresh."""
        start_time = time.time()
        try:
            response = await self.client.post(
                f"{self.base_url}/api/v1/auth/refresh",
                json={"refresh_token": self.refresh_token}
            )
            duration = time.time() - start_time

            if response.status_code == 200:
                data = response.json()
                self.access_token = data["access_token"]
                self.add_result("Authentication", "Refresh Token", True, "New token received", duration)
            else:
                self.add_result("Authentication", "Refresh Token", False, f"Status: {response.status_code}", duration)

        except Exception as e:
            duration = time.time() - start_time
            self.add_result("Authentication", "Refresh Token", False, str(e), duration)

    async def test_tenant_management(self):
        """Test tenant management endpoints."""
        console.print("\n[bold blue]Testing Tenant Management...[/bold blue]")

        if not self.access_token:
            self.add_result("Tenant Management", "All Tests", False, "No authentication token")
            return

        headers = {"Authorization": f"Bearer {self.access_token}"}

        # Create test tenant
        test_tenant_data = {
            "tenant_code": f"TEST{int(time.time())}",
            "company_name": "Test Company",
            "subdomain": f"test-{int(time.time())}",
            "company_email": "test@example.com",
            "company_phone": "+1-555-0123",
            "admin_name": "Test Admin",
            "admin_email": "admin@test.example.com",
            "subscription_plan": "trial",
            "billing_cycle": "monthly",
            "currency": "USD",
            "timezone": "UTC",
            "country": "US"
        }

        # Test create tenant
        start_time = time.time()
        try:
            response = await self.client.post(
                f"{self.base_url}/api/v1/tenants",
                json=test_tenant_data,
                headers=headers
            )
            duration = time.time() - start_time

            if response.status_code in [200, 201]:
                data = response.json()
                self.tenant_id = data["id"]
                self.add_result("Tenant Management", "Create Tenant", True, f"ID: {self.tenant_id}", duration)

                # Test other tenant operations
                await self.test_get_tenant(headers)
                await self.test_list_tenants(headers)
                await self.test_update_tenant(headers)
                await self.test_tenant_statistics(headers)
                await self.test_suspend_tenant(headers)
                await self.test_activate_tenant(headers)

            else:
                self.add_result("Tenant Management", "Create Tenant", False, f"Status: {response.status_code}", duration)

        except Exception as e:
            duration = time.time() - start_time
            self.add_result("Tenant Management", "Create Tenant", False, str(e), duration)

    async def test_get_tenant(self, headers):
        """Test getting tenant details."""
        if not self.tenant_id:
            return

        start_time = time.time()
        try:
            response = await self.client.get(
                f"{self.base_url}/api/v1/tenants/{self.tenant_id}",
                headers=headers
            )
            duration = time.time() - start_time

            if response.status_code == 200:
                self.add_result("Tenant Management", "Get Tenant", True, "", duration)
            else:
                self.add_result("Tenant Management", "Get Tenant", False, f"Status: {response.status_code}", duration)

        except Exception as e:
            duration = time.time() - start_time
            self.add_result("Tenant Management", "Get Tenant", False, str(e), duration)

    async def test_list_tenants(self, headers):
        """Test listing tenants."""
        start_time = time.time()
        try:
            response = await self.client.get(
                f"{self.base_url}/api/v1/tenants?limit=10",
                headers=headers
            )
            duration = time.time() - start_time

            if response.status_code == 200:
                data = response.json()
                count = len(data.get("items", []))
                self.add_result("Tenant Management", "List Tenants", True, f"Count: {count}", duration)
            else:
                self.add_result("Tenant Management", "List Tenants", False, f"Status: {response.status_code}", duration)

        except Exception as e:
            duration = time.time() - start_time
            self.add_result("Tenant Management", "List Tenants", False, str(e), duration)

    async def test_update_tenant(self, headers):
        """Test updating tenant."""
        if not self.tenant_id:
            return

        start_time = time.time()
        try:
            response = await self.client.patch(
                f"{self.base_url}/api/v1/tenants/{self.tenant_id}",
                json={"company_name": "Updated Test Company"},
                headers=headers
            )
            duration = time.time() - start_time

            if response.status_code == 200:
                self.add_result("Tenant Management", "Update Tenant", True, "", duration)
            else:
                self.add_result("Tenant Management", "Update Tenant", False, f"Status: {response.status_code}", duration)

        except Exception as e:
            duration = time.time() - start_time
            self.add_result("Tenant Management", "Update Tenant", False, str(e), duration)

    async def test_tenant_statistics(self, headers):
        """Test tenant statistics endpoint."""
        if not self.tenant_id:
            return

        start_time = time.time()
        try:
            response = await self.client.get(
                f"{self.base_url}/api/v1/tenants/{self.tenant_id}/statistics",
                headers=headers
            )
            duration = time.time() - start_time

            if response.status_code == 200:
                self.add_result("Tenant Management", "Tenant Statistics", True, "", duration)
            else:
                self.add_result("Tenant Management", "Tenant Statistics", False, f"Status: {response.status_code}", duration)

        except Exception as e:
            duration = time.time() - start_time
            self.add_result("Tenant Management", "Tenant Statistics", False, str(e), duration)

    async def test_suspend_tenant(self, headers):
        """Test suspending tenant."""
        if not self.tenant_id:
            return

        start_time = time.time()
        try:
            response = await self.client.post(
                f"{self.base_url}/api/v1/tenants/{self.tenant_id}/suspend",
                json={"reason": "Testing suspension"},
                headers=headers
            )
            duration = time.time() - start_time

            if response.status_code == 200:
                self.add_result("Tenant Management", "Suspend Tenant", True, "", duration)
            else:
                self.add_result("Tenant Management", "Suspend Tenant", False, f"Status: {response.status_code}", duration)

        except Exception as e:
            duration = time.time() - start_time
            self.add_result("Tenant Management", "Suspend Tenant", False, str(e), duration)

    async def test_activate_tenant(self, headers):
        """Test activating tenant."""
        if not self.tenant_id:
            return

        start_time = time.time()
        try:
            response = await self.client.post(
                f"{self.base_url}/api/v1/tenants/{self.tenant_id}/activate",
                headers=headers
            )
            duration = time.time() - start_time

            if response.status_code == 200:
                self.add_result("Tenant Management", "Activate Tenant", True, "", duration)
            else:
                self.add_result("Tenant Management", "Activate Tenant", False, f"Status: {response.status_code}", duration)

        except Exception as e:
            duration = time.time() - start_time
            self.add_result("Tenant Management", "Activate Tenant", False, str(e), duration)

    async def test_usage_tracking(self):
        """Test usage tracking endpoints."""
        console.print("\n[bold blue]Testing Usage Tracking...[/bold blue]")

        if not self.access_token or not self.tenant_id:
            self.add_result("Usage Tracking", "All Tests", False, "No authentication or tenant")
            return

        headers = {"Authorization": f"Bearer {self.access_token}"}

        # Test get usage
        start_time = time.time()
        try:
            response = await self.client.get(
                f"{self.base_url}/api/v1/tenants/{self.tenant_id}/usage",
                headers=headers
            )
            duration = time.time() - start_time

            if response.status_code == 200:
                self.add_result("Usage Tracking", "Get Usage", True, "", duration)
            else:
                self.add_result("Usage Tracking", "Get Usage", False, f"Status: {response.status_code}", duration)

        except Exception as e:
            duration = time.time() - start_time
            self.add_result("Usage Tracking", "Get Usage", False, str(e), duration)

        # Test track usage
        start_time = time.time()
        try:
            response = await self.client.post(
                f"{self.base_url}/api/v1/tenants/{self.tenant_id}/usage/track",
                json={
                    "metric_type": "api_calls",
                    "value": 1,
                    "metadata": {"endpoint": "/test"}
                },
                headers=headers
            )
            duration = time.time() - start_time

            if response.status_code == 200:
                self.add_result("Usage Tracking", "Track Usage", True, "", duration)
            else:
                self.add_result("Usage Tracking", "Track Usage", False, f"Status: {response.status_code}", duration)

        except Exception as e:
            duration = time.time() - start_time
            self.add_result("Usage Tracking", "Track Usage", False, str(e), duration)

    async def test_admin_dashboard(self):
        """Test admin dashboard endpoints."""
        console.print("\n[bold blue]Testing Admin Dashboard...[/bold blue]")

        if not self.access_token:
            self.add_result("Admin Dashboard", "All Tests", False, "No authentication token")
            return

        headers = {"Authorization": f"Bearer {self.access_token}"}

        endpoints = [
            ("/api/v1/admin/dashboard", "Dashboard Stats"),
            ("/api/v1/admin/health", "System Health"),
            ("/api/v1/admin/audit-logs?limit=10", "Audit Logs"),
            ("/api/v1/admin/alerts", "System Alerts")
        ]

        for endpoint, name in endpoints:
            start_time = time.time()
            try:
                response = await self.client.get(f"{self.base_url}{endpoint}", headers=headers)
                duration = time.time() - start_time

                if response.status_code == 200:
                    self.add_result("Admin Dashboard", name, True, "", duration)
                else:
                    self.add_result("Admin Dashboard", name, False, f"Status: {response.status_code}", duration)

            except Exception as e:
                duration = time.time() - start_time
                self.add_result("Admin Dashboard", name, False, str(e), duration)

    async def test_rate_limiting(self):
        """Test rate limiting functionality."""
        console.print("\n[bold blue]Testing Rate Limiting...[/bold blue]")

        # Make rapid requests to trigger rate limit
        endpoint = f"{self.base_url}/health"
        requests_made = 0
        rate_limited = False

        start_time = time.time()
        for _ in range(100):  # Try to exceed rate limit
            try:
                response = await self.client.get(endpoint)
                requests_made += 1

                if response.status_code == 429:  # Too Many Requests
                    rate_limited = True
                    break

            except Exception:
                break

        duration = time.time() - start_time

        if rate_limited:
            self.add_result("Security", "Rate Limiting", True, f"Limited after {requests_made} requests", duration)
        else:
            self.add_result("Security", "Rate Limiting", False, f"No rate limit after {requests_made} requests", duration)

    async def test_security_headers(self):
        """Test security headers."""
        console.print("\n[bold blue]Testing Security Headers...[/bold blue]")

        start_time = time.time()
        try:
            response = await self.client.get(f"{self.base_url}/health")
            duration = time.time() - start_time

            required_headers = [
                "X-Content-Type-Options",
                "X-Frame-Options",
                "X-XSS-Protection",
                "Strict-Transport-Security"
            ]

            missing_headers = []
            for header in required_headers:
                if header not in response.headers:
                    missing_headers.append(header)

            if not missing_headers:
                self.add_result("Security", "Security Headers", True, "All required headers present", duration)
            else:
                self.add_result("Security", "Security Headers", False, f"Missing: {', '.join(missing_headers)}", duration)

        except Exception as e:
            duration = time.time() - start_time
            self.add_result("Security", "Security Headers", False, str(e), duration)

    async def cleanup_test_data(self):
        """Clean up test tenant if created."""
        if self.tenant_id and self.access_token:
            try:
                headers = {"Authorization": f"Bearer {self.access_token}"}
                await self.client.delete(
                    f"{self.base_url}/api/v1/tenants/{self.tenant_id}",
                    headers=headers
                )
                logger.info(f"Cleaned up test tenant: {self.tenant_id}")
            except Exception as e:
                logger.warning(f"Could not clean up test tenant: {e}")

    def generate_report(self):
        """Generate and display test report."""
        console.print("\n" + "=" * 80)
        console.print("[bold green]TEST RESULTS SUMMARY[/bold green]")
        console.print("=" * 80 + "\n")

        # Group results by category
        categories = {}
        for result in self.test_results:
            category = result["category"]
            if category not in categories:
                categories[category] = {"passed": 0, "failed": 0, "tests": []}

            if result["passed"]:
                categories[category]["passed"] += 1
            else:
                categories[category]["failed"] += 1
            categories[category]["tests"].append(result)

        # Create summary table
        table = Table(title="Test Results by Category")
        table.add_column("Category", style="cyan")
        table.add_column("Passed", style="green")
        table.add_column("Failed", style="red")
        table.add_column("Total")
        table.add_column("Pass Rate", style="bold")

        total_passed = 0
        total_failed = 0

        for category, stats in categories.items():
            passed = stats["passed"]
            failed = stats["failed"]
            total = passed + failed
            pass_rate = f"{(passed/total)*100:.1f}%" if total > 0 else "N/A"

            table.add_row(category, str(passed), str(failed), str(total), pass_rate)

            total_passed += passed
            total_failed += failed

        # Add total row
        table.add_row(
            "[bold]TOTAL[/bold]",
            f"[bold green]{total_passed}[/bold green]",
            f"[bold red]{total_failed}[/bold red]",
            f"[bold]{total_passed + total_failed}[/bold]",
            f"[bold]{(total_passed/(total_passed + total_failed))*100:.1f}%[/bold]" if (total_passed + total_failed) > 0 else "N/A"
        )

        console.print(table)

        # Show failed tests details
        if total_failed > 0:
            console.print("\n[bold red]Failed Tests Details:[/bold red]")
            for category, stats in categories.items():
                failed_tests = [t for t in stats["tests"] if not t["passed"]]
                if failed_tests:
                    console.print(f"\n[yellow]{category}:[/yellow]")
                    for test in failed_tests:
                        console.print(f"  ❌ {test['test']}: {test['details']}")

        # Calculate overall score
        total_tests = total_passed + total_failed
        if total_tests > 0:
            score = (total_passed / total_tests) * 100

            console.print("\n" + "=" * 80)
            if score == 100:
                console.print("[bold green]✅ PERFECT SCORE! All tests passed![/bold green]")
            elif score >= 90:
                console.print(f"[bold green]✅ EXCELLENT: {score:.1f}% tests passed[/bold green]")
            elif score >= 75:
                console.print(f"[bold yellow]⚠️  GOOD: {score:.1f}% tests passed[/bold yellow]")
            else:
                console.print(f"[bold red]❌ NEEDS ATTENTION: {score:.1f}% tests passed[/bold red]")
            console.print("=" * 80)

        return total_failed == 0

    async def run_all_tests(self):
        """Run all test suites."""
        console.print("\n" + "=" * 80)
        console.print("[bold cyan]PRODUCTION SYSTEM TESTING[/bold cyan]")
        console.print(f"Target: {self.base_url}")
        console.print(f"Environment: {self.settings.ENVIRONMENT}")
        console.print("=" * 80)

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console
        ) as progress:

            task = progress.add_task("[cyan]Running tests...", total=None)

            # Run all test suites
            await self.test_health_endpoints()
            await self.test_authentication()
            await self.test_tenant_management()
            await self.test_usage_tracking()
            await self.test_admin_dashboard()
            await self.test_rate_limiting()
            await self.test_security_headers()

            # Clean up
            await self.cleanup_test_data()

            progress.stop()

        # Generate report
        all_passed = self.generate_report()

        return all_passed


async def main():
    """Main entry point for testing."""
    async with ProductionSystemTester() as tester:
        try:
            all_passed = await tester.run_all_tests()

            if all_passed:
                console.print("\n[bold green]✅ System is production ready![/bold green]")
                sys.exit(0)
            else:
                console.print("\n[bold red]❌ System needs attention before production deployment[/bold red]")
                sys.exit(1)

        except Exception as e:
            console.print(f"\n[bold red]Fatal error during testing: {e}[/bold red]")
            sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
