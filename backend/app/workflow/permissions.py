"""Operational permissions map to the preserved UI capabilities, never finance data."""

ROLE_STAGE = {
    "admin": "MD",
    "accountant": "Accounts",
    "designer": "Designer",
    "supervisor": "Supervisor",
    "operator": "Operator",
    "fabricator": "Fabricator",
    "qc": "QC",
    "production": "Production",
    "procurement": "Procurement",
    "fitter": "Fitter",
}
STAGE_ROLE = {stage: key for key, stage in ROLE_STAGE.items()}
CAPABILITIES = {
    "allWork": "work_orders.view_all",
    "create": "work_orders.create",
    "drawings": "drawings.upload",
    "approve": "drawings.approve",
    "assign": "operators.assign",
    "hours": "labour.edit",
    "forward": "workflow.forward",
    "reforward": "workflow.reforward",
    "billing": "billing.edit",
    "export": "exports.download",
    "access": "users.edit",
    "reportIssue": "issues.report",
}
ORDINARY = frozenset(
    {
        "work_orders.view",
        "work_orders.view_all",
        "work_orders.create",
        "work_orders.edit",
        "drawings.view",
        "drawings.upload",
        "operators.assign",
        "fitters.allocate",
        "fitters.timer",
        "fitters.hold_decide",
        "labour.view",
        "labour.edit",
        "workflow.forward",
        "workflow.reforward",
        "billing.view",
        "billing.edit",
        "billing.complete",
        "issues.report",
        "exports.download",
    }
)
BASE = {
    "work_orders.view",
    "drawings.view",
    "labour.view",
    "workflow.forward",
    "workflow.reforward",
    "issues.report",
}
DEFAULTS = {
    "admin": set(ORDINARY),
    "accountant": BASE
    | {
        "work_orders.create",
        "work_orders.edit",
        "billing.view",
        "billing.edit",
        "billing.complete",
    },
    "designer": BASE | {"drawings.upload"},
    "supervisor": BASE | {"operators.assign", "labour.edit"},
    "operator": BASE | {"labour.edit"},
    "fabricator": set(BASE),
    "qc": set(BASE),
}
PRODUCTION = {"Supervisor", "Operator", "Fabricator", "QC"}
ROUTES = {
    "Accounts": {"MD", "Designer"},
    "Designer": {"MD"},
    "MD": {"Supervisor", "Designer"},
    "Supervisor": {"Operator"},
    "Operator": {"Fabricator", "Accounts"},
    "Fabricator": {"QC", "Accounts"},
    "QC": {"Accounts"},
}
