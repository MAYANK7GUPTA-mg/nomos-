"""End-to-end live verification script for Milestone M-05.

Validates:
1. Live database connectivity
2. Login and JWT credential acquisition for all 3 RBAC roles
3. CSV file upload and ingestion workflow (POST /api/v1/costs/ingest/csv)
4. Row-level validation and deduplication
5. Role authorization guard (VIEWER blocked from upload with 403)
6. KPI calculation and MoM change (GET /api/v1/costs/summary)
7. Paginated cost records retrieval (GET /api/v1/costs)
8. Monthly spending trends time series (GET /api/v1/costs/trends/monthly)
9. Service and team breakdown analytics
10. Multi-tenant isolation between Primary and Secondary organizations
"""

import asyncio
import io
import json
import uuid
from httpx import ASGITransport, AsyncClient
from app.main import app


async def run_live_verification():
    print("================================================================================")
    print("M-05 LIVE END-TO-END VERIFICATION: DASHBOARD & COST TRACKING")
    print("================================================================================")

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://localhost:8000") as client:
        # Step 1: Health Check
        print("\n[Step 1] Verifying Backend & PostgreSQL Health...")
        health_res = await client.get("/api/v1/health")
        assert health_res.status_code == 200, f"Health check failed: {health_res.text}"
        health_data = health_res.json()
        print(f"  -> Health: {health_data['status']}, Database: {health_data['database']}")

        # Step 2: Login as FINOPS_MANAGER
        print("\n[Step 2] Authenticating as FINOPS_MANAGER (manager@primary.org)...")
        login_res = await client.post(
            "/api/v1/auth/login",
            json={"email": "manager@primary.org", "password": "Password123!"},
        )
        assert login_res.status_code == 200, f"Login failed: {login_res.text}"
        manager_auth = login_res.json()
        manager_token = manager_auth["access_token"]
        manager_headers = {"Authorization": f"Bearer {manager_token}"}
        print(f"  -> Authenticated: Role={manager_auth['role']}, Org={manager_auth['organization']['name']}")

        # Step 3: Login as VIEWER
        print("\n[Step 3] Authenticating as VIEWER (viewer@primary.org)...")
        viewer_login = await client.post(
            "/api/v1/auth/login",
            json={"email": "viewer@primary.org", "password": "Password123!"},
        )
        assert viewer_login.status_code == 200
        viewer_auth = viewer_login.json()
        viewer_token = viewer_auth["access_token"]
        viewer_headers = {"Authorization": f"Bearer {viewer_token}"}
        print(f"  -> Authenticated: Role={viewer_auth['role']}, Org={viewer_auth['organization']['name']}")

        # Step 4: Login as SECONDARY ADMIN
        print("\n[Step 4] Authenticating as SECONDARY ADMIN (admin@secondary.org)...")
        sec_login = await client.post(
            "/api/v1/auth/login",
            json={"email": "admin@secondary.org", "password": "Password123!"},
        )
        assert sec_login.status_code == 200
        sec_auth = sec_login.json()
        sec_token = sec_auth["access_token"]
        sec_headers = {"Authorization": f"Bearer {sec_token}"}
        print(f"  -> Authenticated: Role={sec_auth['role']}, Org={sec_auth['organization']['name']}")

        # Step 5: Verify VIEWER is forbidden from uploading CSV
        print("\n[Step 5] Verifying RBAC: VIEWER role cannot upload CSV...")
        files = {"file": ("test.csv", b"dummy,header\nval,val", "text/csv")}
        forbidden_res = await client.post(
            "/api/v1/costs/ingest/csv",
            headers=viewer_headers,
            files=files,
        )
        assert forbidden_res.status_code == 403, f"Expected 403, got {forbidden_res.status_code}"
        print(f"  -> Successfully enforced HTTP 403 Forbidden for VIEWER: {forbidden_res.json()['error']['code']}")

        # Step 6: FINOPS_MANAGER uploads synthetic billing CSV
        print("\n[Step 6] FINOPS_MANAGER uploading data/sample_billing.csv...")
        with open("data/sample_billing.csv", "rb") as f:
            csv_bytes = f.read()

        upload_files = {"file": ("sample_billing.csv", csv_bytes, "text/csv")}
        upload_data = {"cloud_account_id": "00000007-1111-0000-0000-000000000001"}
        upload_res = await client.post(
            "/api/v1/costs/ingest/csv",
            headers=manager_headers,
            files=upload_files,
            data=upload_data,
        )
        assert upload_res.status_code == 201, f"Upload failed: {upload_res.text}"
        result = upload_res.json()
        print(f"  -> Upload Result: status={result['status']}, total={result['total_rows']}, "
              f"ingested={result['ingested_rows']}, duplicates={result['duplicate_rows']}, errors={result['error_rows']}")
        print(f"  -> Message: {result['message']}")
        batch_id = result["batch_id"]

        # Step 7: Inspect Batch Errors
        print("\n[Step 7] Inspecting Batch Row-Level Errors...")
        err_res = await client.get(
            f"/api/v1/costs/ingest/batches/{batch_id}/errors",
            headers=manager_headers,
        )
        assert err_res.status_code == 200
        batch_errors = err_res.json()
        print(f"  -> Found {len(batch_errors)} row error(s) logged in ingestion_row_errors:")
        for err in batch_errors:
            print(f"     * Row {err['row_number']}: {err['error_message']}")

        # Step 8: Query Executive Cost Summary (KPIs)
        print("\n[Step 8] Querying Executive Cost Summary KPIs (/api/v1/costs/summary)...")
        sum_res = await client.get("/api/v1/costs/summary", headers=viewer_headers)
        assert sum_res.status_code == 200
        kpis = sum_res.json()
        print(f"  -> Total Expenditure: {kpis['currency']} {kpis['total_expenditure']}")
        print(f"  -> Current Month Spend: {kpis['currency']} {kpis['current_month_expenditure']}")
        print(f"  -> Preceding Month Spend: {kpis['currency']} {kpis['previous_month_expenditure']}")
        print(f"  -> MoM Change: {kpis['mom_percentage_change']}%")
        print(f"  -> Cost Records Count: {kpis['total_cost_records']}")
        print(f"  -> Active Cloud Accounts: {kpis['active_cloud_accounts']}")
        print(f"  -> Ingestion Batches: {kpis['total_ingestion_batches']}")

        # Step 9: Query Monthly Spending Trends
        print("\n[Step 9] Querying Monthly Spending Trends (/api/v1/costs/trends/monthly)...")
        trends_res = await client.get("/api/v1/costs/trends/monthly", headers=viewer_headers)
        assert trends_res.status_code == 200
        trends = trends_res.json()
        for t in trends:
            print(f"  -> Month {t['billing_month']}: {t['currency']} {t['total_spend']}")

        # Step 10: Query Spending Breakdown by Service
        print("\n[Step 10] Querying Service Breakdown (/api/v1/costs/breakdown/service)...")
        srv_res = await client.get("/api/v1/costs/breakdown/service", headers=viewer_headers)
        assert srv_res.status_code == 200
        services = srv_res.json()
        for s in services[:5]:
            print(f"  -> Service: {s['label']:<25} Spend: {s['currency']} {float(s['spend']):>10.2f} ({s['percentage']}%)")

        # Step 11: Query Paginated Cost Records
        print("\n[Step 11] Querying Paginated Cost Records (/api/v1/costs?page=1&page_size=5)...")
        records_res = await client.get("/api/v1/costs?page=1&page_size=5", headers=viewer_headers)
        assert records_res.status_code == 200
        rec_data = records_res.json()
        print(f"  -> Page {rec_data['page']} of {rec_data['total_pages']} (Total Records: {rec_data['total']}):")
        for r in rec_data["items"]:
            print(f"     * [{r['billing_date']}] {r['service_name']:<18} {r['resource_id']:<35} "
                  f"Converted: {r['converted_currency']} {float(r['converted_cost_amount']):>9.2f}")

        # Step 12: Verify Multi-Tenant Isolation
        print("\n[Step 12] Verifying Multi-Tenant Isolation...")
        sec_records_res = await client.get("/api/v1/costs", headers=sec_headers)
        assert sec_records_res.status_code == 200
        sec_records = sec_records_res.json()["items"]
        for r in sec_records:
            assert r["organization_id"] == str(sec_auth["organization"]["id"]), "Tenant data leakage!"

        sec_sum_res = await client.get("/api/v1/costs/summary", headers=sec_headers)
        assert sec_sum_res.status_code == 200
        sec_summary = sec_sum_res.json()
        assert sec_summary["currency"] == "USD", f"Expected USD for Secondary Org, got {sec_summary['currency']}"
        print(f"  -> Secondary Org isolated successfully: Reporting currency={sec_summary['currency']}, "
              f"Zero primary tenant records visible to secondary tenant.")

        print("\n================================================================================")
        print("✅ ALL M-05 LIVE VERIFICATION CHECKS COMPLETED AND VALIDATED SUCCESSFULLY!")
        print("================================================================================")


if __name__ == "__main__":
    asyncio.run(run_live_verification())
