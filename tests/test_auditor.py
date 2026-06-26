import json
import os
import pytest
from app.schemas import AnalyzeTicketRequest
from app.core.auditor import run_audit
from app.core.classifier import classify

def test_public_samples():
    # The JSON is in the root directory (d:\sust\SUST_Preli_Sample_Cases.json)
    # The test file will run from d:\sust\prantoledger\tests\
    path = os.path.join(os.path.dirname(__file__), "..", "..", "SUST_Preli_Sample_Cases.json")
    
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
        
    for case in data["cases"]:
        case_id = case["id"]
        print(f"Running test for case: {case_id} - {case['label']}")
        
        req = AnalyzeTicketRequest.model_validate(case["input"])
        audit = run_audit(req)
        decision = classify(audit, req)
        
        expected = case["expected_output"]
        
        # Assertions for categorical decisions
        assert decision.relevant_transaction_id == expected["relevant_transaction_id"], \
            f"{case_id} Mismatch: expected relevant_transaction_id={expected['relevant_transaction_id']}, got={decision.relevant_transaction_id}"
            
        assert decision.evidence_verdict.value == expected["evidence_verdict"], \
            f"{case_id} Mismatch: expected evidence_verdict={expected['evidence_verdict']}, got={decision.evidence_verdict.value}"
            
        assert decision.case_type.value == expected["case_type"], \
            f"{case_id} Mismatch: expected case_type={expected['case_type']}, got={decision.case_type.value}"
            
        assert decision.department.value == expected["department"], \
            f"{case_id} Mismatch: expected department={expected['department']}, got={decision.department.value}"
            
        assert decision.human_review_required == expected["human_review_required"], \
            f"{case_id} Mismatch: expected human_review_required={expected['human_review_required']}, got={decision.human_review_required}"
            
        # Assert severity category (should match or be comparable)
        assert decision.severity.value == expected["severity"], \
            f"{case_id} Mismatch: expected severity={expected['severity']}, got={decision.severity.value}"
