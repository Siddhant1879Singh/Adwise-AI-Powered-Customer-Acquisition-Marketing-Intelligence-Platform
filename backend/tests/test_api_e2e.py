import io


def _register_and_auth(client, email: str, password: str = "StrongPass123!"):
    r = client.post("/api/v1/auth/register", json={
        "email": email,
        "full_name": "Test Marketer",
        "password": password,
    })
    assert r.status_code == 201, r.text
    token = r.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_auth_workspace_isolation_and_upload_security(client):
    h1 = _register_and_auth(client, "alice@example.com")
    h2 = _register_and_auth(client, "bob@example.com")

    # Create workspace as Alice
    ws_resp = client.post("/api/v1/workspaces", headers=h1, json={
        "name": "Alice Growth",
        "currency": "USD",
    })
    assert ws_resp.status_code == 201
    ws_id = ws_resp.json()["id"]

    # Bob cannot access Alice's workspace
    forbidden = client.get(f"/api/v1/workspaces/{ws_id}", headers=h2)
    assert forbidden.status_code == 403

    # Reject non-CSV file upload
    bad_upload = client.post(
        "/api/v1/datasets/upload",
        headers=h1,
        data={"workspace_id": ws_id},
        files={"file": ("malware.exe", b"MZ...", "application/octet-stream")},
    )
    assert bad_upload.status_code == 400


def test_end_to_end_workflow(client):
    headers = _register_and_auth(client, "e2e@example.com")

    # 1. Create workspace
    ws = client.post("/api/v1/workspaces", headers=headers, json={
        "name": "E2E Marketing",
        "currency": "USD",
    }).json()
    ws_id = ws["id"]

    # 2. Upload real CSV with non-standard column names (35 days for ML training)
    rows = ["Day,Campaign,Platform,Impr,Clicks,Leads,Conv,Ad Cost,Sales,Buyers"]
    for d in range(1, 36):
        day = f"2026-01-{d:02d}" if d <= 31 else f"2026-02-{d - 31:02d}"
        rows.append(f"{day},Search Core,google ads,10000,450,45,22,400,1450,20")
        rows.append(f"{day},Social Prospect,fb,15000,310,30,10,350,820,9")
    csv_bytes = "\n".join(rows).encode("utf-8")

    up = client.post(
        "/api/v1/datasets/upload",
        headers=headers,
        data={"workspace_id": ws_id, "name": "Q1 Campaigns"},
        files={"file": ("q1.csv", io.BytesIO(csv_bytes), "text/csv")},
    )
    assert up.status_code == 201, up.text
    ds_id = up.json()["id"]

    # 3. Validate with explicit mapping
    val = client.post(
        f"/api/v1/datasets/{ds_id}/validate",
        headers=headers,
        json={"column_mapping": up.json()["column_mapping"]},
    )
    assert val.status_code == 200
    assert val.json()["validation_report"]["is_valid"] is True

    # 4. Process dataset
    proc = client.post(
        f"/api/v1/datasets/{ds_id}/process",
        headers=headers,
        json={"drop_duplicates": True, "drop_negative_rows": True},
    )
    assert proc.status_code == 200, proc.text
    assert proc.json()["status"] == "processed"
    assert proc.json()["processed_row_count"] == 70

    # 5. Analytics overview
    ov = client.get(f"/api/v1/analytics/overview?workspace_id={ws_id}&dataset_id={ds_id}", headers=headers)
    assert ov.status_code == 200
    assert ov.json()["metrics"]["total_spend"] == 35 * 750.0

    # 6. Train ML forecasts
    fc = client.post("/api/v1/forecast/train", headers=headers, json={
        "workspace_id": ws_id,
        "dataset_id": ds_id,
        "horizon_days": 14,
    })
    assert fc.status_code == 200, fc.text
    assert fc.json()["forecasts"]["revenue"]["status"] == "completed"

    # 7. Budget Optimizer
    opt = client.post("/api/v1/optimizer/recommend", headers=headers, json={
        "workspace_id": ws_id,
        "dataset_id": ds_id,
        "total_budget": 25000,
        "objective": "revenue",
        "save_scenario": True,
    })
    assert opt.status_code == 200, opt.text
    assert len(opt.json()["channel_allocations"]) == 2

    # 8. Multi-agent LangGraph analysis
    ai_run = client.post("/api/v1/ai/analyze", headers=headers, json={
        "workspace_id": ws_id,
        "dataset_id": ds_id,
    })
    assert ai_run.status_code == 200, ai_run.text
    assert ai_run.json()["status"] == "completed"
    assert len(ai_run.json()["final_report"]["recommendations"]) >= 1

    # 9. Conversational Assistant
    chat = client.post("/api/v1/ai/chat", headers=headers, json={
        "workspace_id": ws_id,
        "dataset_id": ds_id,
        "message": "What happens if I increase my budget by 20%?",
    })
    assert chat.status_code == 200, chat.text
    assert "Recommended Plan" in chat.json()["message"]["content"]

    # 10. Generate & Export Report (PDF and CSV)
    rep = client.post("/api/v1/reports/generate", headers=headers, json={
        "workspace_id": ws_id,
        "dataset_id": ds_id,
        "run_ai": True,
    })
    assert rep.status_code == 201, rep.text
    rep_id = rep.json()["id"]

    pdf = client.get(f"/api/v1/reports/{rep_id}/export?format=pdf", headers=headers)
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF")

    csv_exp = client.get(f"/api/v1/reports/{rep_id}/export?format=csv", headers=headers)
    assert csv_exp.status_code == 200
    assert b"OVERALL METRICS" in csv_exp.content
