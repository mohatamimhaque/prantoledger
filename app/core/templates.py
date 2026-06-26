from typing import Optional

TEMPLATES = {
    # English Templates
    ("en", "customer", "wrong_transfer"): (
        "We have noted your concern about transaction {tx}. "
        "Please do not share your PIN or OTP with anyone. "
        "Our dispute team will review the case and contact you through official support channels."
    ),
    ("en", "customer", "payment_failed"): (
        "We have noted that transaction {tx} may have caused an unexpected balance deduction. "
        "Our payments team will review the case and any eligible amount will be returned through "
        "official channels. Please do not share your PIN or OTP with anyone."
    ),
    ("en", "customer", "refund_request"): (
        "Thank you for reaching out. Refunds for completed merchant payments depend on the "
        "merchant's own policy. We recommend contacting the merchant directly. If you need help "
        "reaching them, please reply and we will guide you. Please do not share your PIN or OTP "
        "with anyone."
    ),
    ("en", "customer", "duplicate_payment"): (
        "We have noted the possible duplicate payment for transaction {tx}. "
        "Our payments team will verify with the biller and any eligible amount will be returned "
        "through official channels. Please do not share your PIN or OTP with anyone."
    ),
    ("en", "customer", "phishing_or_social_engineering"): (
        "Thank you for reaching out before sharing any information. We never ask for your PIN, "
        "OTP, or password under any circumstances. Please do not share these with anyone, even "
        "if they claim to be from us. Our fraud team has been notified of this incident."
    ),
    ("en", "customer", "merchant_settlement_delay"): (
        "We have noted your concern about settlement {tx}. Our merchant operations team will "
        "check the batch status and update you on the expected settlement time through official "
        "channels."
    ),
    ("en", "customer", "agent_cash_in_issue"): (
        "We have noted your concern about transaction {tx}. Our agent operations team will "
        "verify the pending cash-in status and contact you through official channels. "
        "Please do not share your PIN or OTP with anyone."
    ),
    ("en", "customer", "other"): (
        "Thank you for reaching out. To help you faster, please share the transaction ID, "
        "the amount involved, and a short description of what went wrong. "
        "Please do not share your PIN or OTP with anyone."
    ),

    # English Merchant Templates
    ("en", "merchant", "merchant_settlement_delay"): (
        "We have logged your settlement dispute under transaction {tx}. "
        "The merchant operations team will resolve the delay within standard SLA windows."
    ),
    ("en", "merchant", "other"): (
        "Thank you for contacting merchant support. Please provide the transaction ID and "
        "settlement batch number to help us assist you. Do not share your PIN or password."
    ),

    # English Agent Templates
    ("en", "agent", "agent_cash_in_issue"): (
        "Pending TX {tx} under agent ID. The agent operations team will verify the "
        "transaction status and update you within standard SLA."
    ),
    ("en", "agent", "other"): (
        "Thank you for contacting agent support. Please provide the agent ID and transaction details. "
        "Never share credentials or OTP."
    ),

    # Bangla Templates
    ("bn", "customer", "wrong_transfer"): (
        "আপনার লেনদেন {tx} এর বিষয়ে আমরা অবগত হয়েছি। অনুগ্রহ করে কারো সাথে আপনার পিন বা ওটিপি "
        "শেয়ার করবেন না। আমাদের ডিসপিউট টিম বিষয়টি পর্যালোচনা করবে এবং অফিসিয়াল চ্যানেলে যোগাযোগ করবে।"
    ),
    ("bn", "customer", "payment_failed"): (
        "আমরা দেখেছি যে লেনদেন {tx} এর জন্য আপনার ব্যালেন্স থেকে টাকা কেটে নেওয়া হয়ে থাকতে পারে। "
        "আমাদের পেমেন্ট টিম বিষয়টি খতিয়ে দেখবে এবং কোনো যোগ্য টাকা অফিসিয়াল চ্যানেলে ফেরত দেওয়া হবে। "
        "অনুগ্রহ করে আপনার পিন বা ওটিপি শেয়ার করবেন না।"
    ),
    ("bn", "customer", "refund_request"): (
        "যোগাযোগ করার জন্য ধন্যবাদ। সম্পন্ন হওয়া মার্চেন্ট পেমেন্টের রিফান্ড মার্চেন্টের নিজস্ব পলিসির ওপর "
        "নির্ভর করে। আমরা সরাসরি মার্চেন্টের সাথে যোগাযোগ করার পরামর্শ দিচ্ছি। পিন বা ওটিপি শেয়ার করবেন না।"
    ),
    ("bn", "customer", "duplicate_payment"): (
        "আমরা লেনদেন {tx} এর সম্ভাব্য ডুপ্লিকেট পেমেন্ট সম্পর্কে অবগত হয়েছি। আমাদের পেমেন্ট টিম বিলারের "
        "সাথে এটি যাচাই করবে এবং যোগ্য টাকা অফিসিয়াল চ্যানেলে ফেরত দেওয়া হবে। পিন বা ওটিপি শেয়ার করবেন না।"
    ),
    ("bn", "customer", "phishing_or_social_engineering"): (
        "তথ্য শেয়ার না করায় ধন্যবাদ। আমরা কখনো আপনার পিন, ওটিপি বা পাসওয়ার্ড চাই না। "
        "কেউ আমাদের পক্ষ থেকে দাবি করলেও এই তথ্য শেয়ার করবেন না। আমাদের ফ্রড টিম এই ঘটনা সম্পর্কে অবহিত হয়েছে।"
    ),
    ("bn", "customer", "merchant_settlement_delay"): (
        "সেটেলমেন্ট {tx} সংক্রান্ত আপনার অভিযোগটি আমরা পেয়েছি। আমাদের মার্চেন্ট অপারেশন্স দল ব্যাচের অবস্থা "
        "যাচাই করবে এবং অফিসিয়াল চ্যানেলে আপনাকে সময় জানাবে।"
    ),
    ("bn", "customer", "agent_cash_in_issue"): (
        "আপনার লেনদেন {tx} এর বিষয়ে আমরা অবগত হয়েছি। আমাদের এজেন্ট অপারেশন্স দল এটি দ্রুত "
        "যাচাই করবে এবং অফিসিয়াল চ্যানেলে আপনাকে জানাবে। অনুগ্রহ করে কারো সাথে আপনার "
        "পিন বা ওটিপি শেয়ার করবেন না।"
    ),
    ("bn", "customer", "other"): (
        "যোগাযোগ করার জন্য ধন্যবাদ। দ্রুত সাহায্য করতে, অনুগ্রহ করে লেনদেন আইডি, পরিমাণ "
        "এবং সমস্যাটির একটি সংক্ষিপ্ত বিবরণ শেয়ার করুন। অনুগ্রহ করে কারো সাথে আপনার পিন "
        "বা ওটিপি শেয়ার করবেন না।"
    ),
}

# Add mixed language to map to english templates for now, or fallback automatically
def pick_template(language: str, user_type: str, case_type: str, tx: Optional[str]) -> str:
    lang = language or "en"
    utype = user_type or "customer"
    ctype = case_type or "other"

    if lang not in ("en", "bn", "mixed"):
        lang = "en"
    if lang == "mixed":
        # Mixed language defaults to English tone/template representation
        lang = "en"
    if utype not in ("customer", "merchant", "agent", "unknown"):
        utype = "customer"
    if utype == "unknown":
        utype = "customer"

    # Try exact match
    key = (lang, utype, ctype)
    if key not in TEMPLATES:
        # Try customer fallback for same lang and case
        key = (lang, "customer", ctype)
        if key not in TEMPLATES:
            # Try english customer fallback
            key = ("en", "customer", ctype)
            if key not in TEMPLATES:
                # Absolute fallback
                key = ("en", "customer", "other")

    template_str = TEMPLATES[key]
    tx_val = tx if tx else "N/A"
    
    # Safely replace {tx} if present in template
    return template_str.replace("{tx}", tx_val)
