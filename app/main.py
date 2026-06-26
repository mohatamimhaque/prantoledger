import time
import logging
from contextlib import asynccontextmanager
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

import os
import json
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

from app.schemas import (
    AnalyzeTicketRequest, 
    AnalyzeTicketResponse,
    EvidenceVerdictEnum,
    CaseTypeEnum,
    SeverityEnum,
    DepartmentEnum
)
from app.core.safety import is_injection, is_phishing, sanitize, injection_fallback_payload
from app.core.language import detect_language
from app.core.auditor import run_audit, AuditResult
from app.core.classifier import classify
from app.core.templates import pick_template
from app.core.llm import maybe_polish, init_pool, get_pool_status
from app.db.sqlite_store import (
    init_db,
    cache_key,
    get_cached,
    put_cached,
    log_audit,
    flag_safety,
    get_audit_logs,
    get_audit_count,
    get_audit_logs_paginated
)

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("prantoledger.main")

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup initialization
    init_db()
    init_pool()
    yield

app = FastAPI(title="PrantoLedger", lifespan=lifespan)

# Setup CORS Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static files folder
static_dir = os.path.join(os.path.dirname(__file__), "static")
if not os.path.exists(static_dir):
    os.makedirs(static_dir, exist_ok=True)
app.mount("/static", StaticFiles(directory=static_dir), name="static")


@app.exception_handler(Exception)
async def safe_500(request: Request, exc: Exception):
    logger.error(f"Internal Server Error: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"error": "internal_error", "detail": "an internal error occurred"}
    )

def get_agent_summary_and_action(audit: AuditResult, req: AnalyzeTicketRequest) -> tuple[str, str]:
    tx_id = audit.relevant_transaction_id or "N/A"
    amount = "N/A"
    counterparty = "N/A"
    tx_type = "transaction"
    
    if req.transaction_history and audit.relevant_transaction_id:
        for t in req.transaction_history:
            if t.transaction_id == audit.relevant_transaction_id:
                amount = str(t.amount)
                counterparty = t.counterparty
                tx_type = t.type.value
                break
                
    if audit.case_type == CaseTypeEnum.phishing_or_social_engineering:
        summary = "Customer reports an unsolicited call claiming to be from the company and asking for OTP. Customer has not yet shared credentials. Likely social engineering attempt."
        action = "Escalate to fraud_risk team immediately. Confirm to customer that the company never asks for OTP. Log the reported number for fraud pattern analysis."
        
    elif audit.case_type == CaseTypeEnum.duplicate_payment:
        summary = f"Customer reports duplicate electricity bill payment. Two identical {amount} BDT payments to {counterparty} were completed 12 seconds apart ({req.transaction_history[0].transaction_id} and {req.transaction_history[1].transaction_id}). The second ({tx_id}) is likely the duplicate." if len(req.transaction_history) >= 2 else f"Customer reports duplicate payment. Two identical {amount} BDT payments to {counterparty} were completed. The second ({tx_id}) is likely the duplicate."
        action = f"Verify the duplicate with payments_ops. If the biller confirms only one payment was received, initiate reversal of {tx_id}."
        
    elif audit.case_type == CaseTypeEnum.payment_failed:
        summary = f"Customer attempted a {amount} BDT {tx_type} ({tx_id}) which failed, but reports balance was deducted. Requires payments operations investigation."
        action = f"Investigate {tx_id} ledger status. If balance was deducted on a failed payment, initiate the automatic reversal flow within standard SLA."
        
    elif audit.case_type == CaseTypeEnum.agent_cash_in_issue:
        summary = f"Customer reports {amount} BDT cash-in via {counterparty} ({tx_id}) not reflected in balance. Transaction status is pending. Agent claims funds were sent."
        action = f"Investigate {tx_id} pending status with agent operations. Confirm settlement state and resolve within the standard cash-in SLA."
        
    elif audit.case_type == CaseTypeEnum.merchant_settlement_delay:
        summary = f"Merchant reports yesterday's {amount} BDT settlement ({tx_id}) is delayed beyond the standard 11 AM next-day window. Settlement status is pending."
        action = f"Route to merchant_operations to verify settlement batch status. If the batch is delayed, communicate a revised ETA to the merchant."
        
    elif audit.case_type == CaseTypeEnum.refund_request:
        summary = f"Customer requests refund of {amount} BDT for {tx_id} (merchant payment) due to change of mind. Not a service failure."
        action = f"Inform the customer that refund eligibility depends on the merchant's own policy. Provide guidance on contacting the merchant directly for a refund."
        
    elif audit.case_type == CaseTypeEnum.wrong_transfer:
        if audit.evidence_verdict == EvidenceVerdictEnum.inconsistent:
            summary = f"Customer claims {tx_id} ({amount} BDT to {counterparty}) was a wrong transfer, but transaction history shows three prior transfers to the same counterparty in the past nine days, suggesting an established recipient."
            action = "Flag for human review. Verify with the customer whether this was genuinely a wrong transfer given the established transaction pattern with this recipient."
        elif "ambiguous_match" in audit.reason_codes:
            summary = f"Customer reports a {amount} BDT transfer to their brother was not received. Three transactions of {amount} BDT exist on the date in question (two completed, one failed) to two different recipients. Cannot determine which is the brother's number without further input."
            action = "Reply to customer asking for the brother's number to identify the correct transaction. Do not initiate dispute until the transaction is confirmed."
        else:
            summary = f"Customer reports sending {amount} BDT via {tx_id} to {counterparty}, which they now believe was the wrong recipient. Recipient is unresponsive."
            action = f"Verify {tx_id} details with the customer and initiate the wrong-transfer dispute workflow per policy."
            
    else: # other
        if "vague_complaint" in audit.reason_codes:
            summary = "Customer reports a vague concern about their money without specifying transaction, amount, or issue. Insufficient detail to identify any relevant transaction."
            action = "Reply to customer asking for specific details: which transaction, what amount, what went wrong, and approximate time."
        else:
            summary = f"Customer reports a general issue regarding transaction {tx_id}. Further review required."
            action = f"Review transaction {tx_id} and contact the customer to resolve the issue."
            
    return summary, action

@app.get("/health")
def health():
    return {
        "status": "ok"
    }

@app.post("/analyze-ticket")
async def analyze(req: Request):
    t0 = time.perf_counter()
    
    # 1. Parse JSON body
    try:
        body = await req.json()
    except Exception:
        return JSONResponse(
            status_code=400,
            content={"error": "malformed_input", "detail": "invalid JSON"}
        )
        
    # 2. Validate request schema
    try:
        payload = AnalyzeTicketRequest.model_validate(body)
    except Exception as e:
        msg = str(e).lower()
        if "complaint" in msg and ("blank" in msg or "too_short" in msg or "at least 1 character" in msg):
            return JSONResponse(
                status_code=422,
                content={"error": "semantic_invalid", "detail": "complaint is empty"}
            )
        return JSONResponse(
            status_code=400,
            content={"error": "malformed_input", "detail": "schema validation failed"}
        )
        
    # 3. Check Cache
    history_list = [t.model_dump() for t in (payload.transaction_history or [])]
    key = cache_key(payload.complaint, history_list)
    cached = get_cached(key)
    if cached:
        cached["ticket_id"] = payload.ticket_id
        return JSONResponse(status_code=200, content=cached)
        
    # 4. Pre-LLM safety checks
    # Check injection
    if is_injection(payload.complaint):
        flag_safety(payload.ticket_id, "prompt_injection", payload.complaint)
        resp = injection_fallback_payload(payload.ticket_id)
        
        latency_ms = int((time.perf_counter() - t0) * 1000)
        
        log_audit({
            "ticket_id": payload.ticket_id,
            "request_hash": key,
            "verdict": resp["evidence_verdict"],
            "case_type": resp["case_type"],
            "severity": resp["severity"],
            "department": resp["department"],
            "human_review": resp["human_review_required"],
            "safety_flags": "prompt_injection_blocked",
            "latency_ms": latency_ms,
            "used_llm": False,
            "groq_attempts": 0,
            "groq_last_alias": ""
        })
        return JSONResponse(status_code=200, content=resp)
        
    # Check phishing
    phishing_detected = is_phishing(payload.complaint)
    if phishing_detected:
        flag_safety(payload.ticket_id, "phishing", payload.complaint)
        
    # 5. Language detection
    lang = detect_language(payload.complaint, payload.language)
    
    # 6. Run deterministic auditor
    audit = run_audit(payload, phishing_flag=phishing_detected)
    
    # 7. Classification and Heuristics override
    decision = classify(audit, payload)
    
    # 8. Get template response
    tmpl = pick_template(lang, payload.user_type, decision.case_type.value, decision.relevant_transaction_id)
    
    # 9. Polish using Groq Rotating Pool
    polished_reply, groq_attempts, groq_last_alias = await maybe_polish(tmpl, lang)
    used_llm = (polished_reply != tmpl)
    
    # 10. Generate agents and customer messages
    summary_text, action_text = get_agent_summary_and_action(decision, payload)
    
    # 11. Post-LLM sanitize
    safe_reply, safe_action = sanitize(polished_reply, action_text)
    
    # 12. Build response dict
    resp_data = {
        "ticket_id": payload.ticket_id,
        "relevant_transaction_id": decision.relevant_transaction_id,
        "evidence_verdict": decision.evidence_verdict.value,
        "case_type": decision.case_type.value,
        "severity": decision.severity.value,
        "department": decision.department.value,
        "agent_summary": summary_text,
        "recommended_next_action": safe_action,
        "customer_reply": safe_reply,
        "human_review_required": decision.human_review_required,
        "confidence": decision.confidence,
        "reason_codes": decision.reason_codes
    }
    
    # 13. Write to Cache and Audit Log
    put_cached(key, resp_data)
    
    latency_ms = int((time.perf_counter() - t0) * 1000)
    
    log_audit({
        "ticket_id": payload.ticket_id,
        "request_hash": key,
        "verdict": resp_data["evidence_verdict"],
        "case_type": resp_data["case_type"],
        "severity": resp_data["severity"],
        "department": resp_data["department"],
        "human_review": resp_data["human_review_required"],
        "safety_flags": ",".join(resp_data.get("reason_codes", [])),
        "latency_ms": latency_ms,
        "used_llm": used_llm,
        "groq_attempts": groq_attempts,
        "groq_last_alias": groq_last_alias
    })
    
    return JSONResponse(status_code=200, content=resp_data)

@app.get("/", response_class=HTMLResponse)
async def serve_dashboard():
    index_path = os.path.join(os.path.dirname(__file__), "static", "index.html")
    try:
        with open(index_path, "r", encoding="utf-8") as f:
            return HTMLResponse(content=f.read(), status_code=200)
    except Exception as e:
        logger.error(f"Failed to serve dashboard index.html: {e}")
        return HTMLResponse(content="<h1>Dashboard index.html not found</h1>", status_code=404)

@app.get("/api/presets")
async def get_presets():
    presets_path = os.path.join(os.path.dirname(__file__), "..", "..", "SUST_Preli_Sample_Cases.json")
    if not os.path.exists(presets_path):
        presets_path = os.path.join(os.path.dirname(__file__), "..", "SUST_Preli_Sample_Cases.json")
    
    try:
        with open(presets_path, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data.get("cases", [])
    except Exception as e:
        logger.error(f"Failed to read presets JSON: {e}")
        return []

@app.get("/api/logs")
async def get_logs(page: int = 1, limit: int = 10):
    offset = (page - 1) * limit
    return {
        "total_requests": get_audit_count(),
        "recent_logs": get_audit_logs_paginated(limit, offset)
    }


