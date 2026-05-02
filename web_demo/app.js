// DWSIM Local Agent Workbench - Frontend Application

const API_BASE = 'http://127.0.0.1:8899';

// State
let currentRunId = null;
let startTime = null;
let elapsedTimer = null;
let fullscreenKeyHandler = null;
let selectedPromptKey = 'h2_co2';

const SAMPLE_PROMPTS = {
    h2_co2: 'Build H2 and CO2 feeds, mix them, cool the mixed stream to 300 K, then send it to a conversion reactor that converts CO2 and H2 to methanol and water. Use Peng-Robinson, 0.5 kg/s H2, 0.5 kg/s CO2, 350 K, 1 atm, and 10% CO2 conversion. Report the created case file, outlet conditions, and duties.',
    distillation: 'Create a binary benzene and toluene shortcut distillation column in DWSIM. Use a 1 kg/s feed at 360 K and 1 atm with 50 mol% benzene and 50 mol% toluene, connect the feed to the column, and create distillate and bottoms streams. Save the generated DWSIM case file and report only real available stream and column data.'
};

// DOM Elements
const backendStatus = document.getElementById('backend-status');
const bobStatus = document.getElementById('bob-status');
const runStatusContainer = document.getElementById('run-status-container');
const runStatus = document.getElementById('run-status');
const elapsedTime = document.getElementById('elapsed-time');
const modeSelect = document.getElementById('mode-select');
const modeDescription = document.getElementById('mode-description');
const promptInput = document.getElementById('prompt-input');
const promptPicks = document.querySelectorAll('.prompt-pick');
const runButton = document.getElementById('run-button');
const resetButton = document.getElementById('reset-button');
const workflowDiagram = document.getElementById('workflow-diagram');
const agentTimeline = document.getElementById('agent-timeline');
const resultsContainer = document.getElementById('results-container');

// Initialize
document.addEventListener('DOMContentLoaded', () => {
    checkBackendHealth();
    checkBobProvider();
    setupEventListeners();
});

// Event Listeners
function setupEventListeners() {
    runButton.addEventListener('click', runSimulation);
    resetButton.addEventListener('click', resetWorkbench);
    modeSelect.addEventListener('change', updateModeDescription);
    promptPicks.forEach(button => {
        button.addEventListener('click', () => selectSamplePrompt(button.getAttribute('data-prompt-key')));
    });
}

// Update mode description
function updateModeDescription() {
    const mode = modeSelect.value;
    const rolePicker = document.getElementById('role-picker-group');
    const budgetGroup = document.getElementById('bob-budget-group');
    if (mode === 'mixed') {
        modeDescription.innerHTML = '<strong>Mixed Roles:</strong> Pick per agent whether to use real Bob, deterministic Python, or skip the role. Builder always runs through MCP. Designer is required.';
        if (rolePicker) rolePicker.style.display = '';
        if (budgetGroup) budgetGroup.style.display = '';
    } else if (mode === 'bob_live') {
        modeDescription.innerHTML = '<strong>Bob Live Orchestrator:</strong> Calls the local Bob shell for thinking/planning roles, then each stage uses visible DWSIM MCP tools. Use this for untested prompts within MCP-supported object types.';
        if (rolePicker) rolePicker.style.display = 'none';
        if (budgetGroup) budgetGroup.style.display = '';
    } else {
        modeDescription.innerHTML = '<strong>Deterministic Local Regression:</strong> Fixed two-prompt regression harness. It still executes DWSIM through MCP, but it does not infer arbitrary new processes.';
        if (rolePicker) rolePicker.style.display = 'none';
        if (budgetGroup) budgetGroup.style.display = 'none';
    }
}

function readRolesConfig() {
    const config = {};
    document.querySelectorAll('.role-select').forEach(sel => {
        const role = sel.getAttribute('data-role');
        if (role) config[role] = sel.value;
    });
    return config;
}

function readBobBudget() {
    const t = parseInt(document.getElementById('bob-timeout')?.value, 10);
    const c = parseInt(document.getElementById('bob-max-coins')?.value, 10);
    return {
        bob_timeout: Number.isFinite(t) ? t : 600,
        max_coins: Number.isFinite(c) ? c : 3,
    };
}

function selectSamplePrompt(key) {
    if (!SAMPLE_PROMPTS[key]) return;
    selectedPromptKey = key;
    promptInput.value = SAMPLE_PROMPTS[key];
    promptPicks.forEach(button => {
        button.classList.toggle('active', button.getAttribute('data-prompt-key') === key);
    });
    promptInput.focus();
}

// Backend Health Check
async function checkBackendHealth() {
    try {
        const response = await fetch(`${API_BASE}/health`);
        const data = await response.json();
        
        if (data.status === 'healthy') {
            backendStatus.textContent = 'Online';
            backendStatus.className = 'status-badge status-online';
            runButton.disabled = false;
        } else {
            throw new Error('Backend unhealthy');
        }
    } catch (error) {
        backendStatus.textContent = 'Offline';
        backendStatus.className = 'status-badge status-offline';
        runButton.disabled = true;
        console.error('Backend health check failed:', error);
    }
}

// Check Bob Provider
async function checkBobProvider() {
    try {
        const response = await fetch(`${API_BASE}/api/bob-provider`);
        const data = await response.json();
        
        if (data.available) {
            bobStatus.textContent = `CLI Installed (${data.version})`;
            bobStatus.className = 'status-badge status-online';
            bobStatus.title = data.runtime_note || 'Bob CLI command is installed; live calls may still require IDE authentication.';
        } else {
            bobStatus.textContent = 'Offline';
            bobStatus.className = 'status-badge status-offline';
            bobStatus.title = data.error || 'Bob provider not available';
        }
    } catch (error) {
        bobStatus.textContent = 'Unknown';
        bobStatus.className = 'status-badge status-unknown';
        console.error('Bob provider check failed:', error);
    }
}

// Run Simulation
async function runSimulation() {
    const prompt = promptInput.value.trim();
    const mode = modeSelect.value;
    
    if (!prompt) {
        alert('Please enter a process request prompt');
        return;
    }
    
    // Update UI to running state
    setRunningState();
    
    // Show pending timeline
    showPendingTimeline(mode);
    
    // Select endpoint based on mode and assemble payload
    let endpoint;
    let payload;
    if (mode === 'mixed') {
        endpoint = '/api/run-mixed-demo';
        payload = { prompt, roles: readRolesConfig(), ...readBobBudget() };
    } else if (mode === 'bob_live') {
        endpoint = '/api/run-bob-demo';
        payload = { prompt, ...readBobBudget() };
    } else {
        endpoint = '/api/run-demo';
        payload = { prompt };
    }

    try {
        const response = await fetch(`${API_BASE}${endpoint}`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify(payload),
        });
        
        const data = await response.json();
        
        // Stop elapsed timer
        stopElapsedTimer();
        
        if (data.success) {
            setSuccessState();
            displayResults(data);
        } else {
            setErrorState();
            displayError(data);
        }
    } catch (error) {
        stopElapsedTimer();
        setErrorState();
        displayError({
            success: false,
            errors: [`Network error: ${error.message}`],
        });
        console.error('Simulation failed:', error);
    }
}

// Reset Workbench
function resetWorkbench() {
    // Reset state
    currentRunId = null;
    stopElapsedTimer();
    
    // Reset UI
    runStatusContainer.style.display = 'none';
    runStatus.textContent = 'Idle';
    runStatus.className = 'status-badge';
    elapsedTime.textContent = '';
    
    // Clear diagram
    workflowDiagram.innerHTML = '<div class="diagram-placeholder">Run a simulation to see the process diagram</div>';
    
    // Clear timeline
    agentTimeline.innerHTML = '<div class="timeline-placeholder">Agent events will appear here during execution</div>';
    
    // Clear results
    resultsContainer.innerHTML = '<div class="results-placeholder">No results yet. Run a simulation to see output.</div>';
    
    // Re-enable run button
    runButton.disabled = false;
    setPromptPickDisabled(false);
}

// UI State Management
function setRunningState() {
    runStatusContainer.style.display = 'flex';
    runStatus.textContent = 'Running';
    runStatus.className = 'status-badge status-running';
    runButton.disabled = true;
    setPromptPickDisabled(true);
    
    // Start elapsed timer
    startTime = Date.now();
    elapsedTimer = setInterval(updateElapsedTime, 100);
}

function setSuccessState() {
    runStatus.textContent = 'Success';
    runStatus.className = 'status-badge status-success';
    runButton.disabled = false;
    setPromptPickDisabled(false);
}

function setErrorState() {
    runStatus.textContent = 'Error';
    runStatus.className = 'status-badge status-error';
    runButton.disabled = false;
    setPromptPickDisabled(false);
}

function setPromptPickDisabled(disabled) {
    promptPicks.forEach(button => {
        button.disabled = disabled;
    });
}

function updateElapsedTime() {
    if (startTime) {
        const elapsed = (Date.now() - startTime) / 1000;
        elapsedTime.textContent = `${elapsed.toFixed(1)}s`;
    }
}

function stopElapsedTimer() {
    if (elapsedTimer) {
        clearInterval(elapsedTimer);
        elapsedTimer = null;
    }
}

// Timeline Display
function showPendingTimeline(mode) {
    const isBobMode = mode === 'bob_live';
    const isMixed = mode === 'mixed';
    const roles = isMixed ? readRolesConfig() : null;

    const roleLabel = (role, fallbackBob, fallbackDet) =>
        isMixed ? `(${(roles && roles[role]) || 'auto'})`
                : isBobMode ? fallbackBob : fallbackDet;

    const pendingAgents = [
        { agent: 'Orchestrator', message: `Interpreting request ${roleLabel('orchestrator', '— Bob', '— deterministic')}`, status: 'running', mcp_tool: 'dwsim_get_capabilities' },
        { agent: 'Designer', message: `Producing FlowsheetSpec ${roleLabel('designer', '— Bob', '— deterministic')}`, status: 'pending', mcp_tool: 'dwsim_get_flowsheet_spec_schema + dwsim_inspect_object_ports' },
        { agent: 'Validator', message: `Validating spec ${roleLabel('validator', '— Bob + MCP', '— MCP')}`, status: 'pending', mcp_tool: 'dwsim_validate_flowsheet_spec' },
        { agent: 'Builder Planner', message: `Planning build ${roleLabel('builder_planner', '— Bob', '— skipped')}`, status: 'pending', mcp_tool: 'dwsim_get_capabilities' },
        { agent: 'Builder', message: 'Creating DWSIM case via MCP...', status: 'pending', mcp_tool: 'dwsim_create_flowsheet_from_spec' },
        { agent: 'Reporter', message: `Formatting report ${roleLabel('reporter', '— Bob', '— deterministic')}`, status: 'pending', mcp_tool: 'dwsim_format_flowsheet_report' },
    ];
    
    agentTimeline.innerHTML = pendingAgents.map(event => `
        <div class="timeline-event event-${event.status}">
            <div class="event-agent">${event.agent}${event.mcp_tool ? '<span class="mcp-badge">MCP</span>' : ''}</div>
            <div class="event-message">${event.message}</div>
            ${event.mcp_tool ? `<div class="event-tool">${escapeHtml(event.mcp_tool)}</div>` : ''}
        </div>
    `).join('');
}

function displayTimeline(events) {
    if (!events || events.length === 0) {
        agentTimeline.innerHTML = '<div class="timeline-placeholder">No events recorded</div>';
        return;
    }
    
    agentTimeline.innerHTML = events.map(event => {
        const status = event.status || 'completed';
        const timestamp = event.timestamp ? new Date(event.timestamp).toLocaleTimeString() : '';
        const message = humanizeWorkflowText(event.message);
        const isBobCall = event.bob_call === true;
        const bobBadge = isBobCall ? '<span class="bob-badge">BOB</span>' : '';
        const mcpCalls = getMcpCallsFromEvent(event);
        const mcpTool = mcpCalls[0]?.tool;
        const mcpBadge = mcpCalls.length > 0
            ? `<span class="mcp-badge" title="${escapeAttribute(mcpTool)}">MCP</span>`
            : '';
        const elapsed = event.elapsed_seconds ? ` (${event.elapsed_seconds.toFixed(1)}s)` : '';
        const toolLine = mcpCalls.length > 0
            ? `<div class="event-tool">${mcpCalls.map(formatMcpCallLine).join('<br>')}</div>`
            : '';
        
        return `
            <div class="timeline-event event-${status}">
                <div class="event-agent">${escapeHtml(event.agent)} ${bobBadge}${mcpBadge}</div>
                <div class="event-message">${escapeHtml(message)}${elapsed}</div>
                ${toolLine}
                ${timestamp ? `<div class="event-timestamp">${timestamp}</div>` : ''}
            </div>
        `;
    }).join('');
}

// Workflow Diagram Display
function displayWorkflowDiagram(workflow, spec) {
    const objectTypes = new Set((spec?.objects || []).map(obj => obj.type));
    const compounds = (spec?.compounds || []).join(' ').toLowerCase();
    const looksLikeH2Co2 = objectTypes.has('Mixer') &&
        objectTypes.has('Cooler') &&
        objectTypes.has('ConversionReactor') &&
        (compounds.includes('hydrogen') || compounds.includes('h2')) &&
        (compounds.includes('carbon dioxide') || compounds.includes('co2'));
    const looksLikeColumn = objectTypes.has('ShortcutColumn');

    if (workflow === 'h2_co2_conversion_reactor' || looksLikeH2Co2) {
        workflowDiagram.innerHTML = `
            <div class="process-diagram">
H2_FEED  \\
          -> MIXER -> MIXED -> COOLER -> COOLED -> REACTOR -> OUTLET_VAPOR
CO2_FEED /                         |                    \\
                                   QCOOLER               -> OUTLET_LIQUID
            </div>
        `;
    } else if (workflow === 'distillation' || looksLikeColumn) {
        workflowDiagram.innerHTML = `
            <div class="process-diagram">
FEED -> SHORTCUT COLUMN -> DISTILLATE
                         \\
                          -> BOTTOMS
            </div>
        `;
    } else if (spec?.connections?.length) {
        workflowDiagram.innerHTML = `
            <div class="process-diagram">${escapeHtml(formatSpecDiagram(spec))}</div>
        `;
    } else {
        workflowDiagram.innerHTML = `<div class="diagram-placeholder">Workflow: ${escapeHtml(workflow)}</div>`;
    }
}

function formatSpecDiagram(spec) {
    const objectById = new Map((spec.objects || []).map(obj => [obj.id, obj]));
    const typeLabel = id => {
        const obj = objectById.get(id);
        return obj ? `${id} [${obj.type}]` : id;
    };
    const title = spec.name ? `${spec.name}\n\n` : '';
    const lines = (spec.connections || []).map(conn => {
        const from = typeLabel(conn.from);
        const to = typeLabel(conn.to);
        return `${from}.${conn.from_port} -> ${to}.${conn.to_port}`;
    });
    return title + lines.join('\n');
}

// Results Display
function displayResults(data) {
    currentRunId = data.run_id;
    
    // Display timeline
    if (data.events) {
        displayTimeline(data.events);
    }
    
    // Display workflow diagram
    if (data.workflow) {
        displayWorkflowDiagram(data.workflow, data.spec);
    }
    
    // Build results sections
    const sections = [];
    
    // Run Info
    sections.push(createRunInfoSection(data));

    // MCP Activity
    if (data.events) {
        const mcpSection = createMcpActivitySection(data.events);
        if (mcpSection) sections.push(mcpSection);
    }
    
    // Case File
    if (data.case_file) {
        sections.push(createCaseFileSection(data.case_file));
    }
    
    // Streams
    if (data.streams) {
        sections.push(createStreamsSection(data.streams));
    }
    
    // Units
    if (data.units) {
        sections.push(createUnitsSection(data.units));
    }
    
    // Warnings
    if (data.warnings && data.warnings.length > 0) {
        sections.push(createWarningsSection(data.warnings));
    }
    
    // Markdown Report
    if (data.markdown_report) {
        sections.push(createMarkdownSection(data.markdown_report));
    }
    
    // Raw JSON
    sections.push(createRawJsonSection(data));
    
    resultsContainer.innerHTML = sections.join('');
    
    // Add toggle functionality
    setupResultToggles();
    setupFullscreenButtons();
    setupCaseFileButtons();
}

function createRunInfoSection(data) {
    const workflow = workflowLabel(data.workflow);
    return `
        <div class="result-section">
            <div class="result-header">
                <div class="result-title">Run Information</div>
            </div>
            <div class="result-content">
                <div class="kv-list">
                    ${data.run_id ? `<div class="kv-item"><span class="kv-key">Run ID:</span><span class="kv-value">${escapeHtml(data.run_id)}</span></div>` : ''}
                    <div class="kv-item"><span class="kv-key">Agent Mode:</span><span class="kv-value">${getAgentModeLabel()}</span></div>
                    ${data.workflow ? `<div class="kv-item"><span class="kv-key">Detected Process:</span><span class="kv-value">${escapeHtml(workflow)}</span></div>` : ''}
                    ${hasBobCalls(data.events) ? `<div class="kv-item"><span class="kv-key">Bob Calls:</span><span class="kv-value">${countBobCalls(data.events)} real Bob agent calls</span></div>` : ''}
                    ${hasMcpCalls(data.events) ? `<div class="kv-item"><span class="kv-key">MCP Tools:</span><span class="kv-value">${countMcpCalls(data.events)} DWSIM MCP calls</span></div>` : ''}
                </div>
            </div>
        </div>
    `;
}

function createMcpActivitySection(events) {
    const mcpEvents = (events || [])
        .flatMap(event => getMcpCallsFromEvent(event).map(call => ({
            agent: event.agent || 'Agent',
            status: call.success === false ? 'failed' : (event.status || 'completed'),
            tool: call.tool,
            label: call.label,
            transport: call.transport || 'stdio',
            server: call.server || 'dwsim_mcp_server.py',
            message: event.message || '',
        })));

    if (mcpEvents.length === 0) return '';

    const rows = mcpEvents.map(item => `
        <tr>
            <td>${escapeHtml(item.agent)}</td>
            <td><span class="tool-name">${escapeHtml(item.tool)}</span></td>
            <td>${escapeHtml(item.label || '')}</td>
            <td>${escapeHtml(item.transport)}</td>
            <td>${escapeHtml(item.server)}</td>
            <td>${escapeHtml(item.status)}</td>
        </tr>
    `).join('');

    return `
        <div class="result-section">
            <div class="result-header">
                <div class="result-title">MCP Activity</div>
            </div>
            <div class="result-content">
                <table class="data-table">
                    <thead>
                        <tr>
                            <th>Agent</th>
                            <th>MCP Tool</th>
                            <th>Label</th>
                            <th>Transport</th>
                            <th>Server</th>
                            <th>Status</th>
                        </tr>
                    </thead>
                    <tbody>${rows}</tbody>
                </table>
            </div>
        </div>
    `;
}

function createCaseFileSection(caseFile) {
    return `
        <div class="result-section">
            <div class="result-header">
                <div class="result-title">DWSIM Case File</div>
                <button type="button" class="result-action" data-open-dwsim-file="${escapeAttribute(caseFile)}" title="Open this generated case in DWSIM">
                    Open in DWSIM
                </button>
            </div>
            <div class="result-content">
                <div class="code-block">${escapeHtml(caseFile)}</div>
            </div>
        </div>
    `;
}

function createStreamsSection(streams) {
    const streamIds = Object.keys(streams);
    
    if (streamIds.length === 0) {
        return '';
    }
    
    const streamRows = streamIds.map(id => {
        const stream = streams[id];
        const temp = stream.temperature_K;
        const pressure = stream.pressure_Pa;
        const massflow = stream.massflow_kg_s;
        const molarflow = stream.molarflow_mol_s;
        
        // Check if this is a highlighted stream
        const isHighlighted = ['COOLED', 'OUTLET_VAPOR', 'DISTILLATE', 'BOTTOMS'].includes(id);
        const rowClass = isHighlighted ? 'highlight' : '';
        
        return `
            <tr>
                <td class="${rowClass}">${escapeHtml(id)}</td>
                <td class="${id === 'COOLED' ? 'highlight' : ''}">${formatNumber(temp, 2)}</td>
                <td>${formatNumber(pressure, 0)}</td>
                <td>${formatNumber(massflow, 4)}</td>
                <td>${formatNumber(molarflow, 4)}</td>
            </tr>
        `;
    }).join('');
    
    // Composition details
    const compositionDetails = streamIds.map(id => {
        const stream = streams[id];
        if (!stream.composition_mole_frac) return '';
        
        const compounds = Object.keys(stream.composition_mole_frac);
        if (compounds.length === 0) return '';
        
        const compRows = compounds.map(compound => {
            const value = stream.composition_mole_frac[compound];
            // Highlight methanol and water in OUTLET_VAPOR
            const isHighlighted = id === 'OUTLET_VAPOR' && (compound === 'Methanol' || compound === 'Water');
            const cellClass = isHighlighted ? 'highlight' : '';
            
            return `
                <tr>
                    <td>${escapeHtml(compound)}</td>
                    <td class="${cellClass}">${formatNumber(value, 6)}</td>
                </tr>
            `;
        }).join('');
        
        return `
            <div style="margin-top: 1rem;">
                <strong>${escapeHtml(id)} Composition:</strong>
                <table class="data-table" style="margin-top: 0.5rem;">
                    <thead>
                        <tr>
                            <th>Compound</th>
                            <th>Mole Fraction</th>
                        </tr>
                    </thead>
                    <tbody>
                        ${compRows}
                    </tbody>
                </table>
            </div>
        `;
    }).join('');
    
    return `
        <div class="result-section">
            <div class="result-header">
                <div class="result-title">Stream Results</div>
                <button type="button" class="result-action" data-fullscreen-source="stream-results-content" title="Open stream results full screen">
                    Full Screen
                </button>
            </div>
            <div class="result-content" id="stream-results-content">
                <table class="data-table">
                    <thead>
                        <tr>
                            <th>Stream ID</th>
                            <th>Temperature (K)</th>
                            <th>Pressure (Pa)</th>
                            <th>Mass Flow (kg/s)</th>
                            <th>Molar Flow (mol/s)</th>
                        </tr>
                    </thead>
                    <tbody>
                        ${streamRows}
                    </tbody>
                </table>
                ${compositionDetails}
            </div>
        </div>
    `;
}

function createUnitsSection(units) {
    const unitIds = Object.keys(units);
    
    if (unitIds.length === 0) {
        return '';
    }
    
    const unitRows = unitIds.map(id => {
        const unit = units[id];
        const type = unit.type || 'N/A';
        const duty = unit.duty_W;
        
        // Highlight important duties
        const isHighlighted = ['COOLER', 'QCOOLER', 'REACTOR'].includes(id);
        const dutyClass = isHighlighted ? 'highlight' : '';
        
        return `
            <tr>
                <td>${escapeHtml(id)}</td>
                <td>${escapeHtml(type)}</td>
                <td class="${dutyClass}">${formatNumber(duty, 2)}</td>
            </tr>
        `;
    }).join('');

    const unitDetails = unitIds.map(id => {
        const unit = units[id];
        const detailKeys = [
            ['condenser_duty_W', 'Condenser Duty (W)'],
            ['reboiler_duty_W', 'Reboiler Duty (W)'],
            ['reflux_ratio', 'Reflux Ratio'],
            ['minimum_reflux_ratio', 'Minimum Reflux Ratio'],
            ['minimum_stages', 'Minimum Stages'],
            ['configuration_status', 'Configuration Status'],
        ].filter(([key]) => unit[key] !== undefined && unit[key] !== null);

        if (detailKeys.length === 0) return '';

        const rows = detailKeys.map(([key, label]) => `
            <div class="kv-item">
                <span class="kv-key">${escapeHtml(label)}:</span>
                <span class="kv-value">${escapeHtml(formatText(unit[key]))}</span>
            </div>
        `).join('');

        return `
            <div class="unit-detail">
                <strong>${escapeHtml(id)} Details</strong>
                <div class="kv-list">${rows}</div>
            </div>
        `;
    }).join('');
    
    return `
        <div class="result-section">
            <div class="result-header">
                <div class="result-title">Unit Operations</div>
            </div>
            <div class="result-content">
                <table class="data-table">
                    <thead>
                        <tr>
                            <th>Unit ID</th>
                            <th>Type</th>
                            <th>Duty (W)</th>
                        </tr>
                    </thead>
                    <tbody>
                        ${unitRows}
                    </tbody>
                </table>
                ${unitDetails}
            </div>
        </div>
    `;
}

function createWarningsSection(warnings) {
    const notes = warnings
        .map(formatWarning)
        .filter(Boolean);

    if (notes.length === 0) {
        return '';
    }

    const warningItems = notes.map(w => `<li class="warning-item">${escapeHtml(w)}</li>`).join('');
    
    return `
        <div class="result-section">
            <div class="result-header">
                <div class="result-title">Simulation Notes</div>
            </div>
            <div class="result-content">
                <ul class="warning-list">${warningItems}</ul>
            </div>
        </div>
    `;
}

function createMarkdownSection(markdown) {
    return `
        <div class="result-section">
            <div class="result-header">
                <div class="result-title">Report</div>
            </div>
            <div class="result-content">
                <div class="code-block">${escapeHtml(markdown)}</div>
            </div>
        </div>
    `;
}

function createRawJsonSection(data) {
    return `
        <div class="result-section">
            <div class="result-header" data-toggle="raw-json">
                <div class="result-title">Raw JSON Response</div>
                <div class="result-toggle">v</div>
            </div>
            <div class="result-content collapsed" id="raw-json-content">
                <div class="code-block">${escapeHtml(JSON.stringify(data, null, 2))}</div>
            </div>
        </div>
    `;
}

// Error Display
function displayError(data) {
    // Display timeline if available
    if (data.events) {
        displayTimeline(data.events);
    }
    
    const errorItems = (data.errors || ['Unknown error occurred']).map(e =>
        `<li class="error-item">${escapeHtml(formatError(e))}</li>`
    ).join('');
    
    resultsContainer.innerHTML = `
        <div class="result-section">
            <div class="result-header">
                <div class="result-title">Execution Failed</div>
            </div>
            <div class="result-content">
                <ul class="error-list">${errorItems}</ul>
            </div>
        </div>
        <div class="result-section">
            <div class="result-header" data-toggle="error-json">
                <div class="result-title">Full Response</div>
                <div class="result-toggle">v</div>
            </div>
            <div class="result-content collapsed" id="error-json-content">
                <div class="code-block">${escapeHtml(JSON.stringify(data, null, 2))}</div>
            </div>
        </div>
    `;
    
    setupResultToggles();
}

// Result Section Toggles
function setupResultToggles() {
    document.querySelectorAll('.result-header[data-toggle]').forEach(header => {
        header.addEventListener('click', () => {
            const toggleId = header.getAttribute('data-toggle');
            const content = document.getElementById(`${toggleId}-content`);
            const toggle = header.querySelector('.result-toggle');
            
            if (content) {
                content.classList.toggle('collapsed');
                toggle.textContent = content.classList.contains('collapsed') ? 'v' : '^';
            }
        });
    });
}

function setupFullscreenButtons() {
    document.querySelectorAll('[data-fullscreen-source]').forEach(button => {
        button.addEventListener('click', event => {
            event.stopPropagation();
            const sourceId = button.getAttribute('data-fullscreen-source');
            const source = document.getElementById(sourceId);
            if (!source) return;
            openResultFullscreen('Stream Results', source.innerHTML);
        });
    });
}

function setupCaseFileButtons() {
    document.querySelectorAll('[data-open-dwsim-file]').forEach(button => {
        button.addEventListener('click', event => {
            event.stopPropagation();
            openDwsimFile(button.getAttribute('data-open-dwsim-file'), button);
        });
    });
}

async function openDwsimFile(caseFile, button) {
    const originalText = button.textContent;
    button.disabled = true;
    button.textContent = 'Opening...';

    try {
        const response = await fetch(`${API_BASE}/api/open-dwsim-file`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({ file_path: caseFile }),
        });
        const data = await response.json();

        if (!response.ok || !data.success) {
            throw new Error((data.errors || ['Open request failed']).join('; '));
        }

        button.textContent = 'Opened';
        setTimeout(() => {
            button.textContent = originalText;
            button.disabled = false;
        }, 1600);
    } catch (error) {
        button.textContent = 'Open Failed';
        button.title = error.message;
        setTimeout(() => {
            button.textContent = originalText;
            button.disabled = false;
        }, 2200);
        console.error('Opening DWSIM file failed:', error);
    }
}

function openResultFullscreen(title, contentHtml) {
    closeResultFullscreen();

    const overlay = document.createElement('div');
    overlay.className = 'result-fullscreen-overlay';
    overlay.setAttribute('role', 'dialog');
    overlay.setAttribute('aria-modal', 'true');
    overlay.innerHTML = `
        <div class="result-fullscreen-shell">
            <div class="result-fullscreen-header">
                <div>
                    <div class="result-fullscreen-eyebrow">Simulation Results</div>
                    <h2>${escapeHtml(title)}</h2>
                </div>
                <button type="button" class="result-action" data-close-fullscreen title="Close full screen view">
                    Close
                </button>
            </div>
            <div class="result-fullscreen-body">
                ${contentHtml}
            </div>
        </div>
    `;

    document.body.appendChild(overlay);
    document.body.classList.add('fullscreen-open');

    overlay.addEventListener('click', event => {
        if (event.target === overlay) {
            closeResultFullscreen();
        }
    });

    overlay.querySelector('[data-close-fullscreen]').addEventListener('click', closeResultFullscreen);

    fullscreenKeyHandler = event => {
        if (event.key === 'Escape') {
            closeResultFullscreen();
        }
    };
    document.addEventListener('keydown', fullscreenKeyHandler);
}

function closeResultFullscreen() {
    const existing = document.querySelector('.result-fullscreen-overlay');
    if (existing) {
        existing.remove();
    }
    document.body.classList.remove('fullscreen-open');
    if (fullscreenKeyHandler) {
        document.removeEventListener('keydown', fullscreenKeyHandler);
        fullscreenKeyHandler = null;
    }
}

// Utility Functions
function formatNumber(value, digits) {
    if (typeof value !== 'number' || !Number.isFinite(value)) {
        return 'N/A';
    }
    return value.toFixed(digits);
}

function formatText(value) {
    if (value === null || value === undefined) {
        return 'N/A';
    }
    if (typeof value === 'string') {
        return value;
    }
    if (typeof value === 'number' || typeof value === 'boolean') {
        return String(value);
    }
    return JSON.stringify(value);
}

function workflowLabel(workflow) {
    const labels = {
        h2_co2_conversion_reactor: 'H2/CO2 methanol conversion route',
        distillation: 'Benzene/toluene shortcut distillation route',
    };
    return labels[workflow] || formatText(workflow);
}

function humanizeWorkflowText(text) {
    const value = formatText(text);
    return value.replace(
        'Selected workflow: h2_co2_conversion_reactor',
        'Selected process route: H2/CO2 methanol conversion'
    ).replace(
        'Selected workflow: distillation',
        'Selected process route: shortcut distillation'
    );
}

function formatWarning(warning) {
    const value = formatText(warning);
    if (/deterministic .* workflow template/i.test(value)) {
        return '';
    }
    if (/future versions .* bob\/llm/i.test(value)) {
        return '';
    }
    const packageMatch = value.match(/Property package added as '([^']+)' \(mapped from '([^']+)'\)/);
    if (packageMatch) {
        return `Thermo package resolved to DWSIM package "${packageMatch[1]}" from requested "${packageMatch[2]}".`;
    }
    return value;
}

function formatError(error) {
    const value = formatText(error);
    if (/BFF authentication failed/i.test(value) || /127\.0\.0\.1:9/i.test(value)) {
        return 'Bob CLI was called, but the local Bob IDE/BFF authentication service refused the connection. Open/sign in to Bob IDE or switch to Deterministic Local Regression for a no-Bob run.';
    }
    return value;
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = formatText(text);
    return div.innerHTML;
}

function escapeAttribute(text) {
    return escapeHtml(text).replace(/`/g, '&#96;');
}

function getAgentModeLabel() {
    const mode = modeSelect.value;
    if (mode === 'bob_live') return 'Bob Live Orchestrator';
    if (mode === 'mixed') {
        const config = readRolesConfig();
        const summary = Object.entries(config)
            .filter(([role]) => role !== 'builder')
            .map(([role, value]) => `${role}:${value}`)
            .join(', ');
        return `Mixed Roles (${summary})`;
    }
    return 'Fixed Regression Harness';
}

function hasBobCalls(events) {
    return events && events.some(e => e.bob_call === true);
}

function countBobCalls(events) {
    if (!events) return 0;
    return events.filter(e => e.bob_call === true).length;
}

function hasMcpCalls(events) {
    return events && events.some(e => getMcpCallsFromEvent(e).length > 0);
}

function countMcpCalls(events) {
    if (!events) return 0;
    return events.reduce((count, event) => count + getMcpCallsFromEvent(event).length, 0);
}

function getMcpCallsFromEvent(event) {
    const calls = [];
    const dataCalls = event.data?.mcp_tool_calls;
    if (Array.isArray(dataCalls)) {
        dataCalls.forEach(call => {
            if (call?.tool && String(call.tool).startsWith('dwsim_')) {
                calls.push({
                    tool: call.tool,
                    label: call.label || call.object_type,
                    transport: call.transport,
                    server: call.server,
                    success: call.success,
                });
            }
        });
    }

    const directTool = event.data?.mcp_tool || event.provider_metadata?.tool;
    if (directTool && String(directTool).startsWith('dwsim_') && !calls.some(call => call.tool === directTool)) {
        calls.push({
            tool: directTool,
            transport: event.data?.mcp_transport || event.provider_metadata?.transport,
            server: event.data?.mcp_server || event.provider_metadata?.server,
            success: event.status !== 'failed',
        });
    }

    return calls;
}

function formatMcpCallLine(call) {
    const label = call.label ? ` [${escapeHtml(call.label)}]` : '';
    const transport = call.transport ? ` via ${escapeHtml(call.transport)}` : '';
    const server = call.server ? ` on ${escapeHtml(call.server)}` : '';
    return `${escapeHtml(call.tool)}${label}${transport}${server}`;
}

// Made with Bob
