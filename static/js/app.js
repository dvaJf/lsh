let currentMode = 'minhash';
let minhashParams = { b: 16, r: 4, k_shingle: 2, threshold: 0.6 };
let rpParams = { num_tables: 8, num_bits: 6, threshold: 0.6 };
let lastSearchData = null;
let currentView = 'both';
let dbSearchTimer = null;
let modalItemsCache = {};

document.addEventListener('DOMContentLoaded', () => {
    loadAll();
});

async function loadAll() {
    try {
        const res = await fetch('/api/state');
        const state = await res.json();

        minhashParams = state.minhash.params;
        rpParams = state.rp.params;

        const btn = document.getElementById('btn-doc-count');
        if (btn) {
            if (currentMode === 'minhash') {
                btn.textContent = state.minhash.doc_count;
            } else {
                btn.textContent = state.rp.vec_count;
            }
        }

        const qText = document.getElementById('query-text');
        if (qText && !qText.value.trim() && state.minhash.sample_text) {
            qText.value = state.minhash.sample_text;
        }
        const qVec = document.getElementById('query-vector');
        if (qVec && !qVec.value.trim() && state.rp.sample_vector) {
            qVec.value = state.rp.sample_vector;
        }
    } catch (e) {
        console.error(e);
    }
}

function switchMode(mode) {
    currentMode = mode;
    document.getElementById('tab-minhash').classList.toggle('active', mode === 'minhash');
    document.getElementById('tab-rp').classList.toggle('active', mode === 'rp');
    document.getElementById('block-minhash').classList.toggle('hidden', mode !== 'minhash');
    document.getElementById('block-rp').classList.toggle('hidden', mode !== 'rp');
    loadAll();
}

function onThreshChange(mode, val) {
    const num = parseFloat(val);
    if (mode === 'mh') {
        document.getElementById('val-thresh-mh').textContent = num.toFixed(2);
        minhashParams.threshold = num;
    } else {
        document.getElementById('val-thresh-rp').textContent = num.toFixed(2);
        rpParams.threshold = num;
    }
    if (lastSearchData && lastSearchData.scurve) {
        renderSCurve(lastSearchData.scurve, num);
    }
}

async function onMinHashParamChange() {
    const b = parseInt(document.getElementById('bands-mh').value);
    const r = parseInt(document.getElementById('rows-mh').value);
    const k = parseInt(document.getElementById('k-mh').value);

    minhashParams.b = b;
    minhashParams.r = r;
    minhashParams.k_shingle = k;

    document.getElementById('val-b-mh').textContent = b;
    document.getElementById('val-r-mh').textContent = r;
    document.getElementById('val-k-mh').textContent = k;

    const resp = await fetch('/api/minhash/rebuild', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ b: b, r: r, k_shingle: k })
    });
    const res = await resp.json();
    if (res.scurve) {
        renderSCurve(res.scurve, minhashParams.threshold);
    }
}

async function onRPParamChange() {
    const tables = parseInt(document.getElementById('tables-rp').value);
    const bits = parseInt(document.getElementById('bits-rp').value);

    rpParams.num_tables = tables;
    rpParams.num_bits = bits;

    document.getElementById('val-tables-rp').textContent = tables;
    document.getElementById('val-bits-rp').textContent = bits;

    const resp = await fetch('/api/rp/rebuild', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ num_tables: tables, num_bits: bits })
    });
    const res = await resp.json();
    if (res.scurve) {
        renderSCurve(res.scurve, rpParams.threshold);
    }
}

async function runSearch() {
    try {
        let res;
        if (currentMode === 'minhash') {
            const resp = await fetch('/api/minhash/query', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    query_text: document.getElementById('query-text').value,
                    threshold: parseFloat(document.getElementById('thresh-mh').value)
                })
            });
            res = await resp.json();
        } else {
            const resp = await fetch('/api/rp/query', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    vector_text: document.getElementById('query-vector').value,
                    threshold: parseFloat(document.getElementById('thresh-rp').value)
                })
            });
            res = await resp.json();
            if (!resp.ok) {
                alert(res.detail || 'Ошибка поиска');
                return;
            }
        }

        lastSearchData = res;
        renderResults(res);
        renderVisualization(res);
    } catch (e) {
        console.error(e);
    }
}

function renderVisualization(data) {
    document.getElementById('viz-card').classList.remove('hidden');
    const el = document.getElementById('trace-step-content');
    const tr = data.trace;

    if (tr) {
        let cards = '';
        if (currentMode === 'minhash') {
            for (let i = 0; i < tr.bands.length; i++) {
                const b = tr.bands[i];
                cards += `<span class="trace-chip">Полоса ${b.band_index + 1}: ${b.collisions_count} совп.</span>`;
            }
            el.innerHTML = `
                <div class="step-text">1. Хеширование: ${tr.shingles_count} шинглов, сигнатура из ${tr.signature_length} чисел.</div>
                <div class="viz-subtitle">2. Коллизии в корзинах:</div>
                <div class="trace-chips">${cards}</div>
                <div class="step-text" style="margin-bottom:0;">3. Итог отбора: проверено ${tr.candidates_count} кандидатов из ${tr.total_docs}, найдено ${data.lsh_results.length}.</div>
            `;
        } else {
            for (let i = 0; i < tr.tables.length; i++) {
                const t = tr.tables[i];
                cards += `<span class="trace-chip">Таблица ${t.table_index + 1}: ${t.collisions_count} совп.</span>`;
            }
            el.innerHTML = `
                <div class="step-text">1. Проекция: вектор d=${tr.dim} сжат в ${tr.num_tables} кодов по ${tr.num_bits} бит.</div>
                <div class="viz-subtitle">2. Коллизии в корзинах:</div>
                <div class="trace-chips">${cards}</div>
                <div class="step-text" style="margin-bottom:0;">3. Итог отбора: проверено ${tr.candidates_count} кандидатов из ${tr.total_vectors}, найдено ${data.lsh_results.length}.</div>
            `;
        }
    }

    let thresh = parseFloat(document.getElementById('thresh-rp').value);
    if (currentMode === 'minhash') {
        thresh = parseFloat(document.getElementById('thresh-mh').value);
    }
    if (data.scurve) {
        renderSCurve(data.scurve, thresh);
    }
}

function renderSCurve(points, threshold) {
    const svg = document.getElementById('scurve-svg');
    if (!svg || !points || points.length === 0) return;

    const w = 360, h = 200, padL = 36, padR = 14, padT = 14, padB = 26;
    const plotW = w - padL - padR;
    const plotH = h - padT - padB;

    let pathD = '';
    let bestPt = points[0];
    for (let i = 0; i < points.length; i++) {
        const pt = points[i];
        const x = (padL + pt.s * plotW).toFixed(1);
        const y = (padT + (1 - pt.p) * plotH).toFixed(1);
        if (i === 0) {
            pathD += `M ${x} ${y}`;
        } else {
            pathD += ` L ${x} ${y}`;
        }
        if (Math.abs(pt.s - threshold) < Math.abs(bestPt.s - threshold)) {
            bestPt = pt;
        }
    }

    const tx = (padL + threshold * plotW).toFixed(1);
    svg.innerHTML = `
        <line x1="${padL}" y1="${padT}" x2="${padL}" y2="${padT + plotH}" stroke="#9ca3af" stroke-width="1"/>
        <line x1="${padL}" y1="${padT + plotH}" x2="${padL + plotW}" y2="${padT + plotH}" stroke="#9ca3af" stroke-width="1"/>
        <line x1="${tx}" y1="${padT}" x2="${tx}" y2="${padT + plotH}" stroke="#ef4444" stroke-width="1.5" stroke-dasharray="4 3"/>
        <path d="${pathD}" fill="none" stroke="#2563eb" stroke-width="2.5"/>
        <text x="${padL - 6}" y="${padT + 8}" font-size="10" fill="#6b7280" text-anchor="end">100%</text>
        <text x="${padL - 6}" y="${padT + plotH}" font-size="10" fill="#6b7280" text-anchor="end">0%</text>
        <text x="${padL}" y="${h - 8}" font-size="10" fill="#6b7280" text-anchor="middle">0</text>
        <text x="${padL + plotW / 2}" y="${h - 8}" font-size="10" fill="#6b7280" text-anchor="middle">Схожесть s</text>
        <text x="${padL + plotW}" y="${h - 8}" font-size="10" fill="#6b7280" text-anchor="end">1.0</text>
        <text x="${tx}" y="${padT + 10}" font-size="10" fill="#ef4444" text-anchor="start"> s=${threshold.toFixed(2)}</text>
    `;

    const hintEl = document.getElementById('scurve-hint');
    if (hintEl) {
        hintEl.textContent = `При пороге s=${threshold.toFixed(2)} шанс попасть в одну корзину: ${(bestPt.p * 100).toFixed(0)}%`;
    }
}

function switchResultsView(view) {
    currentView = view;
    document.getElementById('view-both').classList.toggle('active', view === 'both');
    document.getElementById('view-lsh').classList.toggle('active', view === 'lsh');
    document.getElementById('view-exact').classList.toggle('active', view === 'exact');

    const colLsh = document.getElementById('col-lsh');
    const colExact = document.getElementById('col-exact');

    if (view === 'both') {
        colLsh.classList.remove('hidden', 'full-width');
        colExact.classList.remove('hidden', 'full-width');
    } else if (view === 'lsh') {
        colLsh.classList.remove('hidden');
        colLsh.classList.add('full-width');
        colExact.classList.add('hidden');
    } else {
        colExact.classList.remove('hidden');
        colExact.classList.add('full-width');
        colLsh.classList.add('hidden');
    }
}

function renderResults(data) {
    const m = data.metrics;
    document.getElementById('metrics-card').classList.remove('hidden');

    document.getElementById('metric-time-lsh').textContent = `${m.time_lsh_ms} мс`;
    document.getElementById('metric-time-exact').textContent = `${m.time_exact_ms} мс`;
    document.getElementById('metric-speedup').textContent = `${m.speedup}x`;
    document.getElementById('metric-recall').textContent = `${(m.recall * 100).toFixed(0)}%`;
    document.getElementById('metric-precision').textContent = `${(m.precision * 100).toFixed(0)}%`;

    const lshList = document.getElementById('lsh-results-list');
    const exactList = document.getElementById('exact-results-list');
    lshList.innerHTML = '';
    exactList.innerHTML = '';

    const lshItems = data.lsh_results || [];
    const exactItems = data.exact_results || [];

    document.getElementById('lsh-badge-info').textContent = `${lshItems.length} найдено`;
    document.getElementById('exact-badge-info').textContent = `${exactItems.length} найдено`;

    function makeCard(item) {
        const card = document.createElement('div');
        card.className = 'candidate-card';
        const score = (item.score * 100).toFixed(1);
        const title = item.metadata && item.metadata.title ? item.metadata.title : `Объект: ${item.id}`;
        let desc = '';
        if (item.metadata && item.metadata.text) {
            desc = item.metadata.text.substring(0, 95) + '...';
        } else if (item.metadata && item.metadata.vector) {
            desc = '[' + item.metadata.vector.slice(0, 6).join(', ') + ', ...]';
        }
        card.innerHTML = `
            <div class="candidate-text">
                <span class="candidate-title">${title}</span>
                <span class="candidate-desc">${desc}</span>
            </div>
            <span class="candidate-badge">${score}%</span>
        `;
        return card;
    }

    if (lshItems.length === 0) {
        lshList.innerHTML = '<p class="empty-message">Совпадений не найдено.</p>';
    } else {
        for (let i = 0; i < lshItems.length; i++) {
            lshList.appendChild(makeCard(lshItems[i]));
        }
    }

    if (exactItems.length === 0) {
        exactList.innerHTML = '<p class="empty-message">Совпадений не найдено.</p>';
    } else {
        for (let i = 0; i < exactItems.length; i++) {
            exactList.appendChild(makeCard(exactItems[i]));
        }
    }
}

async function openDatabaseModal() {
    document.getElementById('db-modal').classList.remove('hidden');
    document.getElementById('db-search-input').value = '';
    if (currentMode === 'minhash') {
        document.getElementById('modal-title').textContent = 'База текстовых документов';
    } else {
        document.getElementById('modal-title').textContent = 'База векторов';
    }
    loadDatabaseDocs('');
}

function closeDatabaseModal() {
    document.getElementById('db-modal').classList.add('hidden');
}

async function loadDatabaseDocs(searchQuery) {
    const list = document.getElementById('modal-docs-list');
    list.innerHTML = '<p class="empty-message">Загрузка...</p>';

    try {
        let url = `/api/vectors?search=${encodeURIComponent(searchQuery)}`;
        if (currentMode === 'minhash') {
            url = `/api/documents?search=${encodeURIComponent(searchQuery)}`;
        }
        const resp = await fetch(url);
        const res = await resp.json();
        list.innerHTML = '';

        const items = res.items || [];
        document.getElementById('modal-subtitle').textContent = `Показано: ${items.length} из ${res.total}`;

        if (items.length === 0) {
            list.innerHTML = '<p class="empty-message">Ничего не найдено.</p>';
            return;
        }

        for (let i = 0; i < items.length; i++) {
            const item = items[i];
            modalItemsCache[item.id] = item;
            const row = document.createElement('div');
            row.className = 'modal-doc-card';

            let snippet = '';
            if (item.text) {
                snippet = item.text.substring(0, 150) + '...';
            } else if (item.vector) {
                snippet = '[' + item.vector.slice(0, 8).join(', ') + ', ...]';
            }

            row.innerHTML = `
                <div class="candidate-text">
                    <span class="candidate-title">${item.title}</span>
                    <span class="candidate-desc">${snippet}</span>
                </div>
                <button class="btn-select-doc" onclick="selectItemForSearch('${item.id}')">Выбрать</button>
            `;
            list.appendChild(row);
        }
    } catch (e) {
        list.innerHTML = '<p class="empty-message">Ошибка загрузки.</p>';
    }
}

function filterDatabaseDocs(val) {
    clearTimeout(dbSearchTimer);
    dbSearchTimer = setTimeout(() => {
        loadDatabaseDocs(val);
    }, 200);
}

function selectItemForSearch(itemId) {
    const item = modalItemsCache[itemId];
    if (!item) return;

    if (currentMode === 'minhash') {
        document.getElementById('query-text').value = item.text;
    } else {
        document.getElementById('query-vector').value = item.vector.join(', ');
    }
    closeDatabaseModal();
    runSearch();
}
