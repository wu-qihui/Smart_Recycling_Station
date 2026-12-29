async function completeTask(taskId) {
    await apiRequest("PATCH", "/api/tasks/" + taskId + "/complete");
    await loadOverview();
    await loadBinsPage();
    await loadOpsPage();
}

function drawUsageChart(bins) {
    const canvas = document.getElementById("usageChart");
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    if (!bins.length) return;

    const padLeft = 40, padBottom = 45, padTop = 25, padRight = 20;
    const chartH = canvas.height - padTop - padBottom;
    const chartW = canvas.width - padLeft - padRight;
    const slotW = chartW / bins.length;
    const barW = Math.min(42, slotW * 0.55);

    ctx.strokeStyle = "#94a3b8";
    ctx.beginPath();
    ctx.moveTo(padLeft, padTop);
    ctx.lineTo(padLeft, padTop + chartH);
    ctx.lineTo(padLeft + chartW, padTop + chartH);
    ctx.stroke();

    bins.forEach(function (b, idx) {
        const pct = Math.min(b.usage_rate, 100);
        const barH = (pct / 100) * chartH;
        const x = padLeft + idx * slotW + (slotW - barW) / 2;
        const y = padTop + chartH - barH;

        ctx.fillStyle = b.status === "full" ? "#dc2626" : (b.status === "warning" ? "#d97706" : "#2563eb");
        ctx.fillRect(x, y, barW, barH);

        ctx.fillStyle = "#0f172a";
        ctx.font = "11px Arial";
        ctx.fillText(b.usage_rate + "%", x, y - 4);
        ctx.fillText(b.code.replace("BIN-11-", ""), x, padTop + chartH + 16);
    });
}

async function loadStatsPage() {
    const [binsRes, statsRes, resRankRes] = await Promise.all([
        fetch("/api/bins"),
        fetch("/api/stats"),
        fetch("/api/residents")
    ]);
    if (binsRes.ok) {
        drawUsageChart(await binsRes.json());
    }
    if (statsRes.ok) {
        const stats = await statsRes.json();
        const sBody = document.getElementById("statsTableBody");
        sBody.innerHTML = "";
        stats.forEach(function (s) {
            const tr = document.createElement("tr");
            tr.innerHTML =
                "<td>" + s.category + "</td>" +
                "<td>" + s.bin_count + "</td>" +
                "<td>" + s.total_weight_kg + " / " + s.total_capacity_kg + " kg</td>" +
                "<td>" + s.avg_usage_rate + "%</td>" +
                "<td>" + s.total_disposals + " 次 / 誤投 " + s.misclassified_count + " 次</td>" +
                "<td>" + s.accuracy_rate + "%</td>";
            sBody.appendChild(tr);
        });
    }
    if (resRankRes.ok) {
        const residents = await resRankRes.json();
        const rBody = document.getElementById("residentsTableBody");
        rBody.innerHTML = "";
        if (!residents.length) {
            rBody.innerHTML = "<tr><td colspan=\"5\">尚無住戶投入紀錄</td></tr>";
        } else {
            residents.forEach(function (r) {
                const tr = document.createElement("tr");
                tr.innerHTML =
                    "<td>" + r.resident_card + "</td>" +
                    "<td>" + r.total_weight_kg + " kg</td>" +
                    "<td>" + r.total_disposals + "</td>" +
                    "<td>" + r.correct_disposals + "</td>" +
                    "<td>" + r.total_points + " 點</td>";
                rBody.appendChild(tr);
            });
        }
    }
}

async function loadOpsPage() {
    const [tasksRes, incRes, alertsRes] = await Promise.all([
        fetch("/api/tasks"),
        fetch("/api/incidents"),
        fetch("/api/alerts")
    ]);
    if (tasksRes.ok) {
        const tasks = await tasksRes.json();
        const tBody = document.getElementById("tasksTableBody");
        tBody.innerHTML = "";
        if (!tasks.length) {
            tBody.innerHTML = "<tr><td colspan=\"5\">目前尚無清運派單</td></tr>";
        } else {
            tasks.forEach(function (t) {
                const btn = t.status === "pending"
                    ? "<button onclick=\"completeTask(" + t.task_id + ")\">完成清運</button>"
                    : ("已完成（" + (t.completed_at || "") + "）");
                const tr = document.createElement("tr");
                tr.innerHTML =
                    "<td>#" + t.task_id + "</td>" +
                    "<td>" + t.bin_code + "</td>" +
                    "<td>" + t.reason + "</td>" +
                    "<td>" + t.status + "</td>" +
                    "<td>" + btn + "</td>";
                tBody.appendChild(tr);
            });
        }
    }
    if (incRes.ok) {
        const incidents = await incRes.json();
        const iBody = document.getElementById("incidentsTableBody");
        iBody.innerHTML = "";
        if (!incidents.length) {
            iBody.innerHTML = "<tr><td colspan=\"4\">目前尚無異常事件</td></tr>";
        } else {
            incidents.forEach(function (inc) {
                const tr = document.createElement("tr");
                tr.innerHTML =
                    "<td>" + inc.created_at + "</td>" +
                    "<td>" + inc.bin_code + "</td>" +
                    "<td>" + inc.incident_type + "</td>" +
                    "<td>" + inc.detail + "</td>";
                iBody.appendChild(tr);
            });
        }
    }
    if (alertsRes.ok) {
        const alerts = await alertsRes.json();
        document.getElementById("alertBox").textContent = alerts.length ? alerts.join("\n") : "尚無告警";
    }
}