async function updateSuggestion() {
    const name = document.getElementById("itemName").value.trim();
    const hintEl = document.getElementById("suggestionHint");
    if (!name) {
        latestSuggestedCategory = null;
        hintEl.textContent = "智慧建議：輸入物品名稱可預覽建議類別";
        return;
    }
    const res = await fetch("/api/classify-suggestion?item_name=" + encodeURIComponent(name));
    if (!res.ok) return;
    const data = await res.json();
    latestSuggestedCategory = data.suggested_category;
    if (!data.suggested_category) {
        hintEl.textContent = "智慧建議：未收錄「" + name + "」，請直接在上方下拉選單手動選擇垃圾種類";
    } else {
        hintEl.textContent = "智慧建議：「" + name + "」建議為 " + data.suggested_category;
    }
}

function applySuggestedCategory() {
    if (latestSuggestedCategory) {
        document.getElementById("detectedCategory").value = latestSuggestedCategory;
    }
}

async function createBin() {
    const body = {
        code: document.getElementById("binCode").value.trim(),
        location: document.getElementById("binLocation").value.trim(),
        category: document.getElementById("binCategory").value,
        max_kg: parseFloat(document.getElementById("binMaxKg").value)
    };
    await apiRequest("POST", "/api/bins", body);
    await loadOverview();
    await loadBinsPage();
}

async function disposeWaste() {
    const id = document.getElementById("disposeBinId").value;
    const body = {
        resident_card: document.getElementById("residentCard").value.trim() || "R-1101",
        item_name: document.getElementById("itemName").value.trim(),
        detected_category: document.getElementById("detectedCategory").value,
        weight_kg: parseFloat(document.getElementById("weightKg").value),
        confidence: parseFloat(document.getElementById("confidence").value)
    };
    await apiRequest("PATCH", "/api/bins/" + id + "/dispose", body);
    await loadOverview();
    await loadBinsPage();
}

async function viewSingleBin(id) {
    await apiRequest("GET", "/api/bins/" + id);
    openTab("tab-debug");
}

async function clearBinWeight(id) {
    await apiRequest("PUT", "/api/bins/" + id, { reset_weight: true });
    await loadOverview();
    await loadBinsPage();
}

async function toggleMaintenance(id, currentStatus) {
    const nextStatus = currentStatus === "maintenance" ? null : "maintenance";
    await apiRequest("PUT", "/api/bins/" + id, { status: nextStatus });
    await loadOverview();
    await loadBinsPage();
}

async function deleteBin(id) {
    await apiRequest("DELETE", "/api/bins/" + id);
    await loadOverview();
    await loadBinsPage();
}

async function resetDataOnly() {
    await apiRequest("POST", "/api/reset-data");
    await loadOverview();
    await loadBinsPage();
}

async function batchClearAlerts() {
    await apiRequest("POST", "/api/bins/batch-clear-alerts");
    await loadOverview();
    await loadBinsPage();
}

async function resetDemo() {
    await apiRequest("POST", "/api/reset-demo");
    await loadOverview();
    await loadBinsPage();
}

async function fetchExportJson() {
    await apiRequest("GET", "/api/export");
}

async function loadBinsPage() {
    const kw = document.getElementById("searchKeyword").value;
    const cat = document.getElementById("filterCategory").value;
    const st = document.getElementById("filterStatus").value;
    const params = new URLSearchParams();
    if (kw) params.append("keyword", kw);
    if (cat) params.append("category_filter", cat);
    if (st) params.append("status_filter", st);

    const res = await fetch("/api/bins?" + params.toString());
    if (!res.ok) {
        setDebugStatus("GET", "/api/bins", res.status, "載入回收桶列表失敗", true);
        return;
    }
    const bins = await res.json();
    const tbody = document.getElementById("binsTableBody");
    tbody.innerHTML = "";
    bins.forEach(function (b) {
        const lastLog = b.history.length
            ? (b.history.length + " 筆（最新：" + b.history[b.history.length - 1].item_name + " " + b.history[b.history.length - 1].weight_kg + "kg）")
            : "0 筆";
        const widthPct = Math.min(b.usage_rate, 100);
        const maintLabel = b.status === "maintenance" ? "結束維護" : "設為維護";
        const tr = document.createElement("tr");
        tr.innerHTML =
            "<td>" + b.id + "</td>" +
            "<td>" + b.code + "</td>" +
            "<td>" + b.location + "</td>" +
            "<td>" + b.category + "</td>" +
            "<td>" + b.current_kg + " / " + b.max_kg + " (剩 " + b.remaining_kg + ")</td>" +
            "<td><div class=\"bar-bg\"><div class=\"bar-fill\" style=\"width:" + widthPct + "%\"></div></div>" + b.usage_rate + "%</td>" +
            "<td class=\"badge-" + b.status + "\">" + b.status + "</td>" +
            "<td>" + lastLog + "</td>" +
            "<td>" +
                "<button onclick=\"viewSingleBin(" + b.id + ")\">明細</button>" +
                "<button class=\"secondary\" onclick=\"clearBinWeight(" + b.id + ")\">清運歸零</button>" +
                "<button class=\"warn\" onclick=\"toggleMaintenance(" + b.id + ", '" + b.status + "')\">" + maintLabel + "</button>" +
                "<button class=\"danger\" onclick=\"deleteBin(" + b.id + ")\">刪除</button>" +
            "</td>";
        tbody.appendChild(tr);
    });
}