let currentTabId = "tab-bins";

function openTab(tabId) {
    currentTabId = tabId;
    document.querySelectorAll(".page-section").forEach(function (sec) {
        sec.classList.toggle("active", sec.id === tabId);
    });
    document.querySelectorAll(".nav-btn").forEach(function (btn) {
        btn.classList.toggle("active", btn.getAttribute("data-tab") === tabId);
    });
    refreshCurrentTab();
}

async function refreshCurrentTab() {
    await loadOverview();
    if (currentTabId === "tab-bins") await loadBinsPage();
    else if (currentTabId === "tab-stats") await loadStatsPage();
    else if (currentTabId === "tab-ops") await loadOpsPage();
}

refreshCurrentTab();