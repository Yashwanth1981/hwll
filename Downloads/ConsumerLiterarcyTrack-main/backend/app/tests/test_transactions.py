import pytest
from httpx import AsyncClient

@pytest.mark.asyncio
async def test_upload_transactions_csv_and_round_ups(client: AsyncClient, auth_headers: dict):
    csv_content = (
        "Date,Amount,Category,Merchant,Type,Description\n"
        "2026-07-01,4.25,Dining,Starbucks,debit,Morning coffee\n"
        "2026-07-02,12.50,Groceries,Campus Store,debit,Snacks\n"
        "2026-07-03,100.00,Income,Tutoring,credit,Biweekly pay\n"
    )

    files = {
        "file": ("test_transactions.csv", csv_content.encode("utf-8"), "text/csv")
    }

    res = await client.post(
        "/api/transactions/upload",
        headers=auth_headers,
        files=files,
    )
    assert res.status_code == 201
    data = res.json()
    assert data["imported_count"] == 3
    assert data["round_ups_generated"] == 2
    # 4.25 -> 0.75 round-up, 12.50 -> 0.50 round-up => Total 1.25
    assert float(data["total_round_up_amount"]) == 1.25

    # Check transactions list
    tx_res = await client.get("/api/transactions", headers=auth_headers)
    assert tx_res.status_code == 200
    tx_data = tx_res.json()
    assert tx_data["total"] == 3

    # Check savings list for automatically created round-up savings
    sav_res = await client.get("/api/savings", headers=auth_headers)
    assert sav_res.status_code == 200
    sav_data = sav_res.json()
    assert sav_data["count"] == 2
    assert float(sav_data["total_amount"]) == 1.25
