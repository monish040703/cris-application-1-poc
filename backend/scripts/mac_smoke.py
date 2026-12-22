"""Run write-enabled API smoke tests only against the dedicated fictional Mac database."""

import argparse
import json
import os
import secrets
import ssl
import time
from datetime import date
from uuid import uuid4

import httpx
from mac_dev import ORIGIN, ROOT, configure, url
from sqlalchemy import create_engine

from app.local_target import RUNTIME, verify_target

TLS = ssl.create_default_context(cafile=str(ROOT / "tls-cert.pem"))


class Employee:
    def __init__(self):
        self.client = httpx.Client(base_url=ORIGIN, verify=TLS, trust_env=False, timeout=15)
        self.csrf = None

    def call(self, method, path, expected=200, **kwargs):
        headers = dict(kwargs.pop("headers", {}))
        if method != "GET":
            headers["Origin"] = ORIGIN
            if self.csrf is None:
                self.csrf = self.call("GET", "/auth/csrf")["csrf_token"]
            headers.setdefault("X-CSRF-Token", self.csrf)
        response = self.client.request(method, "/api/v1" + path, headers=headers, **kwargs)
        if response.status_code == 429 and path == "/auth/login":
            delay = int(response.headers.get("retry-after", "0"))
            if 0 < delay <= 900:
                print(
                    f"Local login rate limit. Pausing {delay} seconds before one retry.", flush=True
                )
                time.sleep(delay + 1)
                self.csrf = self.call("GET", "/auth/csrf")["csrf_token"]
                headers["X-CSRF-Token"] = self.csrf
                response = self.client.request(method, "/api/v1" + path, headers=headers, **kwargs)
        if response.status_code != expected:
            raise RuntimeError(
                f"{method} {path} returned {response.status_code}, expected {expected}"
            )
        if response.status_code >= 400 or response.status_code == 204:
            return None
        if response.headers.get("content-type", "").startswith("application/json"):
            return response.json()
        return response.content

    def login(self, username, password):
        data = self.call("POST", "/auth/login", json=dict(username=username, password=password))
        self.csrf = data["csrf_token"]
        return data["user"]

    def initialize_password(self, username, initial, updated):
        user = self.login(username, initial)
        if user["must_change_password"]:
            self.call("GET", "/workspace", 403)
            self.call(
                "POST",
                "/auth/change-password",
                204,
                json=dict(password=initial, new_password=updated),
            )
            self.csrf = None
            user = self.login(username, updated)
        return user


def run():
    configure(RUNTIME)
    with create_engine(url(RUNTIME), hide_parameters=True).connect() as c:
        verify_target(c, RUNTIME)
    admin = Employee()
    assert admin.call("GET", "/health/ready")["status"] == "ready"
    admin.call("GET", "/workspace", 401)
    path = ROOT / "admin.json"
    creds = json.loads(path.read_text())
    previous = admin.login(creds["username"], creds["password"])
    if previous["must_change_password"]:
        updated = secrets.token_urlsafe(24)
        pending = path.with_suffix(".pending")
        with pending.open("x") as stream:
            json.dump({**creds, "password": updated}, stream)
        admin.call(
            "POST",
            "/auth/change-password",
            204,
            json=dict(password=creds["password"], new_password=updated),
        )
        pending.replace(path)
        admin.csrf = None
        admin.login(creds["username"], updated)
    roles = {r["key"]: r["id"] for r in admin.call("GET", "/roles")}
    suffix = uuid4().hex[:8]
    people = {}
    for role in ("accountant", "designer", "production", "procurement", "fitter", "qc", "other"):
        name = f"qa-{role}-{suffix}"
        initial = secrets.token_urlsafe(24)
        employee = admin.call(
            "POST",
            "/users",
            201,
            json=dict(
                username=name,
                display_name=f"Fixture {role} {suffix}",
                role_ids=[roles["fitter" if role == "other" else role]],
                initial_password=initial,
                active=role != "other",
            ),
        )
        assert employee["email"] is None
        if role == "other":
            assert not employee["active"]
            enabled = admin.call(
                "PATCH",
                "/users/" + employee["id"],
                json=dict(active=True, expected_version=employee["version"]),
            )
            assert enabled["active"]
        client = Employee()
        client.initialize_password(name, initial, secrets.token_urlsafe(24))
        people[role] = (client, employee["id"])
    accountant, _ = people["accountant"]
    designer, _ = people["designer"]
    production, _ = people["production"]
    procurement, _ = people["procurement"]
    fitter, _ = people["fitter"]
    qc, _ = people["qc"]
    accountant.call("GET", "/roles", 403)
    assert "finance.profit.view" in admin.call("GET", "/auth/me")["permissions"]
    assert "finance.profit.view" not in accountant.call("GET", "/auth/me")["permissions"]
    acct_id = people["accountant"][1]
    finance = "/users/" + acct_id + "/finance-view-grants"
    accountant.call("POST", finance, 403, json={"permission_code": "finance.profit.view"})
    admin.call("POST", finance, 204, json={"permission_code": "finance.profit.view"})
    permissions = accountant.call("GET", "/auth/me")["permissions"]
    assert "finance.profit.view" in permissions and "finance.net_profit.view" not in permissions
    admin.call("DELETE", finance + "/finance.profit.view", 204)
    assert "finance.profit.view" not in accountant.call("GET", "/auth/me")["permissions"]
    day = date.today().isoformat()
    fields = dict(
        projectType="Fabrication", quantity="2", unit="kg", start=day, due=day, priority="Regular"
    )
    accountant.call(
        "POST",
        "/work-orders",
        422,
        json=dict(fields, project="Missing references", request_id=str(uuid4())),
    )
    for use_qc in (False, True):
        intake = dict(po="" if use_qc else "QA-PO", dc="QA-DC" if use_qc else "")
        order = accountant.call(
            "POST",
            "/work-orders",
            201,
            json=dict(
                fields, **intake, project=f"Local smoke {suffix} {use_qc}", request_id=str(uuid4())
            ),
        )
        base = "/work-orders/" + order["id"]

        def mutate(client, part, expected=200, *, base=base, **body):
            nonlocal order
            result = client.call(
                "POST",
                base + part,
                expected,
                json=dict(expected_version=order["version"], request_id=str(uuid4()), **body),
            )
            if result:
                order = result

        def forward(client, stage, role):
            mutate(client, "/forward", type="forward", to=stage, recipient_id=people[role][1])

        forward(accountant, "Designer", "designer")
        pdf = b"%PDF-1.7\nfictional local smoke drawing\n%%EOF\n"
        designer.call(
            "POST", base + "/files", 422, params={"filename": "../outside.pdf"}, content=pdf
        )
        files = [
            designer.call("POST", base + "/files", 201, params={"filename": name}, content=pdf)
            for name in ("approved.pdf", "rejected.pdf")
        ]
        mutate(
            designer,
            "/drawings/submit",
            type="drawing",
            file_ids=[f["id"] for f in files],
            recipient_id=previous["id"],
        )
        workspace = admin.call("GET", "/workspace")
        record = next(o for o in workspace["orders"] if o["recordId"] == order["id"])
        mutate(
            admin,
            "/drawings/files/review",
            revision_id=record["revisions"][0]["id"],
            decisions=[
                dict(file_id=files[0]["id"], decision="Approved"),
                dict(file_id=files[1]["id"], decision="Rejected"),
            ],
        )
        forward_body = dict(type="forward", to="Production", recipient_id=people["production"][1])
        mutate(fitter, "/forward", 403, **forward_body)
        mutate(admin, "/forward", **forward_body)
        first, second = [base + "/files/" + f["id"] for f in files]
        assert production.call("GET", first) == pdf
        production.call("GET", second, 404)
        people["other"][0].call("GET", first, 404)
        forward(production, "Procurement", "procurement")
        mutate(procurement, "/procurement/complete")
        mutate(
            production,
            "/fitter/allocate",
            type="fitter_allocate",
            recipient_id=people["fitter"][1],
            helpers=2,
        )
        queue = fitter.call("GET", "/fitter/work-orders")
        assigned = next(item for item in queue if item["recordId"] == order["id"])
        assert assigned["fitter"]["helpers"] == 2
        assert fitter.call("GET", first) == pdf
        mutate(fitter, "/fitter/timer", type="start")
        mutate(fitter, "/fitter/timer", type="request_hold")
        mutate(production, "/fitter/hold", type="fitter_hold_decision", approve=True)
        mutate(fitter, "/fitter/timer", type="resume")
        mutate(
            fitter, "/fitter/labour", type="hours", person="Fictional helper", date=day, hours="1"
        )
        mutate(fitter, "/fitter/timer", type="complete")
        if use_qc:
            forward(production, "QC", "qc")
            mutate(qc, "/qc/issues", type="issue", description="Fictional QC finding")
            mutate(qc, "/qc/return")
        forward(production, "Accounts", "accountant")
        mutate(accountant, "/close", **({"dc": "QA-FINAL-DC"} if use_qc else {"invoice": "QA-INV"}))
        mutate(accountant, "/close", 409, invoice="QA-REJECTED")
        history = admin.call("GET", base + "/history")
        assert history["events"] and all(t["elapsedMinutes"] >= 0 for t in history["transfers"])
        procurement_return = next(t for t in history["transfers"] if t["from"] == "Procurement")
        assert procurement_return["recipientId"] == people["production"][1]
        print(f"{order['number']}: CLOSED {'with' if use_qc else 'without'} QC")
    both = accountant.call(
        "POST",
        "/work-orders",
        201,
        json=dict(
            fields,
            project=f"Local smoke both {suffix}",
            po="QA-PO",
            dc="QA-DC",
            request_id=str(uuid4()),
        ),
    )
    persisted = next(
        o for o in accountant.call("GET", "/workspace")["orders"] if o["recordId"] == both["id"]
    )
    assert persisted["po"] == "QA-PO" and persisted["dc"] == "QA-DC"
    victim, victim_id = people["other"]
    employee = next(u for u in admin.call("GET", "/users?limit=100") if u["id"] == victim_id)
    admin.call(
        "PATCH",
        "/users/" + victim_id,
        json=dict(active=False, expected_version=employee["version"]),
    )
    victim.call("GET", "/auth/me", 401)
    accountant.call("POST", "/auth/logout", 204)
    accountant.call("GET", "/auth/me", 401)
    print("PASS readiness, Admin, RBAC, CAD, both closures, disabling and logout")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--create-fictional-fixtures", action="store_true", required=True)
    parser.parse_args()
    os.umask(0o077)
    run()
