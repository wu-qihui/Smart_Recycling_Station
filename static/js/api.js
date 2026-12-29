let latestSuggestedCategory = "recyclable";

function setDebugStatus(method, url, statusCode, message, isError) {
    document.getElementById("dbgReq").textContent = method + " " + url;
    document.getElementById("dbgStatus").textContent = statusCode;
    document.getElementById("dbgMsg").textContent = message;
    const strip = document.getElementById("debugStrip");
    if (isError) strip.classList.add("err");
    else strip.classList.remove("err");
}

async function apiRequest(method, url, payload) {
    const opts = { method: method, headers: {} };
    if (payload !== undefined) {
        opts.headers["Content-Type"] = "application/json";
        opts.body = JSON.stringify(payload);
    }
    const res = await fetch(url, opts);
    const contentType = res.headers.get("content-type") || "";
    const data = contentType.includes("application/json") ? await res.json() : await res.text();
    const isErr = !res.ok;
    const msg = typeof data === "object" && data !== null && data.message
        ? data.message
        : (isErr ? "請求發生錯誤" : "操作成功");
    setDebugStatus(method, url, res.status, msg, isErr);
    if (typeof data === "object") {
        document.getElementById("resultBox").textContent = JSON.stringify(data, null, 2);
    } else {
        document.getElementById("resultBox").textContent = String(data);
    }
    return { ok: res.ok, status: res.status, data: data };
}

async function loadOverview() {
    const res = await fetch("/api/overview");
    if (!res.ok) return;
    const ov = await res.json();
    document.getElementById("kpiBins").textContent = ov.total_bins;
    document.getElementById("kpiWeight").textContent = ov.total_weight_kg + " kg";
    document.getElementById("kpiAvg").textContent = ov.avg_usage_rate + "%";
    document.getElementById("kpiAlerts").textContent = ov.alert_bins_count;
    document.getElementById("kpiDisposals").textContent = ov.total_disposals;
    document.getElementById("kpiAcc").textContent = ov.classification_accuracy + "%";
    document.getElementById("kpiPts").textContent = ov.total_points_issued;
    document.getElementById("kpiInc").textContent = ov.incidents_count;
}