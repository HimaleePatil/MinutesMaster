// DOM Elements
const themeToggle = document.getElementById('theme-toggle');
const moonIcon = document.getElementById('moon-icon');
const clockDisplay = document.getElementById('meeting-clock');
const mainActionBtn = document.getElementById('main-action-btn');
const statusDot = document.getElementById('status-dot');
const statusText = document.getElementById('status-text');
const transcriptContainer = document.getElementById('transcript-container');
const emptyState = document.getElementById('transcript-empty-state');
const speakingIndicator = document.getElementById('speaking-indicator');
const participantList = document.getElementById('participant-list');
const audioBars = document.getElementById('audio-bars');
const noiseFilterToggle = document.getElementById('noise-filter-toggle');

const summaryPanel = document.getElementById('summary-panel');
const summaryContent = document.getElementById('summary-content');
const closeSummaryBtn = document.getElementById('close-summary-btn');
const newMeetingBtn = document.getElementById('new-meeting-btn');
const exportPdfBtn = document.getElementById('export-pdf-btn');
const exportDocxBtn = document.getElementById('export-docx-btn');
const toastContainer = document.getElementById('toast-container');

// State
let ws = null;
let isRecording = false;
let meetingTimer = null;
let secondsElapsed = 0;
let speakersInfo = new Map(); // speaker_id -> color_index
let lastTranscriptLine = null;
let currentSessionId = null;
const MAX_BARS = 20;

// Color palette mapping
const speakerColors = [
    'var(--speaker-1)', 'var(--speaker-2)', 'var(--speaker-3)', 
    'var(--speaker-4)', 'var(--speaker-5)', 'var(--speaker-6)'
];

// Initialize UI
function init() {
    // Generate Audio Bars
    for(let i=0; i<MAX_BARS; i++) {
        const bar = document.createElement('div');
        bar.className = 'bar';
        audioBars.appendChild(bar);
    }

    // Set Theme
    const isDark = !window.matchMedia || window.matchMedia('(prefers-color-scheme: dark)').matches;
    if(!isDark) toggleTheme();

    setupEventListeners();
    connectWebSocket();
}

function connectWebSocket() {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    ws = new WebSocket(`${protocol}//${window.location.host}/ws`);

    ws.onopen = () => {
        showToast("Connected to server.");
    };

    ws.onmessage = (event) => {
        const data = JSON.parse(event.data);
        handleServerMessage(data);
    };

    ws.onclose = () => {
        showToast("Connection lost. Reconnecting in 3s...", "error");
        setTimeout(connectWebSocket, 3000);
    };

    ws.onerror = (err) => {
        console.error("WS Error:", err);
    };
}

function handleServerMessage(data) {
    switch(data.type) {
        case "status":
            handleStatusUpdate(data.state);
            break;
        case "audio_level":
            updateAudioVisualizer(data.level);
            break;
        case "transcript":
            handleTranscriptUpdate(data);
            break;
        case "summary_complete":
            handleSummaryComplete(data);
            break;
    }
}

function setupEventListeners() {
    themeToggle.addEventListener('click', toggleTheme);
    
    mainActionBtn.addEventListener('click', () => {
        if (!isRecording) {
            ws.send(JSON.stringify({action: "start"}));
        } else {
            ws.send(JSON.stringify({action: "stop"}));
        }
    });

    noiseFilterToggle.addEventListener('change', (e) => {
        if(ws && ws.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({
                action: "toggle_noise_filter",
                value: e.target.checked
            }));
        }
    });

    closeSummaryBtn.addEventListener('click', () => {
        summaryPanel.classList.add('hidden');
    });

    newMeetingBtn.addEventListener('click', () => {
        // Reset full UI for a new meeting
        transcriptContainer.innerHTML = '';
        transcriptContainer.appendChild(emptyState);
        emptyState.style.display = 'block';
        speakersInfo.clear();
        participantList.innerHTML = '<div class="participant-badge" style="--accent-color: var(--speaker-1);">You</div>';
        secondsElapsed = 0;
        updateClockDisplay();
        summaryPanel.classList.add('hidden');
    });

    exportPdfBtn.addEventListener('click', () => requestExport('pdf'));
    exportDocxBtn.addEventListener('click', () => requestExport('docx'));
}

function toggleTheme() {
    const isDark = document.body.classList.contains('theme-dark');
    if (isDark) {
        document.body.classList.replace('theme-dark', 'theme-light');
        moonIcon.innerHTML = `<circle cx="12" cy="12" r="5"></circle><line x1="12" y1="1" x2="12" y2="3"></line><line x1="12" y1="21" x2="12" y2="23"></line><line x1="4.22" y1="4.22" x2="5.64" y2="5.64"></line><line x1="18.36" y1="18.36" x2="19.78" y2="19.78"></line><line x1="1" y1="12" x2="3" y2="12"></line><line x1="21" y1="12" x2="23" y2="12"></line><line x1="4.22" y1="19.78" x2="5.64" y2="18.36"></line><line x1="18.36" y1="5.64" x2="19.78" y2="4.22"></line>`;
    } else {
        document.body.classList.replace('theme-light', 'theme-dark');
        moonIcon.innerHTML = `<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"></path>`;
    }
}

function handleStatusUpdate(state) {
    if (state === "listening") {
        isRecording = true;
        mainActionBtn.textContent = "STOP MEETING";
        mainActionBtn.classList.remove('start-pulse');
        mainActionBtn.classList.add('stop-pulse');
        
        statusDot.className = 'pulse-dot recording';
        statusText.textContent = 'Listening...';
        
        if (emptyState) emptyState.style.display = 'none';
        
        startTimer();
    } else if (state === "processing") {
        isRecording = false;
        mainActionBtn.textContent = "GENERATING AI NOTES...";
        mainActionBtn.classList.remove('stop-pulse');
        mainActionBtn.disabled = true;
        
        statusDot.className = 'pulse-dot idle';
        statusText.textContent = 'Processing...';
        
        speakingIndicator.classList.add('hidden');
        updateAudioVisualizer(0); // reset visualizer
        stopTimer();
        
        // Show summary panel in loading state
        summaryContent.innerHTML = `
            <div class="spinner-container">
                <div class="spinner"></div>
                <p>Generating your notes with Claude AI...</p>
            </div>
        `;
        document.getElementById('export-pdf-btn').style.display = 'none';
        document.getElementById('export-docx-btn').style.display = 'none';
        summaryPanel.classList.remove('hidden');
        
    } else if (state === "idle") {
        isRecording = false;
        mainActionBtn.textContent = "START MEETING";
        mainActionBtn.classList.add('start-pulse');
        mainActionBtn.classList.remove('stop-pulse');
        mainActionBtn.disabled = false;
        
        statusDot.className = 'pulse-dot idle';
        statusText.textContent = 'Ready';
        stopTimer();
    }
}

function handleTranscriptUpdate(data) {
    const { speaker, text, timestamp, is_partial } = data;
    
    // Register speaker color if new
    if (!speakersInfo.has(speaker)) {
        const colorIdx = speakersInfo.size % speakerColors.length;
        speakersInfo.set(speaker, speakerColors[colorIdx]);
        updateParticipantList();
    }

    const speakerColor = speakersInfo.get(speaker);
    const speakerLetter = speaker === "You" ? "Y" : speaker.replace("SPEAKER_", "S");

    // Handling UI Updates
    if (is_partial) {
        // Show speaking indicator next to active person
        speakingIndicator.classList.remove('hidden');
        speakingIndicator.querySelector('.avatar-circle').textContent = speakerLetter;
        speakingIndicator.querySelector('.avatar-circle').style.backgroundColor = speakerColor;
        
        // Update or create the current partial line
        if (!lastTranscriptLine || !lastTranscriptLine.classList.contains('partial')) {
            lastTranscriptLine = createUtteranceElement(speaker, text, timestamp, speakerColor, speakerLetter, true);
            transcriptContainer.insertBefore(lastTranscriptLine, speakingIndicator);
        } else {
            // Check if speaker changed mid-partial
            if (lastTranscriptLine.dataset.speaker !== speaker) {
                lastTranscriptLine.classList.remove('partial'); // finalize old partial
                lastTranscriptLine = createUtteranceElement(speaker, text, timestamp, speakerColor, speakerLetter, true);
                transcriptContainer.insertBefore(lastTranscriptLine, speakingIndicator);
            } else {
                // Update text
                lastTranscriptLine.querySelector('.utterance-text').textContent = text;
            }
        }
    } else {
        // Finalized text -> commit it fully
        if (lastTranscriptLine && lastTranscriptLine.classList.contains('partial') && lastTranscriptLine.dataset.speaker === speaker) {
            lastTranscriptLine.querySelector('.utterance-text').textContent = text;
            lastTranscriptLine.classList.remove('partial');
        } else {
            const el = createUtteranceElement(speaker, text, timestamp, speakerColor, speakerLetter, false);
            transcriptContainer.insertBefore(el, speakingIndicator);
        }
        lastTranscriptLine = null;
        speakingIndicator.classList.add('hidden');
    }
    
    // Auto scroll
    transcriptContainer.scrollTop = transcriptContainer.scrollHeight;
}

function createUtteranceElement(speaker, text, timestamp, color, letter, isPartial) {
    const div = document.createElement('div');
    div.className = `utterance ${isPartial ? 'partial' : ''}`;
    div.dataset.speaker = speaker;
    
    div.innerHTML = `
        <div class="avatar-circle" style="background-color: ${color};">${letter}</div>
        <div class="utterance-content">
            <div class="utterance-meta">
                <span class="speaker-name" style="color: ${color};">${speaker}</span>
                <span class="timestamp">${timestamp}</span>
            </div>
            <div class="utterance-text">${text}</div>
        </div>
    `;
    return div;
}

function handleSummaryComplete(data) {
    currentSessionId = data.session_id;
    
    // Parse Markdown basic (headers and bullets)
    let htmlContent = data.text
        .replace(/^## (.*$)/gim, '<h2>$1</h2>')
        .replace(/^### (.*$)/gim, '<h3>$1</h3>')
        .replace(/^\- \[( |x)\] (.*$)/gim, '<li><input type="checkbox" disabled ${"$1"==="x"?"checked":""}> $2</li>')
        .replace(/^\- (.*$)/gim, '<li>$1</li>')
        .replace(/\*\*(.*)\*\*/gim, '<b>$1</b>')
        .replace(/\n\n/g, '<br><br>');
        
    // Wrap lists pseudo logically
    htmlContent = htmlContent.replace(/<\/li><br><br><li>/g, '</li><li>');

    summaryContent.innerHTML = htmlContent;
    
    document.getElementById('export-pdf-btn').style.display = 'block';
    document.getElementById('export-docx-btn').style.display = 'block';
}

function updateParticipantList() {
    participantList.innerHTML = '';
    speakersInfo.forEach((color, name) => {
        const badge = document.createElement('div');
        badge.className = 'participant-badge';
        badge.style.setProperty('--accent-color', color);
        badge.textContent = name;
        participantList.appendChild(badge);
    });
}

function updateAudioVisualizer(level) {
    // Note: level is 0.0 to 1.0
    const bars = audioBars.children;
    if(!bars || bars.length === 0) return;
    
    for (let i = 0; i < bars.length; i++) {
        // Create a slight pseudo-random wave effect based on the overall level
        const distFromCenter = Math.abs(i - MAX_BARS/2) / (MAX_BARS/2);
        const barLevel = Math.max(0, level - (distFromCenter * 0.3));
        const noise = Math.random() * 0.2 * level; // jitter
        
        const height = Math.max(4, (barLevel + noise) * 60); // max 60px height
        
        bars[i].style.height = `${height}px`;
        
        if (level > 0.01) {
            bars[i].style.opacity = '1';
        } else {
            bars[i].style.opacity = '0.3';
            bars[i].style.height = '4px';
        }
    }
}

function startTimer() {
    stopTimer();
    meetingTimer = setInterval(() => {
        secondsElapsed++;
        updateClockDisplay();
    }, 1000);
}

function stopTimer() {
    if (meetingTimer) {
        clearInterval(meetingTimer);
        meetingTimer = null;
    }
}

function updateClockDisplay() {
    const hrs = Math.floor(secondsElapsed / 3600);
    const mins = Math.floor((secondsElapsed % 3600) / 60);
    const secs = secondsElapsed % 60;
    
    clockDisplay.textContent = 
        `${hrs.toString().padStart(2, '0')}:${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
}

function requestExport(format) {
    if(!currentSessionId) return;
    
    const a = document.createElement('a');
    a.href = `/api/export/${currentSessionId}/${format}`;
    a.download = `meeting_${format}`;
    a.click();
    
    showToast(`Exporting ${format.toUpperCase()}...`);
}

function showToast(message, type="info") {
    const toast = document.createElement('div');
    toast.className = 'toast';
    toast.textContent = message;
    if(type === "error") {
        toast.style.borderColor = "var(--danger-color)";
    }
    
    toastContainer.appendChild(toast);
    
    setTimeout(() => {
        toast.remove();
    }, 4000);
}

// Start
document.addEventListener('DOMContentLoaded', init);
