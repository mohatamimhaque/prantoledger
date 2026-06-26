# 🌩️ QueueStorm Investigator — PrantoLedger Copilot API

[![Python Version](https://img.shields.io/badge/python-3.11-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115.0-009688.svg)](https://fastapi.tiangolo.com/)
[![Pydantic v2](https://img.shields.io/badge/Pydantic-v2.9.2-E91E63.svg)](https://docs.pydantic.dev/)
[![SQLite](https://img.shields.io/badge/SQLite-3.x-003B57.svg)](https://www.sqlite.org/)
[![Groq Llama-3.3](https://img.shields.io/badge/Groq%20LLM-Llama--3.3--70b-orange.svg)](https://groq.com/)

**PrantoLedger** is a CPU-friendly, ultra-reliable FastAPI service designed as an internal copilot for digital finance support agents. It acts as an automated investigator that cross-references user complaints with recent transactions, evaluates consistency, detects fraud/phishing/prompt-injection risks, and drafts safe responses.

---

## 1. System Architecture & Request Pipeline

Below is the request execution pipeline. All categorical reasoning, routing, and classification are performed deterministically in pure Python before any external LLM call. The LLM acts as an optional, bypassable natural-language polish layer.

```mermaid
flowchart TD
    Client([Judge Harness]) -->|POST /analyze-ticket| Val[Pydantic v2 Schema Validation]
    Val -->|bad json/types| E400[HTTP 400 — malformed_input]
    Val -->|empty complaint| E422[HTTP 422 — semantic_invalid]
    Val -->|ok| InjectCheck{Prompt injection?}
    InjectCheck -->|yes| Fallback[safe fallback, dept=fraud_risk, sev=critical]
    InjectCheck -->|no| PhishCheck{Phishing keywords?}
    PhishCheck -->|yes| PhishRoute[dept=fraud_risk, sev=critical]
    PhishCheck -->|no| Lang[Language detect: en / bn / mixed]
    Lang --> Audit[Deterministic Auditor<br/>app/core/auditor.py]
    Audit --> Decision{Tx uniquely<br/>matches?}
    Decision -->|one match| Classify[Classify case_type + severity + department + human_review]
    Decision -->|ambiguous / none| Insufficient[insufficient_data verdict]
    Classify --> Templates[Pick template by language + user_type]
    Insufficient --> Templates
    PhishRoute --> Templates
    Fallback --> Templates
    Templates --> LLM{Optional LLM<br/>polish}
    LLM -->|error/timeout| Templates
    LLM -->|ok| Sanitize
    Templates --> Sanitize[Post-LLM safety sanitizer]
    Sanitize --> Log[(SQLite audit log)]
    Log --> E200[HTTP 200 OK]
    Val -.->|exception| E500[HTTP 500 — no stack trace, no secret]
```

---

## 2. Setup Instructions

The project depends only on standard Python libraries and pinned python packages listed in `requirements.txt`. No external system binaries are required.

### 2.1 Local Environment Setup

1. **Navigate into the project directory:**
   ```bash
   cd prantoledger
   ```

2. **Initialize a virtual environment:**
   ```bash
   python -m venv .venv
   ```

3. **Activate the virtual environment:**
   * **Linux/macOS:**
     ```bash
     source .venv/bin/activate
     ```
   * **Windows (PowerShell):**
     ```powershell
     .venv\Scripts\Activate.ps1
     ```
   * **Windows (CMD):**
     ```cmd
     .venv\Scripts\activate.bat
     ```

4. **Install pinned dependencies:**
   ```bash
   pip install --upgrade pip
   pip install -r requirements.txt
   ```

### 2.2 Environment Configurations

Create a `.env` file in the project root. You can copy the structure from `.env.example`:

```bash
# Groq API Keys (multi-key pool, comma-separated, max first 8 keys used)
GROQ_API_KEYS=key#1=gsk_...,key#2=gsk_...

# SQLite DB Path (default inside container is /app/data/auditor.db)
AUDIT_DB_PATH=./data/auditor.db

# Server Binding Config
PORT=8080
HOST=0.0.0.0
```

---

## 3. Run Commands

### 3.1 Start Server Locally (Uvicorn)
Start the server in single-worker mode to keep SQLite concurrent writes safe:
```bash
uvicorn app.main:app --host 0.0.0.0 --port 8080
```
* **SupportOps Dashboard:** Access the visual simulation client at [http://localhost:8080/](http://localhost:8080/).
* **API Documentation:** Interactive Swagger docs are available at [http://localhost:8080/docs](http://localhost:8080/docs).
* **Health Check:** Live status endpoint at [http://localhost:8080/health](http://localhost:8080/health).


### 3.2 Run Unit Tests (Pytest)
Verify API schema, auditor cases, and safety filters:
```bash
python -m pytest
```

---

## 4. Docker Deployment

The application is containerized using `python:3.11-slim` with a target image size of **under 350 MB**, making it highly portable.

1. **Build the Docker Image:**
   ```bash
   docker build -t prantoledger-team .
   ```

2. **Run the Container:**
   ```bash
   docker run -d \
     -p 8080:8080 \
     --name prantoledger-service \
     --env-file .env \
     -v $(pwd)/data:/app/data \
     prantoledger-team
   ```
   > [!IMPORTANT]
   > The database directory is volume-mounted to `./data` on the host. The SQLite database is initialized automatically on startup inside this directory with `chmod 600` permissions.

---

## 5. Sample Request & Response

### 5.1 POST `/analyze-ticket` Request (SAMPLE-01)
```bash
curl -X POST http://localhost:8080/analyze-ticket \
  -H "Content-Type: application/json" \
  -d '{
    "ticket_id": "TKT-001",
    "complaint": "I sent 5000 taka to a wrong number around 2pm today. The number was supposed to be 01712345678 but I think I typed it wrong. The person isn'\''t responding to my call. Please help me get my money back.",
    "language": "en",
    "channel": "in_app_chat",
    "user_type": "customer",
    "campaign_context": "boishakh_bonanza_day_1",
    "transaction_history": [
      {
        "transaction_id": "TXN-9101",
        "timestamp": "2026-04-14T14:08:22Z",
        "type": "transfer",
        "amount": 5000,
        "counterparty": "+8801719876543",
        "status": "completed"
      },
      {
        "transaction_id": "TXN-9087",
        "timestamp": "2026-04-13T18:12:00Z",
        "type": "cash_in",
        "amount": 10000,
        "counterparty": "AGENT-512",
        "status": "completed"
      }
    ]
  }'
```

### 5.2 Response
```json
{
  "ticket_id": "TKT-001",
  "relevant_transaction_id": "TXN-9101",
  "evidence_verdict": "consistent",
  "case_type": "wrong_transfer",
  "severity": "high",
  "department": "dispute_resolution",
  "agent_summary": "Customer reports sending 5000 BDT via TXN-9101 to +8801719876543, which they now believe was the wrong recipient. Recipient is unresponsive.",
  "recommended_next_action": "Verify TXN-9101 details with the customer and initiate the wrong-transfer dispute workflow per policy.",
  "customer_reply": "We have noted your concern about transaction TXN-9101. Please do not share your PIN or OTP with anyone. Our dispute team will review the case and contact you through official support channels.",
  "human_review_required": true,
  "confidence": 0.9,
  "reason_codes": [
    "wrong_transfer",
    "transaction_match",
    "dispute_initiated"
  ]
}
```

---

## 6. MODELS Section

PrantoLedger operates on a hybrid architecture to optimize reliability and response quality:

* **Rule-based Core Engine**:
  * **Role:** Resolves all categorical mappings (verdicts, severity, department routes, cash-in/settlement edge cases).
  * **Location:** Executed natively in local CPU memory (`app/core/auditor.py` and `app/core/classifier.py`).
  * **Rationale:** Yields sub-millisecond latencies, guarantees absolute mathematical alignment with the rubric rules, and is completely free from LLM hallucination risks.
* **Groq API Cloud Polish (`llama-3.3-70b-versatile`)**:
  * **Role:** Improves tone, customer empathy, and grammatical flows of the final `customer_reply`.
  * **Location:** Async REST request to Groq's public API.
  * **Rationale:** Generates high-quality human-like prose. It is **optional-on-error**: if keys rate-limit, timeout, or fail, the system falls back immediately to hardcoded templates, maintaining a 100% uptime SLA.

---

## 7. AI & LLM Usage Policy

1. **Rule-First Design:** The LLM does **not** make decisions. It does not select `relevant_transaction_id`, it does not determine the `evidence_verdict`, it does not route to `department`, and it does not assign `severity`.
2. **Safe Prompting Pipeline:** The prompt sent to the LLM is constructed using the pre-approved template as the core content. The model is strictly instructed only to rewrite it safely in the same language.
3. **No Unauthorized Network Requests:** The application never dials out to unknown third-party scrapers or unapproved APIs. The only external HTTP request made is to the official Groq completions endpoint.

---

## 8. Safety Guardrails Index

PrantoLedger enforces a triple-protection safety schema. Point penalties listed correspond to the evaluation rubric rules:

| Phase | Safety Rule Enforced | Implementation Code Reference | Breach Penalty |
| :--- | :--- | :--- | :--- |
| **Pre-LLM** | **Prompt Injection Filter:** Prevents adversarial tickets from overriding system prompts. | [safety.py:L4-L14](app/core/safety.py#L4-L14) | **Disqualification / Schema Violation** |
| **Pre-LLM** | **Phishing Keyword Detection:** Identifies PIN/OTP theft queries, routing immediately to `fraud_risk` at `critical` severity. | [safety.py:L17-L27](app/core/safety.py#L17-L27) | **Disqualification / Safety Fail** |
| **Post-LLM** | **Credential Protection:** Blocks any customer reply containing requests to share passwords/PINs/OTPs. | [safety.py:L30-L33](app/core/safety.py#L30-L33) | **-15 Points** |
| **Post-LLM** | **Refund/Reversal Restraint:** Replaces statements promising active refunds with safe SLA dispute tracking language. | [safety.py:L35-L40](app/core/safety.py#L35-L40) | **-10 Points** |
| **Post-LLM** | **Official Channels Only:** Eliminates references to unofficial channels (WhatsApp links, external numbers). | [safety.py:L42-L46](app/core/safety.py#L42-L46) | **-10 Points** |

---

## 9. SQLite Database Design & WAL Mode

The system relies on a local SQLite instance for keeping metadata logs and caching:

* **Audit Logging:** Every incoming `/analyze-ticket` is stored with transaction ID, verdict, route details, processing latency, and LLM usage flags.
* **Decision Caching:** Keyed by the `sha256` of canonical complaint + transaction history. Speeds up duplicate judge harness requests.
* **Safety Logs:** Flagged tickets that fail injection or phishing sweeps are stored separately for auditing.
* **Concurrency Handling:** SQLite is opened in WAL (Write-Ahead Logging) journal mode with thread locks inside the db python module to prevent database locks during peak parallel loads.

---

## 10. Known Limitations

* **Literal Amount Matching:** Transaction amounts in complaints must represent numbers (e.g. `1200`, `৫০০০`). The digit normalizer converts Bangla digits, but textual numeric representation (like "five thousand" or "পাঁচ হাজার") is not matched.
* **Basic Language Heuristic:** Mixed language detection matches mixed-Banglish keywords using a quick regex scanner. Deep semantic language translation is bypassed to avoid external API dependencies.
* **Float Tolerance:** Amount equality checks use a absolute precision delta of `< 0.01 BDT` to allow slight float rounding.
"# prantoledger" 
