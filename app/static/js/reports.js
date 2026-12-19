"use strict";

(() => {
    const auth = window.CalculatorAuth;
    const byId = (id) => document.getElementById(id);
    const operations = ["add", "subtract", "multiply", "divide"];
    const metricFields = {
        "report-total": "total",
        "report-average-result": "average_result",
        "report-minimum-result": "minimum_result",
        "report-maximum-result": "maximum_result",
        "report-average-a": "average_a",
        "report-average-b": "average_b"
    };
    const numberFormat = new Intl.NumberFormat("en-US", {maximumSignificantDigits: 12});
    const percentFormat = new Intl.NumberFormat("en-US", {
        style: "percent", maximumFractionDigits: 1
    });
    const operationLabels = Object.freeze({
        add: "Add", subtract: "Subtract", multiply: "Multiply", divide: "Divide"
    });
    const pageSizes = [5, 10, 20, 50];
    let historyPageSize = 10;
    let historyOffset = 0;
    let historyTotal = 0;
    let requestVersion = 0;

    class ReportError extends Error {
        constructor(status) {
            super("Report request failed");
            this.status = status;
        }
    }

    async function api(path, token) {
        const response = await fetch(path, {
            headers: {"Authorization": `Bearer ${token}`, "Accept": "application/json"},
            cache: "no-store"
        });
        if (!response.ok) {
            throw new ReportError(response.status);
        }
        return response.json();
    }

    function formatMetric(value) {
        if (value === null || !Number.isFinite(value)) {
            return "—";
        }
        // Keep exceptionally large and small finite results readable.
        if (Math.abs(value) >= 1e9 || (value !== 0 && Math.abs(value) < 1e-6)) {
            return value.toExponential(6);
        }
        return numberFormat.format(value);
    }

    function clearHistory() {
        historyTotal = 0;
        byId("report-history-panel").setAttribute("aria-busy", "false");
        byId("report-history-rows").replaceChildren();
        byId("report-history-scroll").hidden = true;
        byId("report-history-empty").hidden = true;
        byId("report-history-count").textContent = "";
        byId("report-page-number").textContent = "";
        byId("report-page-size").disabled = true;
        byId("report-previous").disabled = true;
        byId("report-next").disabled = true;
    }

    function clearSummary() {
        clearHistory();
        byId("reports-content").hidden = true;
        byId("report-empty").hidden = true;
        for (const id of Object.keys(metricFields)) {
            byId(id).textContent = "";
        }
        for (const operation of operations) {
            const meter = byId(`report-meter-${operation}`);
            meter.max = 1;
            meter.value = 0;
            byId(`report-count-${operation}`).textContent = "";
            byId(`report-percent-${operation}`).textContent = "";
        }
    }

    function showStatus(message) {
        byId("reports-status").textContent = message;
        byId("reports-status").hidden = false;
    }

    function hideStatus() {
        byId("reports-status").hidden = true;
        byId("reports-status").textContent = "";
    }

    function clearError() {
        byId("reports-error").hidden = true;
        byId("reports-error").textContent = "";
    }

    function showSignedOut(message) {
        clearSummary();
        clearError();
        byId("reports-controls").hidden = true;
        byId("reports-username").textContent = "";
        byId("reports-login").hidden = false;
        showStatus(message);
    }

    function endSession(message) {
        // Invalidate in-flight requests so they cannot repopulate private data.
        requestVersion += 1;
        sessionStorage.removeItem(auth.tokenKey);
        showSignedOut(message);
    }

    function renderSummary(summary) {
        for (const [id, field] of Object.entries(metricFields)) {
            byId(id).textContent = formatMetric(summary[field]);
        }
        for (const operation of operations) {
            const count = summary.operation_counts[operation];
            const meter = byId(`report-meter-${operation}`);
            meter.max = Math.max(summary.total, 1);
            meter.value = count;
            byId(`report-count-${operation}`).textContent = numberFormat.format(count);
            byId(`report-percent-${operation}`).textContent = percentFormat.format(
                summary.total === 0 ? 0 : count / summary.total
            );
        }
        byId("report-empty").hidden = summary.total !== 0;
    }

    function historyURL(limit, offset) {
        const params = new URLSearchParams({limit: String(limit), offset: String(offset)});
        return `/reports/history?${params}`;
    }

    async function loadHistory(token, limit, offset, isCurrent) {
        let history = await api(historyURL(limit, offset), token);

        // A record may have been deleted since the last page was viewed.
        // Recover by moving to the last available page, or page one if empty.
        if (isCurrent() && offset > 0 && offset >= history.total) {
            const lastOffset = history.total === 0
                ? 0 : Math.floor((history.total - 1) / limit) * limit;
            history = await api(historyURL(limit, lastOffset), token);
        }
        return history;
    }

    function utcTimestamp(value) {
        const date = new Date(value);
        return Number.isFinite(date.getTime())
            ? date.toISOString().slice(0, 19).replace("T", " ")
            : "—";
    }

    function appendHistoryCell(row, value) {
        const cell = document.createElement("td");
        // Never interpret API values as HTML. Preserve the actual numeric value.
        cell.textContent = String(value);
        row.append(cell);
    }

    function renderHistory(history) {
        historyPageSize = history.limit;
        historyOffset = history.offset;
        historyTotal = history.total;
        const rows = byId("report-history-rows");
        rows.replaceChildren();

        for (const record of history.items) {
            const row = document.createElement("tr");
            row.dataset.calculationId = String(record.id);
            for (const value of [
                record.id, operationLabels[record.type] ?? record.type,
                record.a, record.b, record.result, utcTimestamp(record.created_at)
            ]) {
                appendHistoryCell(row, value);
            }
            rows.append(row);
        }

        const hasRows = history.items.length > 0;
        const pages = Math.ceil(historyTotal / historyPageSize);
        const page = pages === 0 ? 0 : Math.floor(historyOffset / historyPageSize) + 1;
        const first = hasRows ? historyOffset + 1 : 0;
        const last = hasRows ? historyOffset + history.items.length : 0;
        byId("report-history-count").textContent =
            `Showing ${first}–${last} of ${historyTotal} calculations`;
        byId("report-page-number").textContent = `Page ${page} of ${pages}`;
        byId("report-history-scroll").hidden = !hasRows;
        byId("report-history-empty").hidden = hasRows;
        byId("report-page-size").value = String(historyPageSize);
        byId("report-page-size").disabled = false;
        byId("report-previous").disabled = historyOffset === 0;
        byId("report-next").disabled = historyOffset + historyPageSize >= historyTotal;
    }

    function handleReportError(error) {
        if (error.status === 401) {
            endSession("Your session has ended. Please sign in again.");
        } else {
            clearSummary();
            hideStatus();
            byId("reports-error").textContent = error.status === 503
                ? "The service is temporarily unavailable. Please try again."
                : "Unable to load your calculation report. Please try again.";
            byId("reports-error").hidden = false;
        }
    }

    async function refreshReport() {
        const token = sessionStorage.getItem(auth.tokenKey);
        const version = ++requestVersion;
        const isCurrent = () => version === requestVersion &&
            token === sessionStorage.getItem(auth.tokenKey);

        if (!token) {
            showSignedOut("Sign in to view your calculation reports.");
            return;
        }

        clearSummary();
        clearError();
        byId("reports-username").textContent = "";
        byId("reports-login").hidden = true;
        byId("reports-controls").hidden = false;
        byId("reports-refresh").disabled = true;
        showStatus("Loading calculation report…");

        try {
            const profile = await api("/users/me", token);
            if (!isCurrent()) {
                return;
            }
            byId("reports-username").textContent = profile.username;

            const summary = await api("/reports/summary", token);
            if (!isCurrent()) {
                return;
            }
            const history = await loadHistory(token, historyPageSize, historyOffset, isCurrent);
            if (!isCurrent()) {
                return;
            }
            renderSummary(summary);
            renderHistory(history);
            byId("reports-content").hidden = false;
            hideStatus();
        } catch (error) {
            if (!isCurrent()) {
                return;
            }
            handleReportError(error);
        } finally {
            if (isCurrent()) {
                byId("reports-refresh").disabled = false;
            }
        }
    }

    async function navigateHistory(limit, offset) {
        const token = sessionStorage.getItem(auth.tokenKey);
        const version = ++requestVersion;
        const isCurrent = () => version === requestVersion &&
            token === sessionStorage.getItem(auth.tokenKey);

        if (!token) {
            showSignedOut("Sign in to view your calculation reports.");
            return;
        }

        // Keep the summary and current rows in place while the next page loads.
        // Only the history endpoint is needed for a page change.
        clearError();
        byId("report-history-panel").setAttribute("aria-busy", "true");
        byId("report-history-count").textContent = "Loading history…";
        for (const id of ["reports-refresh", "report-page-size", "report-previous", "report-next"]) {
            byId(id).disabled = true;
        }

        try {
            const history = await loadHistory(token, limit, offset, isCurrent);
            if (isCurrent()) {
                renderHistory(history);
            }
        } catch (error) {
            if (isCurrent()) {
                handleReportError(error);
            }
        } finally {
            if (isCurrent()) {
                byId("report-history-panel").setAttribute("aria-busy", "false");
                byId("reports-refresh").disabled = false;
            }
        }
    }

    byId("reports-refresh").addEventListener("click", refreshReport);
    byId("report-page-size").addEventListener("change", (event) => {
        const selected = Number(event.target.value);
        if (!pageSizes.includes(selected)) {
            event.target.value = String(historyPageSize);
            return;
        }
        navigateHistory(selected, 0);
    });
    byId("report-previous").addEventListener("click", () => {
        if (historyOffset > 0) {
            navigateHistory(historyPageSize, Math.max(0, historyOffset - historyPageSize));
        }
    });
    byId("report-next").addEventListener("click", () => {
        if (historyOffset + historyPageSize < historyTotal) {
            navigateHistory(historyPageSize, historyOffset + historyPageSize);
        }
    });
    byId("reports-logout").addEventListener("click", () => {
        endSession("Sign in to view your calculation reports.");
        window.location.assign("/login");
    });

    // Re-check authorization if a browser restores this page from history.
    window.addEventListener("pageshow", (event) => {
        if (event.persisted) {
            refreshReport();
        }
    });
    refreshReport();
})();
