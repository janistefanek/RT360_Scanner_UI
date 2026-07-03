// ── Live preview ──────────────────────────────────────────────────────────
let previewOn = false;

function startPreview() {
    fetch('/start_preview').then(() => {
        previewOn = true;
        const f0 = document.getElementById('feed-0');
        const f1 = document.getElementById('feed-1');
        if (f0) { f0.src = '/video_feed/0?t=' + Date.now(); f0.classList.add('visible'); }
        if (f1) { f1.src = '/video_feed/1?t=' + Date.now(); f1.classList.add('visible'); }
        document.getElementById('overlay-0')?.classList.add('hidden');
        document.getElementById('overlay-1')?.classList.add('hidden');
    }).catch(e => console.error('start_preview', e));
}

function stopPreview() {
    fetch('/stop_preview').then(() => {
        previewOn = false;
        document.querySelectorAll('.cam-feed').forEach(img => {
            img.removeAttribute('src');
            img.classList.remove('visible');
        });
        document.getElementById('overlay-0')?.classList.remove('hidden');
        document.getElementById('overlay-1')?.classList.remove('hidden');
    }).catch(e => console.error('stop_preview', e));
}

function togglePreview() {
    previewOn ? stopPreview() : startPreview();
}

// ── Focus ─────────────────────────────────────────────────────────────────
function updateFocus(camId, value) {
    const data = new FormData();
    data.append('value', value);
    fetch('/set_focus/' + camId, { method: 'POST', body: data })
        .catch(e => console.error('set_focus', e));
}

function triggerAutofocus(camId) {
    fetch('/autofocus/' + camId).catch(e => console.error('autofocus', e));
}

// ── Zoom ──────────────────────────────────────────────────────────────────
function zoomCam(camId, action) {
    fetch('/zoom/' + camId + '/' + action).catch(e => console.error('zoom', e));
}

// ── Folder ────────────────────────────────────────────────────────────────
function newFolder() {
    fetch('/new_folder').then(() => {
        setDownloadVisible(false);
    }).catch(e => console.error('new_folder', e));
}

// ── Scan controls ─────────────────────────────────────────────────────────
let scanPaused = false;

function startScan() {
    scanPaused = false;
    setDownloadVisible(false);
    fetch('/start_scan').then(() => {
        setScanButtons(true);
    }).catch(e => console.error('start_scan', e));
}

function stopScan() {
    fetch('/cancel_scan').catch(e => console.error('cancel_scan', e));
}

function togglePause() {
    const btn = document.getElementById('btnPause');
    if (scanPaused) {
        fetch('/resume_scan').then(() => {
            scanPaused = false;
            updatePauseButton(false);
        }).catch(e => console.error('resume_scan', e));
    } else {
        fetch('/pause_scan').then(() => {
            scanPaused = true;
            updatePauseButton(true);
        }).catch(e => console.error('pause_scan', e));
    }
}

function updatePauseButton(paused) {
    const btn = document.getElementById('btnPause');
    const fill = document.getElementById('progressFill');
    if (!btn) return;
    if (paused) {
        btn.innerHTML = `<svg viewBox="0 0 24 24" class="ic"><polygon points="5,3 19,12 5,21" fill="currentColor" stroke="none"/></svg> Nastavi`;
        fill?.classList.add('paused');
    } else {
        btn.innerHTML = `<svg viewBox="0 0 24 24" class="ic"><rect x="6" y="4" width="4" height="16" fill="currentColor" stroke="none"/><rect x="14" y="4" width="4" height="16" fill="currentColor" stroke="none"/></svg> Pauza`;
        fill?.classList.remove('paused');
    }
}

function setScanButtons(scanning) {
    const btnStart = document.getElementById('btnStart');
    const btnPause = document.getElementById('btnPause');
    const btnStop  = document.getElementById('btnStop');
    if (btnStart) btnStart.disabled = scanning;
    if (btnPause) btnPause.disabled = !scanning;
    if (btnStop)  btnStop.disabled  = !scanning;
}

function setDownloadVisible(visible) {
    const dl  = document.getElementById('downloadSection');
    const div = document.getElementById('downloadDivider');
    if (dl)  dl.classList.toggle('visible', visible);
    if (div) div.style.display = visible ? 'block' : 'none';
}

function downloadZip() {
    window.location = '/download_scan_zip';
}

// ── Polling ───────────────────────────────────────────────────────────────
function poll() {
    fetch('/scan_status')
        .then(r => r.json())
        .then(d => {
            const folderName = document.getElementById('folderName');
            const fill       = document.getElementById('progressFill');
            const status     = document.getElementById('progressStatus');
            const pct        = document.getElementById('progressPct');

            if (folderName && d.active_folder) folderName.textContent = d.active_folder;

            if (d.scan_in_progress) {
                const progress = d.total_scan_steps > 0
                    ? (d.current_scan_step / d.total_scan_steps) * 100 : 0;
                if (fill) fill.style.width = progress + '%';
                if (status) status.textContent = d.scan_paused
                    ? `Pauzirano — ${d.current_scan_step}/${d.total_scan_steps}`
                    : `Skeniranje ${d.current_scan_step}/${d.total_scan_steps}`;
                if (pct) pct.textContent = Math.round(progress) + '%';
                setScanButtons(true);
                scanPaused = d.scan_paused;
                updatePauseButton(d.scan_paused);
                showScanCaptures();
            } else if (d.scan_complete) {
                restoreFeeds();
                if (fill) fill.style.width = '100%';
                if (status) status.textContent = 'Skeniranje završeno ✓';
                if (pct) pct.textContent = '100%';
                setScanButtons(false);
                setDownloadVisible(true);
            } else {
                if (fill) fill.style.width = '0%';
                if (status) status.textContent = 'Čekanje na pokretanje';
                if (pct) pct.textContent = '';
                setScanButtons(false);
                restoreFeeds();
            }
        })
        .catch(e => console.error('poll', e));
}

// ── Preview tijekom skena (zadnja snimljena slika po koraku) ───────────────
let scanShowingCaptures = false;

function showScanCaptures() {
    const f0 = document.getElementById('feed-0');
    const f1 = document.getElementById('feed-1');
    const t = Date.now();
    if (f0) { f0.src = '/scan_preview/0?t=' + t; f0.classList.add('visible'); }
    if (f1) { f1.src = '/scan_preview/1?t=' + t; f1.classList.add('visible'); }
    document.getElementById('overlay-0')?.classList.add('hidden');
    document.getElementById('overlay-1')?.classList.add('hidden');
    scanShowingCaptures = true;
}

function restoreFeeds() {
    if (!scanShowingCaptures) return;
    scanShowingCaptures = false;
    const f0 = document.getElementById('feed-0');
    const f1 = document.getElementById('feed-1');
    if (previewOn) {
        // Vrati live MJPEG stream (backend ga je ponovno pokrenuo)
        const t = Date.now();
        if (f0) f0.src = '/video_feed/0?t=' + t;
        if (f1) f1.src = '/video_feed/1?t=' + t;
    } else {
        document.querySelectorAll('.cam-feed').forEach(img => {
            img.removeAttribute('src');
            img.classList.remove('visible');
        });
        document.getElementById('overlay-0')?.classList.remove('hidden');
        document.getElementById('overlay-1')?.classList.remove('hidden');
    }
}

setInterval(poll, 1500);
poll();
