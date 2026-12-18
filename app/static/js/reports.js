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

    function clearSummary() {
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
        byId("reports-content").hidden = false;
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
            renderSummary(summary);
            hideStatus();
        } catch (error) {
            if (!isCurrent()) {
                return;
            }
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
        } finally {
            if (isCurrent()) {
                byId("reports-refresh").disabled = false;
            }
        }
    }

    byId("reports-refresh").addEventListener("click", refreshReport);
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
