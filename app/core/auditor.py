import re
from datetime import datetime
from typing import List, Optional
from app.schemas import AnalyzeTicketRequest, EvidenceVerdictEnum, CaseTypeEnum, SeverityEnum, DepartmentEnum
from app.core.language import normalize_bangla_digits, detect_language
from app.core.safety import is_phishing

def parse_ts(ts_str: str) -> datetime:
    # Standardize Z to +00:00 for ISO parsing
    s = ts_str.replace('Z', '+00:00')
    return datetime.fromisoformat(s)

class AuditResult:
    def __init__(self,
                 ticket_id: str,
                 relevant_transaction_id: Optional[str],
                 evidence_verdict: EvidenceVerdictEnum,
                 case_type: CaseTypeEnum,
                 severity: SeverityEnum,
                 department: DepartmentEnum,
                 human_review_required: bool,
                 confidence: float,
                 reason_codes: List[str]):
        self.ticket_id = ticket_id
        self.relevant_transaction_id = relevant_transaction_id
        self.evidence_verdict = evidence_verdict
        self.case_type = case_type
        self.severity = severity
        self.department = department
        self.human_review_required = human_review_required
        self.confidence = confidence
        self.reason_codes = reason_codes

def is_wrong_transfer_claim(text: str) -> bool:
    if "is wrong" in text or "what is wrong" in text:
        return any(kw in text for kw in ["wrong number", "wrong person", "wrong recipient", "wrong account", "wrong target", "wrongly", "ভুল", "bhul"])
    return "wrong" in text or "ভুল" in text or "bhul" in text

def run_audit(req: AnalyzeTicketRequest, phishing_flag: bool = False) -> AuditResult:
    ticket_id = req.ticket_id
    complaint = req.complaint
    user_type = req.user_type or "customer"
    history = req.transaction_history or []

    # 1. Phishing / Social Engineering Check (highest priority)
    if phishing_flag or is_phishing(complaint):
        reasons = ["phishing_keywords_detected"]
        if not history:
            reasons.append("empty_transaction_history")
        else:
            reasons.append("critical_escalation")
        return AuditResult(
            ticket_id=ticket_id,
            relevant_transaction_id=None,
            evidence_verdict=EvidenceVerdictEnum.insufficient_data,
            case_type=CaseTypeEnum.phishing_or_social_engineering,
            severity=SeverityEnum.critical,
            department=DepartmentEnum.fraud_risk,
            human_review_required=True,
            confidence=0.95,
            reason_codes=reasons
        )

    # 2. Empty Transaction History Check
    if not history:
        # Check if complaint mentions keywords to categorize case type slightly better
        case_type = CaseTypeEnum.other
        dept = DepartmentEnum.customer_support
        
        comp_lower = complaint.lower()
        if is_wrong_transfer_claim(comp_lower):
            case_type = CaseTypeEnum.wrong_transfer
            dept = DepartmentEnum.dispute_resolution
        elif any(kw in comp_lower for kw in ["refund", "ফেরত", "টাকা ফেরত"]):
            case_type = CaseTypeEnum.refund_request
            dept = DepartmentEnum.customer_support

        return AuditResult(
            ticket_id=ticket_id,
            relevant_transaction_id=None,
            evidence_verdict=EvidenceVerdictEnum.insufficient_data,
            case_type=case_type,
            severity=SeverityEnum.low,
            department=dept,
            human_review_required=False,
            confidence=0.60,
            reason_codes=["empty_transaction_history"]
        )

    # 3. Extract amount candidates
    comp_norm = normalize_bangla_digits(complaint.lower())
    # remove commas in numbers (e.g. 15,000 -> 15000)
    comp_cleaned = re.sub(r'(\d),(\d)', r'\1\2', comp_norm)
    # find float/int numbers
    numbers = re.findall(r'\b\d+(?:\.\d+)?\b', comp_cleaned)
    candidates = []
    for num in numbers:
        try:
            candidates.append(float(num))
        except ValueError:
            pass

    # Match transactions by amount
    amount_matches = []
    for tx in history:
        for c in candidates:
            if abs(tx.amount - c) < 0.01:
                amount_matches.append(tx)
                break

    # Helper keywords
    comp_lower = complaint.lower()
    has_wrong = is_wrong_transfer_claim(comp_lower)
    has_failed = any(kw in comp_lower for kw in ["fail", "ফেইল", "ব্যর্থ"])
    has_deducted = any(kw in comp_lower for kw in ["deduct", "cut", "কেটেছে", "কেটে নিয়েছে", "কেটে"])
    has_refund = any(kw in comp_lower for kw in ["refund", "ফেরত", "টাকা ফেরত"])

    # 4. Duplicate-payment check (SAMPLE-10)
    # two matches with same type, counterparty, status=completed, timestamp delta <= 60s
    completed_txs = [t for t in history if t.status == "completed"]
    duplicate_pair = None
    for i in range(len(completed_txs)):
        for j in range(i + 1, len(completed_txs)):
            tx1 = completed_txs[i]
            tx2 = completed_txs[j]
            # check if they have the same amount, type, counterparty
            if (abs(tx1.amount - tx2.amount) < 0.01 and 
                tx1.type == tx2.type and 
                tx1.counterparty == tx2.counterparty):
                # check timestamp delta
                try:
                    dt1 = parse_ts(tx1.timestamp)
                    dt2 = parse_ts(tx2.timestamp)
                    if abs((dt1 - dt2).total_seconds()) <= 60:
                        # Order by timestamp, duplicate_pair = (earlier, later)
                        if dt1 <= dt2:
                            duplicate_pair = (tx1, tx2)
                        else:
                            duplicate_pair = (tx2, tx1)
                        break
                except Exception:
                    pass
        if duplicate_pair:
            break

    if duplicate_pair:
        earlier_tx, later_tx = duplicate_pair
        return AuditResult(
            ticket_id=ticket_id,
            relevant_transaction_id=later_tx.transaction_id,
            evidence_verdict=EvidenceVerdictEnum.consistent,
            case_type=CaseTypeEnum.duplicate_payment,
            severity=SeverityEnum.high,
            department=DepartmentEnum.payments_ops,
            human_review_required=True,
            confidence=0.93,
            reason_codes=["duplicate_payment", "biller_verification_required"]
        )

    # 5. Wrong-transfer pattern check (SAMPLE-02)
    # complaint mentions wrong AND amount match counterparty has >= 2 prior completed transfers
    if has_wrong and amount_matches:
        # check each amount match
        for match in amount_matches:
            if match.type == "transfer":
                cp = match.counterparty
                # count completed transfers to cp in history (excluding the match itself)
                prior_transfers = [t for t in history if t.type == "transfer" and t.status == "completed" and t.counterparty == cp and t.transaction_id != match.transaction_id]
                if len(prior_transfers) >= 2:
                    return AuditResult(
                        ticket_id=ticket_id,
                        relevant_transaction_id=match.transaction_id,
                        evidence_verdict=EvidenceVerdictEnum.inconsistent,
                        case_type=CaseTypeEnum.wrong_transfer,
                        severity=SeverityEnum.medium,
                        department=DepartmentEnum.dispute_resolution,
                        human_review_required=True,
                        confidence=0.75,
                        reason_codes=["wrong_transfer_claim", "established_recipient_pattern", "evidence_inconsistent"]
                    )

    # 6. Ambiguity check (SAMPLE-08)
    # >= 2 amount_matches with different counterparties
    if len(amount_matches) >= 2:
        cps = {m.counterparty for m in amount_matches}
        if len(cps) >= 2:
            return AuditResult(
                ticket_id=ticket_id,
                relevant_transaction_id=None,
                evidence_verdict=EvidenceVerdictEnum.insufficient_data,
                case_type=CaseTypeEnum.wrong_transfer,
                severity=SeverityEnum.medium,
                department=DepartmentEnum.dispute_resolution,
                human_review_required=False,
                confidence=0.65,
                reason_codes=["ambiguous_match", "needs_clarification"]
            )

    # 7. Status-conflict check (SAMPLE-03)
    # failed payment + deducted-balance claim
    for match in amount_matches:
        if match.status == "failed" and (has_failed or has_deducted):
            return AuditResult(
                ticket_id=ticket_id,
                relevant_transaction_id=match.transaction_id,
                evidence_verdict=EvidenceVerdictEnum.consistent,
                case_type=CaseTypeEnum.payment_failed,
                severity=SeverityEnum.high,
                department=DepartmentEnum.payments_ops,
                human_review_required=False,
                confidence=0.90,
                reason_codes=["payment_failed", "potential_balance_deduction"]
            )

    # 8. Pending settlement check (SAMPLE-09)
    # settlement type, status=pending, merchant user_type
    for match in amount_matches:
        if match.type == "settlement" and match.status == "pending" and user_type == "merchant":
            return AuditResult(
                ticket_id=ticket_id,
                relevant_transaction_id=match.transaction_id,
                evidence_verdict=EvidenceVerdictEnum.consistent,
                case_type=CaseTypeEnum.merchant_settlement_delay,
                severity=SeverityEnum.medium,
                department=DepartmentEnum.merchant_operations,
                human_review_required=False,
                confidence=0.92,
                reason_codes=["merchant_settlement", "delay", "pending"]
            )

    # 9. Agent cash-in pending (SAMPLE-07)
    # cash_in type, status=pending, counterparty starts with AGENT-
    for match in amount_matches:
        if match.type == "cash_in" and match.status == "pending" and match.counterparty.startswith("AGENT-"):
            return AuditResult(
                ticket_id=ticket_id,
                relevant_transaction_id=match.transaction_id,
                evidence_verdict=EvidenceVerdictEnum.consistent,
                case_type=CaseTypeEnum.agent_cash_in_issue,
                severity=SeverityEnum.high,
                department=DepartmentEnum.agent_operations,
                human_review_required=True,
                confidence=0.88,
                reason_codes=["agent_cash_in", "pending_transaction", "agent_ops"]
            )

    # 10. Refund request check (SAMPLE-04)
    # refund keywords AND amount_match type=payment status=completed
    for match in amount_matches:
        if has_refund and match.type == "payment" and match.status == "completed":
            is_high_value = match.amount >= 1000.0
            return AuditResult(
                ticket_id=ticket_id,
                relevant_transaction_id=match.transaction_id,
                evidence_verdict=EvidenceVerdictEnum.consistent,
                case_type=CaseTypeEnum.refund_request,
                severity=SeverityEnum.medium if is_high_value else SeverityEnum.low,
                department=DepartmentEnum.dispute_resolution if is_high_value else DepartmentEnum.customer_support,
                human_review_required=is_high_value,
                confidence=0.85,
                reason_codes=["refund_request", "merchant_policy_dependent"]
            )

    # 11. Wrong transfer (SAMPLE-01)
    # wrong keywords AND single amount_match type=transfer
    for match in amount_matches:
        if has_wrong and match.type == "transfer":
            is_high_value = match.amount >= 1000.0
            return AuditResult(
                ticket_id=ticket_id,
                relevant_transaction_id=match.transaction_id,
                evidence_verdict=EvidenceVerdictEnum.consistent,
                case_type=CaseTypeEnum.wrong_transfer,
                severity=SeverityEnum.high if is_high_value else SeverityEnum.medium,
                department=DepartmentEnum.dispute_resolution,
                human_review_required=True,
                confidence=0.90,
                reason_codes=["wrong_transfer", "transaction_match", "dispute_initiated"]
            )

    # 12. Default match handling (single amount match, no special pattern)
    if len(amount_matches) == 1:
        match = amount_matches[0]
        # Infer case type if possible
        case_type = CaseTypeEnum.other
        dept = DepartmentEnum.customer_support
        
        if match.type == "payment" and has_failed:
            case_type = CaseTypeEnum.payment_failed
            dept = DepartmentEnum.payments_ops
        elif match.type == "transfer" and has_wrong:
            case_type = CaseTypeEnum.wrong_transfer
            dept = DepartmentEnum.dispute_resolution
        
        return AuditResult(
            ticket_id=ticket_id,
            relevant_transaction_id=match.transaction_id,
            evidence_verdict=EvidenceVerdictEnum.consistent,
            case_type=case_type,
            severity=SeverityEnum.low,
            department=dept,
            human_review_required=False,
            confidence=0.85,
            reason_codes=["transaction_match"]
        )

    # 13. Default vague complaint / no matches
    # Let's inspect keywords to decide case_type
    case_type = CaseTypeEnum.other
    dept = DepartmentEnum.customer_support
    if has_wrong:
        case_type = CaseTypeEnum.wrong_transfer
        dept = DepartmentEnum.dispute_resolution
    elif has_refund:
        case_type = CaseTypeEnum.refund_request
        dept = DepartmentEnum.customer_support

    return AuditResult(
        ticket_id=ticket_id,
        relevant_transaction_id=None,
        evidence_verdict=EvidenceVerdictEnum.insufficient_data,
        case_type=case_type,
        severity=SeverityEnum.low,
        department=dept,
        human_review_required=False,
        confidence=0.60,
        reason_codes=["vague_complaint", "needs_clarification"]
    )
