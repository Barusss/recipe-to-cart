(function () {
    "use strict";

    const root = document.getElementById("shopping-list-detail");
    if (!root) {
        return;
    }

    const statusBox = document.getElementById("shopping-list-status");
    const progressBar = document.getElementById("shopping-progress-bar");
    const checkedCount = document.getElementById("shopping-checked-count");
    const totalCount = document.getElementById("shopping-total-count");
    const csrfInput = root.querySelector('input[name="csrfmiddlewaretoken"]');
    const checkboxes = Array.from(
        document.querySelectorAll(".shopping-item-check")
    );

    function showStatus(message) {
        statusBox.textContent = message || "";
        statusBox.classList.toggle("d-none", !message);
    }

    function updateRow(row, checked) {
        if (!row) {
            return;
        }
        row.classList.toggle("table-success", checked);
        const name = row.querySelector(".shopping-item-name");
        if (name) {
            name.classList.toggle("text-decoration-line-through", checked);
            name.classList.toggle("text-secondary", checked);
        }
    }

    function updateProgress() {
        const total = checkboxes.length;
        const checked = checkboxes.filter(function (box) {
            return box.checked;
        }).length;
        const percent = total ? Math.round((checked * 100) / total) : 0;
        if (progressBar) {
            progressBar.style.width = percent + "%";
            progressBar.setAttribute("aria-valuenow", String(percent));
        }
        const container = progressBar ? progressBar.closest(".progress") : null;
        if (container) {
            container.setAttribute("aria-valuenow", String(percent));
        }
        if (checkedCount) {
            checkedCount.textContent = String(checked);
        }
        if (totalCount) {
            totalCount.textContent = String(total);
        }
    }

    document
        .querySelectorAll(".shopping-item-form")
        .forEach(function (form) {
            const checkbox = form.querySelector(".shopping-item-check");
            const submitButton = form.querySelector(".shopping-item-submit");
            if (!checkbox || !form.dataset.apiUrl) {
                return;
            }
            if (submitButton) {
                submitButton.classList.add("d-none");
            }

            checkbox.addEventListener("change", async function () {
                const previous = !checkbox.checked;
                const row = form.closest("tr");
                showStatus("");
                checkbox.disabled = true;
                form.setAttribute("aria-busy", "true");
                try {
                    const response = await fetch(form.dataset.apiUrl, {
                        method: "PATCH",
                        credentials: "same-origin",
                        headers: {
                            Accept: "application/json",
                            "Content-Type": "application/json",
                            "X-CSRFToken": csrfInput ? csrfInput.value : "",
                        },
                        body: JSON.stringify({ is_checked: checkbox.checked }),
                    });
                    if (response.status === 403) {
                        throw new Error(
                            "Не удалось обновить отметку: проверьте вход в аккаунт."
                        );
                    }
                    if (!response.ok) {
                        throw new Error(
                            "Не удалось обновить отметку. Попробуйте позже."
                        );
                    }
                    const data = await response.json();
                    checkbox.checked = Boolean(data.is_checked);
                    updateRow(row, checkbox.checked);
                    updateProgress();
                } catch (error) {
                    checkbox.checked = previous;
                    showStatus(
                        error.message ||
                            "Не удалось обновить отметку. Попробуйте позже."
                    );
                } finally {
                    checkbox.disabled = false;
                    form.removeAttribute("aria-busy");
                }
            });
        });
})();
