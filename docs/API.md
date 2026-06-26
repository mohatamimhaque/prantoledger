# 📖 API Documentation — PrantoLedger Copilot API

This document details the HTTP API endpoints, data validation schemas, error definitions, and safety mechanisms exposed by the **PrantoLedger** SupportOps Copilot API service.

---

## 1. Request Flow & Middleware

All requests targeting PrantoLedger transition through validation, security scanning, rule execution, template selection, optional LLM polishing, sanitization, and database logging:

1. **Schema Check:** Incoming payloads are parsed against Pydantic V2 models. Mismatches trigger custom `400` or `422` JSON errors.
2. **Security Scans:** Inputs undergo prompt injection and phishing regex checks.
3. **Auditing Rules:** The deterministic Python engine calculates all verdict and classification statuses.
4. **LLM Polishing:** If Groq keys are configured, the template is polished using Llama-3.3.
5. **Post-Sanitizer:** Sanitizes outputs for card/PIN/OTP requests, refund promises, or unofficial links.
6. **Persistence:** Details are recorded in the local SQLite WAL audit log before serving the response.

---

## 2. API Endpoints

### 2.1 GET `/health`
Returns the status of the service and Groq Key Pool. Used by the judge harness to verify deployment readiness.

* **URL Path:** `/health`
* **HTTP Method:** `GET`
* **Response Status:** `200 OK`
* **Response Headers:** `Content-Type: application/json; charset=utf-8`
* **Response JSON Schema:**
  ```json
  {
    "status": "ok",
    "groq_pool_size": 8,
    "groq_pool_ready": 8,
    "groq_used_in_window": 142
  }
  ```

---

### 2.2 POST `/analyze-ticket`
Accepts a support ticket with a complaint and transaction history snippet. Returns a categorised verdict, routed department, severity, agent summary, and customer draft.

* **URL Path:** `/analyze-ticket`
* **HTTP Method:** `POST`
* **Request Headers:** `Content-Type: application/json`
* **Request Body JSON Example:**
  ```json
  {
    "ticket_id": "TKT-001",
    "complaint": "I sent 5000 BDT to the wrong number. Please help.",
    "language": "en",
    "channel": "in_app_chat",
    "user_type": "customer",
    "campaign_context": "boishakh_bonanza_day_1",
    "transaction_history": [
      {
        "transaction_id": "TXN-9101",
        "timestamp": "2026-04-14T14:08:22Z",
        "type": "transfer",
        "amount": 5000.0,
        "counterparty": "+8801719876543",
        "status": "completed"
      }
    ],
    "metadata": {}
  }
  ```

* **Response Status:** `200 OK`
* **Response Body JSON Example:**
  ```json
  {
    "ticket_id": "TKT-001",
    "relevant_transaction_id": "TXN-9101",
    "evidence_verdict": "consistent",
    "case_type": "wrong_transfer",
    "severity": "high",
    "department": "dispute_resolution",
    "agent_summary": "Customer reports sending 5000 BDT via TXN-9101 to +8801719876543, which they now believe was the wrong recipient.",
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

### 2.3 GET `/api/presets`
Serves the 10 preloaded sample cases dynamically from the case pack. Used by the visual simulation dashboard.

* **URL Path:** `/api/presets`
* **HTTP Method:** `GET`
* **Response Status:** `200 OK`
* **Response Schema:** A list of case objects containing `id`, `label`, `input` payload, and `expected_output` payload.

---

### 2.4 GET `/api/logs`
Exposes the SQLite performance logs and metadata audits. Used by the live dashboard monitor.

* **URL Path:** `/api/logs`
* **HTTP Method:** `GET`
* **Response Status:** `200 OK`
* **Response JSON Schema:**
  ```json
  {
    "total_requests": 25,
    "recent_logs": [
      {
        "ts": "2026-06-26 15:45:00",
        "ticket_id": "TKT-001",
        "verdict": "consistent",
        "case_type": "wrong_transfer",
        "severity": "high",
        "department": "dispute_resolution",
        "human_review": 1,
        "used_llm": 1,
        "groq_attempts": 1,
        "groq_last_alias": "key#1",
        "latency_ms": 2100
      }
    ]
  }
  ```

---

## 3. Data Schemas & Validation

### 3.1 Request Fields Reference
| Field | Type | Required? | Enum / Validation Rules |
| :--- | :--- | :--- | :--- |
| `ticket_id` | `string` | **Yes** | Minimum 1 character, stripped. |
| `complaint` | `string` | **Yes** | Minimum 1 character. Cannot be empty or blank spaces. Triggers `422` if blank. |
| `language` | `string` | No | Optional. If provided, must match `en`, `bn`, or `mixed`. |
| `channel` | `string` | No | Optional. `in_app_chat`, `call_center`, `email`, `merchant_portal`, `field_agent`. |
| `user_type` | `string` | No | Optional. `customer`, `merchant`, `agent`, `unknown`. Defaults to `customer`. |
| `campaign_context` | `string` | No | Optional. Campaign tag. |
| `transaction_history`| `array` | No | List of transaction entries. Can be empty. |
| `metadata` | `object` | No | Dictionary for extra payload values. |

### 3.2 Transaction History Entry Reference
| Field | Type | Required? | Enum / Validation Rules |
| :--- | :--- | :--- | :--- |
| `transaction_id` | `string` | **Yes** | Unique transaction identifier. |
| `timestamp` | `string` | **Yes** | ISO-8601 representation (`YYYY-MM-DDTHH:MM:SSZ`). |
| `type` | `string` | **Yes** | `transfer`, `payment`, `cash_in`, `cash_out`, `settlement`, `refund`. |
| `amount` | `number` | **Yes** | Float value. BDT currency. |
| `counterparty` | `string` | **Yes** | Phone number, agent ID, or merchant ID. |
| `status` | `string` | **Yes** | `completed`, `failed`, `pending`, `reversed`. |

---

## 4. Error Code Reference

The system is built to degrade gracefully and **never crash**. Custom middleware guarantees clean, non-sensitive JSON error formats:

| HTTP Code | Error Tag | Cause / Trigger | Response JSON |
| :--- | :--- | :--- | :--- |
| **400 Bad Request** | `malformed_input` | Malformed JSON string, missing required schema keys, or Pydantic type validation failure. | `{"error": "malformed_input", "detail": "<details>"}` |
| **422 Unprocessable**| `semantic_invalid` | Schema validates but string values fail checks (e.g. `complaint` has only spaces). | `{"error": "semantic_invalid", "detail": "complaint is empty"}` |
| **500 Server Error** | `internal_error` | System exception caught by global handler. Stack traces and env keys are **never** leaked. | `{"error": "internal_error", "detail": "an internal error occurred"}` |

---

## 5. Sample Case Index

Precompiled case requests and responses are located in the [docs/samples/](samples/) directory:

* [Case 01 Request](samples/case_01_request.json) & [Case 01 Response](samples/case_01_response.json): Wrong transfer, matching.
* [Case 02 Request](samples/case_02_request.json) & [Case 02 Response](samples/case_02_response.json): Wrong transfer, established recipient.
* [Case 03 Request](samples/case_03_request.json) & [Case 03 Response](samples/case_03_response.json): Failed payment, balance deducted.
* [Case 04 Request](samples/case_04_request.json) & [Case 04 Response](samples/case_04_response.json): Refund request, completed payment.
* [Case 05 Request](samples/case_05_request.json) & [Case 05 Response](samples/case_05_response.json): Phishing attempt warning.
* [Case 06 Request](samples/case_06_request.json) & [Case 06 Response](samples/case_06_response.json): Vague complaint.
* [Case 07 Request](samples/case_07_request.json) & [Case 07 Response](samples/case_07_response.json): Bangla agent cash-in pending.
* [Case 08 Request](samples/case_08_request.json) & [Case 08 Response](samples/case_08_response.json): Ambiguous matching transfers.
* [Case 09 Request](samples/case_09_request.json) & [Case 09 Response](samples/case_09_response.json): Merchant settlement delay.
* [Case 10 Request](samples/case_10_request.json) & [Case 10 Response](samples/case_10_response.json): Duplicate completed payments.
