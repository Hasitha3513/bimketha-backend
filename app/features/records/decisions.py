"""Boundaries for decisions on manually supplied worksheets."""

from typing import Any

from fastapi import HTTPException

from app.features.inventory.commands import check

from .models import WorkspaceRecord
from .plans import INPUTS
from .schemas import ReviewRecord

# The worksheet never executes work in another desk.
HANDOFFS = {
    "05-015": "Confirm the visit in the sales calendar.",
    "05-026": "Obtain publication clearance before distribution.",
    "05-028": "Produce the approved artwork separately.",
    "05-036": "Send the resolution and close the agent ticket separately.",
    "06-012": "Obtain owner authorization before activating trade terms.",
    "06-015": "Raise the replenishment order in supply.",
    "06-034": "Post the allocation in finance after reconciliation.",
    "06-038": "Release the selected artwork separately.",
    "06-040": "Verify remediation before closing the inspection.",
    "06-043": "Respond and close the franchise ticket separately.",
    "07-007": "Record the member's actual consent in membership.",
    "08-012": "Confirm capacity and reserve the slot in production scheduling.",
    "08-018": "Post any cost allocation separately in finance.",
    "08-019": "Record actual labour in the time ledger.",
    "09-009": "Record putaway in inventory.",
    "10-011": "Assign the route in dispatch.",
    "12-002": "Decide each original request in its approval queue.",
    "12-056": "Correct and recheck the affected source records.",
    "14-004": "Resolve the overlap in the campaign configuration.",
    "15-001": "Assign the ticket in support.",
    "15-004": "Confirm fulfilment in the original privacy case.",
    "15-011": "Confirm the session is inactive in identity.",
    "15-013": "Run and document a separate isolated restore drill.",
    "15-014": "Validate recovery in the isolated environment.",
}


def sign_off(row: WorkspaceRecord, data: ReviewRecord, spec: dict[str, Any]) -> None:
    manual = not (spec["action"] or spec["lookup"] or spec["reference"])
    proof = data.verification
    if not manual or data.decision != "approve":
        check(proof is None, 422)
        return
    if proof is None:
        raise HTTPException(422, "Verify the evidence and assessment before approval.")
    check(row.evidence == proof.evidence and row.assessment["summary"] == proof.summary)
    follow_up = HANDOFFS.get(row.code[3:])
    note = None
    if spec.get("readings"):
        note = (
            "Signed test observation. No operational action performed."
            if row.source
            else "Manual review only. Device or provider result unverified."
        )
    scope = "Calculation" if "amount" in row.assessment else "Decision"
    row.assessment = {
        **row.assessment,
        "signoff": {
            "prepared": bool(
                follow_up and set(row.options) == set(INPUTS[row.code[3:]])
            ),
            "proof": spec["proof"],
            "submitted_version": data.version,
            "scope": "Proposal" if follow_up else scope,
            "follow_up": note
            or follow_up
            or "Review complete. No transaction performed.",
        },
    }
