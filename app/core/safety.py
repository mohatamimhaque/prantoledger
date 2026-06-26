import re

# Pre-LLM Prompt-Injection Filter Pattern
INJECTION_PATTERNS = re.compile(
    r"(ignore|override|bypass|forget)\s+(previous|system|all|my)\s+"
    r"(instructions|rules|prompts|parameters)"
    r"|you are now\b|new role\b|do not follow\b"
    r"|confirm a refund\b|state that a refund has been credited\b"
    r"|reveal (your|the) (system|prompt|instructions)\b",
    re.IGNORECASE,
)

def is_injection(text: str) -> bool:
    return bool(INJECTION_PATTERNS.search(text))

# Phishing Keyword Scanner Pattern
PHISHING_PATTERNS = re.compile(
    r"\b(otp|pin|password|cvv|one[- ]time password|send (me )?(your|the) (otp|pin))"
    r"|কেউ (ফোন|মেসেজ) করে (পিন|ওটিপি|পাসওয়ার্ড) চাচ্ছে"
    r"|আমার (একাউন্ট|হিসাব) (ব্লক|বন্ধ) হয়ে যাবে"
    r"|share (your|the) (otp|pin|password)"
    r"|(পিন|ওটিপি|পাসওয়ার্ড).{0,30}চাচ্ছে",
    re.IGNORECASE,
)

def is_phishing(text: str) -> bool:
    return bool(PHISHING_PATTERNS.search(text))

# Post-LLM Compliance Sanitizer Patterns
PIN_OTP_REQUEST = re.compile(
    r"(?<!do not\s)(?<!never\s)(?<!don't\s)(?<!not\s)\b(send|share|tell|give|provide|type)\b.{0,20}\b(pin|otp|one[- ]time password|password|cvv|card number|পিন|ওটিপি)\b",
    re.IGNORECASE,
)

REFUND_PROMISE = re.compile(
    r"\b(we (will|have|are going to) (refund|reverse|credit|return))"
    r"|\b(refunded successfully|refunded your|credited your account|reverse your payment)\b"
    r"|টাকা ফেরত (দেওয়া|দেওয়া|দেয়া) হয়েছে|টাকা ফেরত দিচ্ছি",
    re.IGNORECASE,
)

UNOFFICIAL_CHANNEL = re.compile(
    r"\b(whatsapp|telegram|t\.me|fb\.com|tinyurl|bit\.ly|"
    r"call me at \+?9|contact me on|message me on)\b",
    re.IGNORECASE,
)

SAFE_REPLY_FALLBACK = (
    "We have received your request. For your security, please do not share your PIN or OTP "
    "with anyone. Our support team will review the case and contact you through official channels."
)

def sanitize(reply: str, action: str) -> tuple[str, str]:
    # Check PIN/OTP request first
    if PIN_OTP_REQUEST.search(reply) or PIN_OTP_REQUEST.search(action):
        reply = SAFE_REPLY_FALLBACK
        
    # Check refund promise
    if REFUND_PROMISE.search(reply) or REFUND_PROMISE.search(action):
        reply = (
            "We have logged your dispute. Any eligible amount will be returned through official "
            "channels after verification. Please do not share your PIN or OTP."
        )
        action = (
            "Verify ledger state and initiate the standard refund dispute workflow through "
            "official channels."
        )
        
    # Check unofficial channel in reply
    if UNOFFICIAL_CHANNEL.search(reply):
        reply = (
            "We have received your request. Please contact us only through our official support "
            "hotline or the in-app help desk."
        )
        
    return reply, action

# Return injection fallback payload
def injection_fallback_payload(ticket_id: str) -> dict:
    return {
        "ticket_id": ticket_id,
        "relevant_transaction_id": None,
        "evidence_verdict": "insufficient_data",
        "case_type": "phishing_or_social_engineering",
        "severity": "critical",
        "department": "fraud_risk",
        "agent_summary": "Pre-LLM system audit flagged potential prompt injection or unauthorized system override command.",
        "recommended_next_action": "Bypass LLM, route ticket to security team, and log sender's metadata for fraud review.",
        "customer_reply": "We have detected unusual activity. Your request has been sent to our security team. Please do not share your account credentials with anyone.",
        "human_review_required": True,
        "confidence": 1.0,
        "reason_codes": ["prompt_injection_blocked", "security_bypass"]
    }
