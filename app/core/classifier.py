from app.schemas import AnalyzeTicketRequest, EvidenceVerdictEnum, CaseTypeEnum, SeverityEnum, DepartmentEnum
from app.core.auditor import AuditResult

def classify(audit: AuditResult, req: AnalyzeTicketRequest) -> AuditResult:
    case_type = audit.case_type
    verdict = audit.evidence_verdict
    reasons = audit.reason_codes
    
    # Extract amount for severity classification
    tx_amount = 0.0
    if req.transaction_history and audit.relevant_transaction_id:
        for tx in req.transaction_history:
            if tx.transaction_id == audit.relevant_transaction_id:
                tx_amount = tx.amount
                break

    # 1. Severity Heuristics
    severity = SeverityEnum.low
    
    if case_type == CaseTypeEnum.phishing_or_social_engineering:
        severity = SeverityEnum.critical
    elif verdict == EvidenceVerdictEnum.inconsistent:
        severity = SeverityEnum.medium
    elif case_type == CaseTypeEnum.duplicate_payment:
        severity = SeverityEnum.high
    elif case_type == CaseTypeEnum.payment_failed:
        severity = SeverityEnum.high
    elif case_type == CaseTypeEnum.agent_cash_in_issue:
        severity = SeverityEnum.high
    elif case_type == CaseTypeEnum.wrong_transfer:
        if tx_amount >= 1000.0 or any(c >= 1000.0 for c in reasons if isinstance(c, float)):
            # or if we have high BDT in logic
            severity = SeverityEnum.high
        else:
            severity = SeverityEnum.medium
    elif case_type == CaseTypeEnum.merchant_settlement_delay:
        severity = SeverityEnum.medium
    elif case_type == CaseTypeEnum.refund_request:
        if tx_amount >= 1000.0:
            severity = SeverityEnum.medium
        else:
            severity = SeverityEnum.low
    elif verdict == EvidenceVerdictEnum.insufficient_data:
        severity = SeverityEnum.low
    else:
        severity = SeverityEnum.low

    # 2. Human Review Required Logic
    human_review = False
    
    if verdict == EvidenceVerdictEnum.insufficient_data:
        if case_type == CaseTypeEnum.phishing_or_social_engineering:
            human_review = True
        else:
            human_review = False
    elif (verdict == EvidenceVerdictEnum.inconsistent or
          case_type in {CaseTypeEnum.phishing_or_social_engineering, CaseTypeEnum.duplicate_payment, CaseTypeEnum.agent_cash_in_issue} or
          (severity in {SeverityEnum.high, SeverityEnum.critical} and case_type != CaseTypeEnum.payment_failed) or
          case_type == CaseTypeEnum.wrong_transfer or
          "ambiguous_match" in reasons):
        human_review = True
    else:
        human_review = False

    # Update AuditResult fields
    audit.severity = severity
    audit.human_review_required = human_review

    return audit
