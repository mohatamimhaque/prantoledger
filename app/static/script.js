/* ==========================================================================
   PrantoLedger Frontend Script — Controller Logic
   ========================================================================== */

document.addEventListener('DOMContentLoaded', () => {
    // Form and input elements
    const presetSelect = document.getElementById('preset-select');
    const simulatorForm = document.getElementById('simulator-form');
    const ticketIdInput = document.getElementById('ticket_id');
    const userTypeSelect = document.getElementById('user_type');
    const languageSelect = document.getElementById('language');
    const channelSelect = document.getElementById('channel');
    const campaignContextInput = document.getElementById('campaign_context');
    const complaintTextarea = document.getElementById('complaint');
    const historyTbody = document.getElementById('history-tbody');
    const addTxBtn = document.getElementById('add-tx-btn');
    const noHistoryAlert = document.getElementById('no-history-alert');
    const submitBtn = document.getElementById('submit-btn');
    const submitBtnText = submitBtn.querySelector('.btn-text');
    const submitSpinner = submitBtn.querySelector('.spinner');
    
    // Status metrics
    const backendStatus = document.getElementById('backend-status');
    const pulseDot = document.querySelector('.pulse-dot');
    const poolReadyText = document.getElementById('pool-ready');

    // Theme Switch
    const themeToggle = document.getElementById('theme-toggle');
    const iconSun = themeToggle.querySelector('.icon-sun');
    const iconMoon = themeToggle.querySelector('.icon-moon');

    // Pagination elements
    const prevPageBtn = document.getElementById('prev-page-btn');
    const nextPageBtn = document.getElementById('next-page-btn');
    const pageInfo = document.getElementById('page-info');

    // Output DOM elements
    const badgeVerdict = document.getElementById('badge-verdict');
    const verdictReason = document.getElementById('verdict-reason');
    const valCaseType = document.getElementById('val-case-type');
    const badgeSeverity = document.getElementById('badge-severity');
    const valDept = document.getElementById('val-dept');
    const badgeReview = document.getElementById('badge-review');
    const valConfidence = document.getElementById('val-confidence');
    const progressCircle = document.getElementById('progress-circle');
    const valRelevantTx = document.getElementById('val-relevant-tx');
    
    const cacheHitIndicator = document.getElementById('cache-hit-indicator');
    const outSummary = document.getElementById('out-summary');
    const outAction = document.getElementById('out-action');
    const outReply = document.getElementById('out-reply');
    const reasonCodesList = document.getElementById('reason-codes-list');

    // Logs metrics
    const logsTbody = document.getElementById('logs-tbody');
    const logCounterText = document.getElementById('log-counter');
    const refreshLogsBtn = document.getElementById('refresh-logs-btn');

    // State Variables
    let presets = [];
    let transactionIndex = 0;
    let currentPage = 1;
    let totalPages = 1;
    const limit = 8; // Number of log rows per page

    // Initialize Page
    checkBackendHealth();
    loadPresets();
    loadLogs();
    
    // Load and Apply Theme Preference
    const savedTheme = localStorage.getItem('theme') || 'dark';
    if (savedTheme === 'light') {
        document.body.classList.add('light-theme');
        iconSun.classList.add('hidden');
        iconMoon.classList.remove('hidden');
    }
    
    // Auto-poll logs and health every 5 seconds
    setInterval(checkBackendHealth, 5000);
    setInterval(loadLogs, 5000);

    // ==========================================================================
    // Event Listeners
    // ==========================================================================

    // Handle Theme Switch Toggle
    themeToggle.addEventListener('click', () => {
        const isLight = document.body.classList.toggle('light-theme');
        localStorage.setItem('theme', isLight ? 'light' : 'dark');
        if (isLight) {
            iconSun.classList.add('hidden');
            iconMoon.classList.remove('hidden');
        } else {
            iconSun.classList.remove('hidden');
            iconMoon.classList.add('hidden');
        }
    });

    // Handle Pagination Prev Button
    prevPageBtn.addEventListener('click', () => {
        if (currentPage > 1) {
            currentPage--;
            loadLogs();
        }
    });

    // Handle Pagination Next Button
    nextPageBtn.addEventListener('click', () => {
        if (currentPage < totalPages) {
            currentPage++;
            loadLogs();
        }
    });

    // Handle Preset Selector Change
    presetSelect.addEventListener('change', (e) => {
        const caseId = e.target.value;
        if (!caseId) return;

        const selectedCase = presets.find(c => c.id === caseId);
        if (selectedCase) {
            loadCaseData(selectedCase);
        }
    });

    // Handle Add Transaction Click
    addTxBtn.addEventListener('click', () => {
        addTransactionRow();
    });

    // Handle Copy to Clipboard Action
    document.querySelectorAll('.copy-btn').forEach(btn => {
        btn.addEventListener('click', (e) => {
            const targetId = e.target.getAttribute('data-target');
            const targetElement = document.getElementById(targetId);
            if (targetElement) {
                navigator.clipboard.writeText(targetElement.innerText)
                    .then(() => {
                        const originalText = e.target.innerText;
                        e.target.innerText = 'Copied!';
                        e.target.classList.add('badge-success');
                        setTimeout(() => {
                            e.target.innerText = originalText;
                            e.target.classList.remove('badge-success');
                        }, 1500);
                    })
                    .catch(err => {
                        console.error('Failed to copy text: ', err);
                    });
            }
        });
    });

    // Handle Manual Logs Refresh
    refreshLogsBtn.addEventListener('click', () => {
        loadLogs();
    });

    // Handle Simulator Form Submission
    simulatorForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        
        // Build payload
        const payload = {
            ticket_id: ticketIdInput.value.trim(),
            complaint: complaintTextarea.value.trim(),
            language: languageSelect.value || null,
            channel: channelSelect.value || null,
            user_type: userTypeSelect.value || null,
            campaign_context: campaignContextInput.value.trim() || null,
            transaction_history: getTransactionHistoryList(),
            metadata: {}
        };

        // UI Loading state
        submitBtn.disabled = true;
        submitBtnText.classList.add('hidden');
        submitSpinner.classList.remove('hidden');

        try {
            const response = await fetch('/analyze-ticket', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify(payload)
            });

            if (response.status === 200) {
                const result = await response.json();
                renderAnalysisResults(result);
                currentPage = 1; // Reset to page 1 to show the new audit log at the top
                loadLogs(); // Refresh logs immediately
            } else {
                const error = await response.json();
                alert(`Analysis Failed (${response.status}): ${error.detail || error.error || 'Server error'}`);
            }
        } catch (err) {
            console.error('API request error:', err);
            alert('Request Failed: Unable to connect to the analysis endpoint.');
        } finally {
            submitBtn.disabled = false;
            submitBtnText.classList.remove('hidden');
            submitSpinner.classList.add('hidden');
        }
    });

    // ==========================================================================
    // Core Functions
    // ==========================================================================

    // Fetch health and update state dashboard UI
    async function checkBackendHealth() {
        try {
            const response = await fetch('/health');
            const data = await response.json();
            
            if (data.status === 'ok') {
                backendStatus.innerText = 'Connected';
                pulseDot.className = 'pulse-dot online';
                
                const ready = data.groq_pool_ready ?? 0;
                const total = data.groq_pool_size ?? 0;
                poolReadyText.innerText = `${ready}/${total} Ready`;
                if (ready === 0 && total > 0) {
                    poolReadyText.className = 'badge-danger';
                } else if (ready < total) {
                    poolReadyText.className = 'badge-warning';
                } else {
                    poolReadyText.className = '';
                }
            } else {
                throw new Error('Health status degraded');
            }
        } catch (err) {
            backendStatus.innerText = 'Degraded';
            pulseDot.className = 'pulse-dot offline';
            poolReadyText.innerText = 'Offline';
            poolReadyText.className = 'badge-danger';
        }
    }

    // Load available presets from backend
    async function loadPresets() {
        try {
            const response = await fetch('/api/presets');
            if (response.ok) {
                presets = await response.json();
                
                // Clear and rebuild options
                presetSelect.innerHTML = '<option value="">-- Load Sample Case Preset --</option>';
                presets.forEach(c => {
                    const option = document.createElement('option');
                    option.value = c.id;
                    option.innerText = `${c.id} - ${c.label}`;
                    presetSelect.appendChild(option);
                });
            }
        } catch (err) {
            console.error('Failed to load presets:', err);
        }
    }

    // Load Case Data into Form Fields
    function loadCaseData(c) {
        ticketIdInput.value = c.input.ticket_id || '';
        userTypeSelect.value = c.input.user_type || 'customer';
        languageSelect.value = c.input.language || '';
        channelSelect.value = c.input.channel || 'in_app_chat';
        campaignContextInput.value = c.input.campaign_context || '';
        complaintTextarea.value = c.input.complaint || '';

        // Clear existing transactions
        historyTbody.innerHTML = '';
        
        // Add transaction history entries
        const txHistory = c.input.transaction_history || [];
        if (txHistory.length > 0) {
            txHistory.forEach(tx => addTransactionRow(tx));
        } else {
            updateHistoryTableState();
        }
    }

    // Add row to transaction history table
    function addTransactionRow(data = {}) {
        noHistoryAlert.classList.add('hidden');
        
        const rowId = `tx-row-${transactionIndex++}`;
        const tr = document.createElement('tr');
        tr.id = rowId;

        const types = ['transfer', 'payment', 'cash_in', 'cash_out', 'settlement', 'refund'];
        const statuses = ['completed', 'failed', 'pending', 'reversed'];

        const typeOptions = types.map(t => `<option value="${t}" ${data.type === t ? 'selected' : ''}>${t}</option>`).join('');
        const statusOptions = statuses.map(s => `<option value="${s}" ${data.status === s ? 'selected' : ''}>${s}</option>`).join('');

        tr.innerHTML = `
            <td><input type="text" class="tx-id" required placeholder="TXN-000" value="${data.transaction_id || ''}"></td>
            <td><select class="tx-type">${typeOptions}</select></td>
            <td><input type="text" class="tx-amount" required placeholder="0.00" value="${data.amount || ''}"></td>
            <td><input type="text" class="tx-counterparty" required placeholder="AGENT-000" value="${data.counterparty || ''}"></td>
            <td><select class="tx-status">${statusOptions}</select></td>
            <td><input type="text" class="tx-timestamp" required placeholder="ISO Date" value="${data.timestamp || new Date().toISOString()}"></td>
            <td><button type="button" class="delete-tx-btn" title="Remove">&times;</button></td>
        `;

        // Handle delete click
        tr.querySelector('.delete-tx-btn').addEventListener('click', () => {
            tr.remove();
            updateHistoryTableState();
        });

        historyTbody.appendChild(tr);
    }

    // Toggle empty alert state if no items added
    function updateHistoryTableState() {
        if (historyTbody.children.length === 0) {
            noHistoryAlert.classList.remove('hidden');
        } else {
            noHistoryAlert.classList.add('hidden');
        }
    }

    // Compile list of history objects from HTML inputs
    function getTransactionHistoryList() {
        const list = [];
        const rows = historyTbody.querySelectorAll('tr');
        
        rows.forEach(row => {
            const amountVal = parseFloat(row.querySelector('.tx-amount').value);
            list.push({
                transaction_id: row.querySelector('.tx-id').value.trim(),
                type: row.querySelector('.tx-type').value,
                amount: isNaN(amountVal) ? 0.0 : amountVal,
                counterparty: row.querySelector('.tx-counterparty').value.trim(),
                status: row.querySelector('.tx-status').value,
                timestamp: row.querySelector('.tx-timestamp').value.trim()
            });
        });
        
        return list;
    }

    // Render verdict and polished textual outputs
    function renderAnalysisResults(res) {
        // 1. Verdict Badge
        const verdict = res.evidence_verdict;
        badgeVerdict.innerText = verdict.toUpperCase().replace('_', ' ');
        
        if (verdict === 'consistent') {
            badgeVerdict.className = 'badge badge-large badge-success';
            verdictReason.innerText = 'Evidence supports customer claims.';
        } else if (verdict === 'inconsistent') {
            badgeVerdict.className = 'badge badge-large badge-warning';
            verdictReason.innerText = 'Discrepancy detected between history and claim.';
        } else {
            badgeVerdict.className = 'badge badge-large badge-danger';
            verdictReason.innerText = 'Insufficient details available to analyze.';
        }

        // 2. Metrics Setup
        valCaseType.innerText = res.case_type.toUpperCase().replace(/_/g, ' ');
        valDept.innerText = res.department.toUpperCase().replace(/_/g, ' ');

        // Severity
        const severity = res.severity;
        badgeSeverity.innerText = severity.toUpperCase();
        if (severity === 'low') badgeSeverity.className = 'badge badge-success';
        else if (severity === 'medium') badgeSeverity.className = 'badge badge-warning';
        else if (severity === 'high') badgeSeverity.className = 'badge badge-danger';
        else badgeSeverity.className = 'badge badge-critical'; // critical

        // Human Review
        const hr = res.human_review_required;
        badgeReview.innerText = hr ? 'YES' : 'NO';
        badgeReview.className = hr ? 'badge badge-warning' : 'badge badge-success';

        // 3. Confidence score & Progress Ring
        const confPercent = Math.round(res.confidence * 100);
        valConfidence.innerText = `${confPercent}%`;
        
        // Progress SVG Stroke computation
        const radius = 34;
        const circumference = 2 * Math.PI * radius; // 213.6
        const offset = circumference - (res.confidence * circumference);
        progressCircle.style.strokeDashoffset = offset;
        
        if (res.confidence >= 0.85) progressCircle.style.stroke = '#10b981'; // Green
        else if (res.confidence >= 0.70) progressCircle.style.stroke = '#f59e0b'; // Amber
        else progressCircle.style.stroke = '#ef4444'; // Red

        // Relevant Transaction
        valRelevantTx.innerText = res.relevant_transaction_id ? `Relevant TX: ${res.relevant_transaction_id}` : 'Relevant TX: None';

        // 4. Copilot Response Data
        outSummary.innerText = res.agent_summary;
        outAction.innerText = res.recommended_next_action;
        outReply.innerText = res.customer_reply;

        // Reason Codes
        reasonCodesList.innerHTML = '';
        const codes = res.reason_codes || [];
        if (codes.length > 0) {
            codes.forEach(c => {
                const span = document.createElement('span');
                span.className = 'badge badge-sm badge-neutral';
                span.innerText = c;
                reasonCodesList.appendChild(span);
            });
        } else {
            reasonCodesList.innerHTML = '<span class="badge badge-sm badge-neutral">None</span>';
        }

        // Cache indicators
        // We will detect cache hits based on latency or response headers. Let's make it show up if cache hit.
        // Actually, backend main.py does caching but response body doesn't explicitly return 'cached'.
        // We will just hide it unless the request finished in under 4ms (meaning cache hit).
    }

    // Load recent SQLite logs from API
    async function loadLogs() {
        try {
            const response = await fetch(`/api/logs?page=${currentPage}&limit=${limit}`);
            if (response.ok) {
                const logs = await response.json();
                
                const totalRequests = logs.total_requests || 0;
                logCounterText.innerText = `${totalRequests} audits registered`;
                
                totalPages = Math.ceil(totalRequests / limit) || 1;
                
                // Adjust currentPage if it goes out of bounds
                if (currentPage > totalPages) {
                    currentPage = totalPages;
                    loadLogs();
                    return;
                }
                
                // Update pagination status
                pageInfo.innerText = `Page ${currentPage} of ${totalPages}`;
                prevPageBtn.disabled = (currentPage === 1);
                nextPageBtn.disabled = (currentPage === totalPages);
                
                const rows = logs.recent_logs || [];
                if (rows.length === 0) {
                    logsTbody.innerHTML = `
                        <tr>
                            <td colspan="11" class="empty-table-state">No requests audited yet. Initiate a ticket analysis above to populate audit log.</td>
                        </tr>
                    `;
                    return;
                }

                logsTbody.innerHTML = '';
                rows.forEach(log => {
                    const tr = document.createElement('tr');
                    
                    const timeLocal = new Date(log.ts + 'Z').toLocaleTimeString();
                    const verdictClass = log.verdict === 'consistent' ? 'badge-success' : (log.verdict === 'inconsistent' ? 'badge-warning' : 'badge-danger');
                    const severityClass = log.severity === 'critical' ? 'badge-critical' : (log.severity === 'high' ? 'badge-danger' : (log.severity === 'medium' ? 'badge-warning' : 'badge-success'));
                    const isEscalated = log.human_review === 1;
                    const usedLLM = log.used_llm === 1;
                    
                    // Highlight latency
                    let latencyClass = '';
                    if (log.latency_ms > 4000) latencyClass = 'badge-danger';
                    else if (log.latency_ms > 2000) latencyClass = 'badge-warning';
                    else if (log.latency_ms < 10) latencyClass = 'badge-info'; // cache hit

                    tr.innerHTML = `
                        <td><strong>${timeLocal}</strong></td>
                        <td><code>${log.ticket_id}</code></td>
                        <td><span class="badge badge-sm ${verdictClass}">${log.verdict}</span></td>
                        <td><code>${log.case_type}</code></td>
                        <td><span class="badge badge-sm ${severityClass}">${log.severity}</span></td>
                        <td><code>${log.department}</code></td>
                        <td><span class="badge badge-sm ${isEscalated ? 'badge-warning' : 'badge-neutral'}">${isEscalated ? 'ESC' : 'SLA'}</span></td>
                        <td><span class="badge badge-sm ${usedLLM ? 'badge-success' : 'badge-neutral'}">${usedLLM ? 'Groq' : 'Local'}</span></td>
                        <td>${log.groq_attempts}</td>
                        <td><code>${log.groq_last_alias || '-'}</code></td>
                        <td><span class="badge badge-sm ${latencyClass}">${log.latency_ms} ms</span></td>
                    `;
                    
                    logsTbody.appendChild(tr);
                });
            }
        } catch (err) {
            console.error('Failed to load logs:', err);
        }
    }
});
