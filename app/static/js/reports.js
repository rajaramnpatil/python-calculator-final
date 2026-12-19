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
    const emptyFilters = Object.freeze({type: "", start_date: "", end_date: ""});
    const filterFields = {
        type: byId("report-filter-type"),
        start_date: byId("report-start-date"),
        end_date: byId("report-end-date")
    };
    const exportHint = "CSV contains all matching records (up to 10,000), not just this page.";
    let appliedFilters = emptyFilters;
    let filterBusy = true;
    let reportReady = false;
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

    async function requestReport(path, token, accept = "application/json") {
        const response = await fetch(path, {
            headers: {"Authorization": `Bearer ${token}`, "Accept": accept},
            cache: "no-store"
        });
        if (!response.ok) {
            throw new ReportError(response.status);
        }
        return response;
    }

    async function api(path, token) {
        const response = await requestReport(path, token);
        return response.json();
    }

    function readFilters() {
        return Object.fromEntries(
            Object.entries(filterFields).map(([key, field]) => [key, field.value])
        );
    }

    function hasDraftChanges() {
        const draft = readFilters();
        return Object.keys(appliedFilters).some(key => draft[key] !== appliedFilters[key]) ||
            Object.values(filterFields).some(field => !field.validity.valid);
    }

    function updateExportButton() {
        const pending = hasDraftChanges();
        byId("report-export").disabled = filterBusy || !reportReady || pending;
        byId("report-export-scope").textContent = pending
            ? "Apply filters before downloading the CSV."
            : exportHint;
    }

    function setFilterBusy(busy) {
        filterBusy = busy;
        for (const field of Object.values(filterFields)) {
            field.disabled = busy;
        }
        byId("report-apply-filters").disabled = busy;
        byId("report-reset-filters").disabled = busy;
        updateExportButton();
    }

    function clearFilterError() {
        const error = byId("report-filter-error");
        error.textContent = "";
        error.hidden = true;
        for (const field of Object.values(filterFields)) {
            field.removeAttribute("aria-invalid");
        }
    }

    function rejectFilter(field, message) {
        const error = byId("report-filter-error");
        error.textContent = message;
        error.hidden = false;
        field.setAttribute("aria-invalid", "true");
        field.focus();
        return null;
    }

    function validatedFilters() {
        clearFilterError();
        const filters = readFilters();
        if (filters.type && !operations.includes(filters.type)) {
            return rejectFilter(filterFields.type, "Select a valid operation type.");
        }
        for (const key of ["start_date", "end_date"]) {
            const value = filters[key];
            if (!filterFields[key].validity.valid ||
                    (value && !/^\d{4}-\d{2}-\d{2}$/.test(value))) {
                return rejectFilter(filterFields[key], "Enter a valid date.");
            }
        }
        if (filters.start_date && filters.end_date && filters.start_date > filters.end_date) {
            return rejectFilter(filterFields.end_date, "End date must be on or after the start date.");
        }
        return Object.freeze(filters);
    }

    function reportURL(path, filters, pagination = {}) {
        const params = new URLSearchParams(pagination);
        for (const [key, value] of Object.entries(filters)) {
            if (value !== "") {
                params.set(key, value);
            }
        }
        const query = params.toString();
        return query ? `${path}?${query}` : path;
    }

    function filterDescription(filters) {
        if (!filters.type && !filters.start_date && !filters.end_date) {
            return "All time";
        }
        const operation = filters.type ? operationLabels[filters.type] : "All operations";
        let range = "All time";
        if (filters.start_date && filters.end_date) {
            range = `${filters.start_date} to ${filters.end_date}`;
        } else if (filters.start_date) {
            range = `From ${filters.start_date}`;
        } else if (filters.end_date) {
            range = `Through ${filters.end_date}`;
        }
        return `${operation} · ${range}`;
    }

    function clearExportFeedback() {
        for (const id of ["report-export-message", "report-export-error"]) {
            byId(id).hidden = true;
            byId(id).textContent = "";
        }
    }

    function showExportFeedback(id, message) {
        clearExportFeedback();
        byId(id).textContent = message;
        byId(id).hidden = false;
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
        reportReady = false;
        updateExportButton();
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
        appliedFilters = emptyFilters;
        historyOffset = 0;
        byId("report-filter-form").reset();
        clearFilterError();
        clearExportFeedback();
        clearSummary();
        clearError();
        setFilterBusy(true);
        byId("report-filter-panel").hidden = true;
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
        const filtered = Object.values(appliedFilters).some(Boolean);
        byId("report-applied-scope").textContent = filterDescription(appliedFilters);
        byId("report-empty").textContent = filtered
            ? "No calculations match the applied filters."
            : "No calculations yet. Add a calculation to see your statistics.";
        byId("report-empty").hidden = summary.total !== 0;
        byId("report-history-empty").textContent = filtered
            ? "No calculations match the applied filters."
            : "No calculations to display.";
    }

    function historyURL(limit, offset, filters) {
        return reportURL("/reports/history", filters, {
            limit: String(limit), offset: String(offset)
        });
    }

    async function loadHistory(token, limit, offset, filters, isCurrent) {
        let history = await api(historyURL(limit, offset, filters), token);

        // A record may have been deleted since the last page was viewed.
        // Recover by moving to the last available page, or page one if empty.
        if (isCurrent() && offset > 0 && offset >= history.total) {
            const lastOffset = history.total === 0
                ? 0 : Math.floor((history.total - 1) / limit) * limit;
            history = await api(historyURL(limit, lastOffset, filters), token);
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
        setPagerBusy(false);
    }

    function setPagerBusy(busy) {
        byId("report-page-size").disabled = busy;
        byId("report-previous").disabled = busy || historyOffset === 0;
        byId("report-next").disabled = busy || historyOffset + historyPageSize >= historyTotal;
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

        const filters = appliedFilters;
        clearSummary();
        clearError();
        clearExportFeedback();
        setFilterBusy(true);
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
            byId("report-filter-panel").hidden = false;

            const summary = await api(reportURL("/reports/summary", filters), token);
            if (!isCurrent()) {
                return;
            }
            const history = await loadHistory(token, historyPageSize, historyOffset, filters, isCurrent);
            if (!isCurrent()) {
                return;
            }
            renderSummary(summary);
            renderHistory(history);
            reportReady = true;
            byId("reports-content").hidden = false;
            hideStatus();
        } catch (error) {
            if (!isCurrent()) {
                return;
            }
            handleReportError(error);
        } finally {
            if (isCurrent()) {
                setFilterBusy(false);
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
        const filters = appliedFilters;
        clearError();
        clearExportFeedback();
        setFilterBusy(true);
        byId("report-history-panel").setAttribute("aria-busy", "true");
        byId("report-history-count").textContent = "Loading history…";
        byId("reports-refresh").disabled = true;
        setPagerBusy(true);

        try {
            const history = await loadHistory(token, limit, offset, filters, isCurrent);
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
                setFilterBusy(false);
                byId("reports-refresh").disabled = false;
            }
        }
    }

    async function downloadReport() {
        if (!reportReady || filterBusy || hasDraftChanges()) {
            return;
        }
        const token = sessionStorage.getItem(auth.tokenKey);
        const version = ++requestVersion;
        const isCurrent = () => version === requestVersion &&
            token === sessionStorage.getItem(auth.tokenKey);
        if (!token) {
            showSignedOut("Sign in to view your calculation reports.");
            return;
        }

        // Capture the applied filters, not a potentially unsubmitted draft.
        const filters = appliedFilters;
        setFilterBusy(true);
        setPagerBusy(true);
        byId("reports-refresh").disabled = true;
        showExportFeedback("report-export-message", "Preparing CSV…");

        try {
            const response = await requestReport(reportURL("/reports/export", filters), token, "text/csv");
            if (!(response.headers.get("Content-Type") || "").startsWith("text/csv")) {
                throw new Error("Unexpected export response type");
            }
            const blob = await response.blob();
            if (!isCurrent()) {
                return;
            }

            // The server generates the CSV; the browser uses a temporary URL.
            const url = URL.createObjectURL(blob);
            const link = document.createElement("a");
            link.href = url;
            link.download = "calculation-report.csv";
            document.body.append(link);
            try {
                link.click();
            } finally {
                link.remove();
                setTimeout(() => URL.revokeObjectURL(url), 1000);
            }
            showExportFeedback("report-export-message", "CSV download started.");
        } catch (error) {
            if (!isCurrent()) {
                return;
            }
            if (error.status === 401) {
                endSession("Your session has ended. Please sign in again.");
            } else {
                const message = error.status === 422
                    ? "Unable to export. Narrow the filters to at most 10,000 records and try again."
                    : error.status === 503
                        ? "The service is temporarily unavailable. Please try again."
                        : "Unable to download the CSV. Please try again.";
                showExportFeedback("report-export-error", message);
            }
        } finally {
            if (isCurrent()) {
                setPagerBusy(false);
                setFilterBusy(false);
                byId("reports-refresh").disabled = false;
            }
        }
    }

    byId("report-filter-form").addEventListener("submit", (event) => {
        event.preventDefault();
        if (filterBusy) {
            return;
        }
        const filters = validatedFilters();
        if (filters !== null) {
            appliedFilters = filters;
            historyOffset = 0;
            refreshReport();
        }
    });
    byId("report-reset-filters").addEventListener("click", () => {
        if (filterBusy) {
            return;
        }
        byId("report-filter-form").reset();
        clearFilterError();
        appliedFilters = emptyFilters;
        historyOffset = 0;
        refreshReport();
    });
    for (const field of Object.values(filterFields)) {
        field.addEventListener("input", () => {
            clearFilterError();
            clearExportFeedback();
            updateExportButton();
        });
    }
    byId("report-export").addEventListener("click", downloadReport);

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
