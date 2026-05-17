let currentJob = null;
let generatedFiles = [];

function $(sel) { return document.querySelector(sel); }
function $$(sel) { return document.querySelectorAll(sel); }

// ── Toast notifications ───────────────────────────────────────────────────
function showToast(msg, type = 'info') {
    const container = $('#toast-container');
    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    toast.textContent = msg;
    container.appendChild(toast);
    setTimeout(() => {
        toast.style.opacity = '0';
        toast.style.transition = 'opacity .3s';
        setTimeout(() => toast.remove(), 350);
    }, 4000);
}

// ── Tabs ──────────────────────────────────────────────────────────────────
$$('.tab-btn').forEach(btn => {
    btn.addEventListener('click', () => {
        $$('.tab-btn').forEach(b => b.classList.remove('active'));
        $$('.tab-content').forEach(s => s.classList.remove('active'));
        btn.classList.add('active');
        $(`#tab-${btn.dataset.tab}`).classList.add('active');
        if (btn.dataset.tab === 'history') loadHistory();
        if (btn.dataset.tab === 'settings') loadSettings();
    });
});

// ── Fetch from URL ────────────────────────────────────────────────────────
$('#btn-fetch-url').addEventListener('click', async () => {
    const url = $('#jd-url').value.trim();
    if (!url) { showToast('Please enter a URL', 'error'); return; }
    const btn = $('#btn-fetch-url');
    setButtonLoading(btn, true, 'Fetching...');
    setStatus('gen-status', 'Fetching job details...');
    try {
        const res = await fetch('/api/jd/from-url', {
            method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({url}),
        });
        if (!res.ok) {
            const err = await res.json();
            throw new Error(err.detail || 'Failed to fetch URL');
        }
        const data = await res.json();
        setJob(data);
    } catch (e) {
        setStatus('gen-status', e.message, true);
    } finally {
        setButtonLoading(btn, false, 'Fetch from URL');
    }
});

// ── Use pasted text ───────────────────────────────────────────────────────
$('#btn-use-text').addEventListener('click', async () => {
    const text = $('#jd-text').value.trim();
    if (!text) { showToast('Please paste a job description', 'error'); return; }
    const company = $('#manual-company').value.trim();
    const title = $('#manual-title').value.trim();
    const btn = $('#btn-use-text');
    setButtonLoading(btn, true, 'Processing...');
    try {
        const res = await fetch('/api/jd/from-text', {
            method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({text, company_name: company || undefined, job_title: title || undefined}),
        });
        if (!res.ok) {
            const err = await res.json();
            throw new Error(err.detail || 'Failed');
        }
        const data = await res.json();
        setJob(data);
    } catch (e) {
        setStatus('gen-status', e.message, true);
    } finally {
        setButtonLoading(btn, false, 'Use This Text');
    }
});

function setJob(data) {
    currentJob = data;
    $('#prev-company').textContent = data.company_name || '-';
    $('#prev-title').textContent = data.job_title || '-';
    $('#prev-location').textContent = data.location || '-';
    $('#prev-jobid').textContent = data.job_id || '-';
    $('#prev-posted').textContent = data.posted_date || '-';
    $('#prev-source').textContent = data.source_url || '-';
    $('#prev-desc').textContent = data.description || '-';
    $('#jd-preview').classList.remove('hidden');
    $('#resume-actions').classList.remove('hidden');
    $('#download-area').classList.add('hidden');
    setStatus('gen-status', '');
    fetchGapAnalysis(data.description);
}

// ── Keyword gap analysis ──────────────────────────────────────────────────
async function fetchGapAnalysis(jdText) {
    const panel = $('#gap-panel');
    const loading = $('#gap-loading');
    const details = $('#gap-details');
    const scoreEl = $('#gap-score');
    panel.classList.remove('hidden');
    loading.classList.remove('hidden');
    details.classList.add('hidden');
    scoreEl.textContent = '';
    try {
        const res = await fetch('/api/analyze/gap', {
            method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({jd_text: jdText}),
        });
        if (!res.ok) throw new Error('Gap analysis failed');
        const data = await res.json();
        renderGapAnalysis(data);
    } catch (e) {
        loading.textContent = 'Keyword analysis unavailable (master resume may not be loaded).';
    }
}

function renderGapAnalysis(data) {
    const loading = $('#gap-loading');
    const details = $('#gap-details');
    const scoreEl = $('#gap-score');

    loading.classList.add('hidden');
    details.classList.remove('hidden');

    const score = data.score || 0;
    scoreEl.textContent = `Match score: ${score}%`;
    scoreEl.className = 'gap-score ' + (score >= 70 ? 'high' : score >= 40 ? 'mid' : 'low');

    const missingEl = $('#gap-missing');
    missingEl.innerHTML = data.missing.length
        ? data.missing.map(w => `<span class="kw-missing">${escapeHtml(w)}</span>`).join('')
        : '<em style="font-size:.85rem;color:var(--muted)">None — great coverage!</em>';

    const presentEl = $('#gap-present');
    presentEl.innerHTML = data.present.length
        ? data.present.map(w => `<span class="kw-present">${escapeHtml(w)}</span>`).join('')
        : '<em style="font-size:.85rem;color:var(--muted)">None matched</em>';
}

// ── Generate resume ───────────────────────────────────────────────────────
$('#btn-generate').addEventListener('click', async () => {
    if (!currentJob) return;
    const formats = Array.from($$('.fmt-check:checked')).map(cb => cb.value);
    if (!formats.length) { showToast('Select at least one output format', 'error'); return; }
    const btn = $('#btn-generate');
    setButtonLoading(btn, true, 'Generating...');
    setStatus('gen-status', 'Generating resume via local LLM... This may take a minute.');
    try {
        const res = await fetch('/api/resume/tailor', {
            method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({job_posting: currentJob, output_formats: formats, notes: ''}),
        });
        if (!res.ok) {
            const err = await res.json();
            throw new Error(err.detail || 'Generation failed');
        }
        const data = await res.json();
        generatedFiles = data.files || [];
        showDownloads();
        setStatus('gen-status', 'Resume generated successfully!', false, true);
    } catch (e) {
        setStatus('gen-status', e.message, true);
    } finally {
        setButtonLoading(btn, false, 'Generate Tailored Resume');
    }
});

function showDownloads() {
    const container = $('#download-links');
    container.innerHTML = '';
    generatedFiles.forEach(f => {
        const a = document.createElement('a');
        a.href = `/api/resume/download/${encodeURIComponent(f.filename)}`;
        a.textContent = `Download ${f.format.toUpperCase()}`;
        a.className = 'download-link';
        a.download = f.filename;
        container.appendChild(a);
    });
    $('#download-area').classList.remove('hidden');
}

// ── Log application ───────────────────────────────────────────────────────
$('#btn-log-app').addEventListener('click', async () => {
    if (!currentJob || !generatedFiles.length) return;
    const notes = $('#app-notes').value.trim();
    const record = {
        application_id: crypto.randomUUID(),
        date_applied: new Date().toISOString().split('T')[0],
        company_name: currentJob.company_name,
        job_title: currentJob.job_title,
        job_id: currentJob.job_id || null,
        posted_date: currentJob.posted_date || null,
        source_url: currentJob.source_url,
        jd_summary: currentJob.description.substring(0, 500),
        resume_file_path: generatedFiles.map(f => f.filename).join(', '),
        status: 'applied',
        notes,
    };
    try {
        const res = await fetch('/api/applications', {
            method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify(record),
        });
        if (!res.ok) throw new Error('Failed to log application');
        showToast('Application logged successfully!', 'success');
        currentJob = null; generatedFiles = [];
        $('#jd-url').value = ''; $('#jd-text').value = '';
        $('#manual-company').value = ''; $('#manual-title').value = '';
        $('#app-notes').value = '';
        $('#jd-preview').classList.add('hidden');
        $('#resume-actions').classList.add('hidden');
        $('#download-area').classList.add('hidden');
    } catch (e) {
        showToast(e.message, 'error');
    }
});

// ── History ───────────────────────────────────────────────────────────────
async function loadHistory() {
    const status = $('#history-status-filter').value;
    const search = $('#history-search').value.trim();
    const params = new URLSearchParams();
    if (status) params.set('status', status);
    if (search) params.set('search', search);
    try {
        const [histRes, statsRes] = await Promise.all([
            fetch('/api/applications?' + params.toString()),
            fetch('/api/applications/stats'),
        ]);
        if (!histRes.ok) throw new Error('Failed to load history');
        const data = await histRes.json();
        renderHistory(data);
        if (statsRes.ok) {
            const stats = await statsRes.json();
            renderStats(stats);
        }
    } catch (e) {
        showToast('Failed to load history: ' + e.message, 'error');
    }
}

function renderStats(stats) {
    const row = $('#stats-row');
    if (!stats || stats.total === 0) { row.classList.add('hidden'); return; }
    const by = stats.by_status || {};
    const chips = [
        `<div class="stat-chip">${stats.total} <span>Total</span></div>`,
        by.interview ? `<div class="stat-chip">${by.interview} <span>Interview</span></div>` : '',
        by.offer     ? `<div class="stat-chip">${by.offer} <span>Offer</span></div>` : '',
        by.rejected  ? `<div class="stat-chip">${by.rejected} <span>Rejected</span></div>` : '',
        `<div class="stat-chip">${stats.response_rate}% <span>Response Rate</span></div>`,
    ].filter(Boolean);
    row.innerHTML = chips.join('');
    row.classList.remove('hidden');
}

function renderHistory(records) {
    const tbody = $('#history-body');
    if (!records.length) {
        tbody.innerHTML = '<tr><td colspan="6" class="empty">No applications logged yet.</td></tr>';
        return;
    }
    tbody.innerHTML = records.map(r => `
        <tr>
            <td>${r.date_applied}</td>
            <td>${escapeHtml(r.company_name)}</td>
            <td>${escapeHtml(r.job_title)}</td>
            <td>
                <select class="status-select" data-id="${r.application_id}">
                    <option value="applied"   ${r.status==='applied'   ?'selected':''}>Applied</option>
                    <option value="interview" ${r.status==='interview' ?'selected':''}>Interview</option>
                    <option value="rejected"  ${r.status==='rejected'  ?'selected':''}>Rejected</option>
                    <option value="offer"     ${r.status==='offer'     ?'selected':''}>Offer</option>
                    <option value="withdrawn" ${r.status==='withdrawn' ?'selected':''}>Withdrawn</option>
                </select>
            </td>
            <td>${r.resume_file_path
                ? `<a href="/api/resume/download/${encodeURIComponent(r.resume_file_path.split(',')[0].trim())}" target="_blank">View</a>`
                : '-'}</td>
            <td><button class="btn-delete" data-id="${r.application_id}">Delete</button></td>
        </tr>
    `).join('');

    $$('.status-select').forEach(sel => {
        sel.addEventListener('change', async () => {
            try {
                const res = await fetch(`/api/applications/${sel.dataset.id}`, {
                    method: 'PUT', headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({status: sel.value}),
                });
                if (!res.ok) throw new Error('Update failed');
                showToast('Status updated', 'success');
                loadHistory();
            } catch (e) {
                showToast(e.message, 'error');
            }
        });
    });
    $$('.btn-delete').forEach(btn => {
        btn.addEventListener('click', async () => {
            if (!confirm('Delete this record?')) return;
            try {
                const res = await fetch(`/api/applications/${btn.dataset.id}`, {method: 'DELETE'});
                if (!res.ok) throw new Error('Delete failed');
                showToast('Application deleted', 'success');
                loadHistory();
            } catch (e) {
                showToast(e.message, 'error');
            }
        });
    });
}

$('#history-search').addEventListener('input', debounce(loadHistory, 300));
$('#history-status-filter').addEventListener('change', loadHistory);
$('#btn-export').addEventListener('click', () => { window.location = '/api/applications/export'; });

// ── Settings ──────────────────────────────────────────────────────────────
async function loadSettings() {
    try {
        const res = await fetch('/api/model/info');
        const info = await res.json();
        const box = $('#model-status');
        if (info.downloaded) {
            box.innerHTML = `<span class="success">Model ready: ${info.filename}</span>`;
        } else {
            box.innerHTML = `<span class="error">Model not downloaded. Click below to download (~1.5GB).</span>`;
        }
    } catch (e) {
        $('#model-status').textContent = 'Could not fetch model status.';
    }

    // Load master resume from server
    try {
        const res = await fetch('/api/master-resume');
        if (res.ok) {
            const data = await res.json();
            $('#master-resume-editor').value = data.content;
        }
    } catch (e) {
        // Non-fatal: editor stays blank
    }
}

$('#btn-download-model').addEventListener('click', async () => {
    const btn = $('#btn-download-model');
    const status = $('#model-action-status');
    setButtonLoading(btn, true, 'Downloading...');
    status.textContent = 'Downloading model... This may take several minutes.';
    status.className = 'status';
    try {
        const res = await fetch('/api/model/download', {method: 'POST'});
        if (!res.ok) throw new Error('Download failed');
        const data = await res.json();
        status.textContent = `Downloaded to ${data.path}`;
        status.className = 'status success';
        showToast('Model downloaded successfully!', 'success');
        loadSettings();
    } catch (e) {
        status.textContent = e.message;
        status.className = 'status error';
        showToast('Model download failed: ' + e.message, 'error');
    } finally {
        setButtonLoading(btn, false, 'Download / Verify Model');
    }
});

// Upload resume file
$('#btn-upload-resume').addEventListener('click', async () => {
    const fileInput = $('#resume-upload');
    if (!fileInput.files.length) { showToast('Please select a file first', 'error'); return; }
    const btn = $('#btn-upload-resume');
    const statusEl = $('#upload-status');
    setButtonLoading(btn, true, 'Uploading...');
    statusEl.textContent = '';
    statusEl.className = 'status';
    const formData = new FormData();
    formData.append('file', fileInput.files[0]);
    try {
        const res = await fetch('/api/master-resume/upload', {method: 'POST', body: formData});
        if (!res.ok) {
            const err = await res.json();
            throw new Error(err.detail || 'Upload failed');
        }
        const data = await res.json();
        statusEl.textContent = `Uploaded successfully (${data.format.toUpperCase()})`;
        statusEl.className = 'status success';
        showToast('Master resume uploaded!', 'success');
        // Reload the editor content
        const contentRes = await fetch('/api/master-resume');
        if (contentRes.ok) {
            const d = await contentRes.json();
            $('#master-resume-editor').value = d.content;
        }
    } catch (e) {
        statusEl.textContent = e.message;
        statusEl.className = 'status error';
        showToast('Upload failed: ' + e.message, 'error');
    } finally {
        setButtonLoading(btn, false, 'Upload File');
        fileInput.value = '';
    }
});

// Save master resume editor content to server
$('#btn-save-master').addEventListener('click', async () => {
    const text = $('#master-resume-editor').value.trim();
    const statusEl = $('#save-status');
    if (!text) { showToast('Editor is empty', 'error'); return; }
    const btn = $('#btn-save-master');
    setButtonLoading(btn, true, 'Saving...');
    statusEl.textContent = '';
    statusEl.className = 'status';
    try {
        const res = await fetch('/api/master-resume', {
            method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({content: text}),
        });
        if (!res.ok) {
            const err = await res.json();
            throw new Error(err.detail || 'Save failed');
        }
        statusEl.textContent = 'Master resume saved.';
        statusEl.className = 'status success';
        showToast('Master resume saved!', 'success');
    } catch (e) {
        statusEl.textContent = e.message;
        statusEl.className = 'status error';
        showToast('Save failed: ' + e.message, 'error');
    } finally {
        setButtonLoading(btn, false, 'Save Master Resume');
    }
});

// ── Utilities ─────────────────────────────────────────────────────────────
function setButtonLoading(btn, loading, label) {
    if (loading) {
        btn.disabled = true;
        const isPrimary = btn.classList.contains('primary');
        btn.innerHTML = `<span class="spinner${isPrimary ? '' : ' spinner-dark'}"></span>${label}`;
    } else {
        btn.disabled = false;
        btn.textContent = label;
    }
}

function setStatus(id, msg, isError = false, isSuccess = false) {
    const el = $(`#${id}`);
    if (!el) return;
    el.textContent = msg;
    el.className = 'status' + (isError ? ' error' : isSuccess ? ' success' : '');
}

function escapeHtml(str) {
    if (!str) return '';
    return str.replace(/[&<>"']/g, m => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[m]));
}

function debounce(fn, wait) {
    let t;
    return (...args) => { clearTimeout(t); t = setTimeout(() => fn(...args), wait); };
}
