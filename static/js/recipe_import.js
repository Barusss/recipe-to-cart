(function () {
    "use strict";

    const root = document.getElementById("import-app");
    if (!root) {
        return;
    }

    const searchForm = document.getElementById("import-search-form");
    const queryInput = document.getElementById("import-query");
    const searchButton = document.getElementById("import-search-button");
    const loadingBox = document.getElementById("import-loading");
    const loadingText = document.getElementById("import-loading-text");
    const errorBox = document.getElementById("import-error");
    const noResultsBox = document.getElementById("import-no-results");
    const resultsContainer = document.getElementById("import-results");
    const csrfInput = root.querySelector('input[name="csrfmiddlewaretoken"]');
    const searchUrl = root.dataset.searchUrl;
    const importUrl = root.dataset.importUrl;
    const editUrlTemplate = root.dataset.editUrlTemplate;
    let importing = false;

    function setLoading(active, text) {
        loadingText.textContent = text || "";
        loadingBox.classList.toggle("d-none", !active);
    }

    function showError(message) {
        errorBox.textContent = message || "";
        errorBox.classList.toggle("d-none", !message);
    }

    function clearMessages() {
        showError("");
        noResultsBox.classList.add("d-none");
    }

    async function readError(response, fallback) {
        try {
            const data = await response.json();
            if (data && data.detail) {
                return String(data.detail);
            }
            for (const field of ["q", "source"]) {
                const value = data && data[field];
                if (value) {
                    return Array.isArray(value) ? value.join(" ") : String(value);
                }
            }
        } catch (error) {
            // Use the fallback message below.
        }
        return fallback;
    }

    function disableResultButtons(disabled) {
        resultsContainer
            .querySelectorAll(".import-result-button, .import-result-form button")
            .forEach(function (button) {
                button.disabled = disabled;
            });
    }

    function renderResults(results) {
        resultsContainer.replaceChildren();
        if (!results.length) {
            noResultsBox.classList.remove("d-none");
            return;
        }

        const heading = document.createElement("p");
        heading.className = "text-secondary";
        heading.append("Найдено рецептов: ");
        const count = document.createElement("strong");
        count.textContent = String(results.length);
        heading.append(count);

        const list = document.createElement("div");
        list.className = "list-group shadow-sm";

        results.forEach(function (result) {
            const item = document.createElement("div");
            item.className =
                "list-group-item d-flex flex-column flex-sm-row " +
                "justify-content-between align-items-sm-center gap-2";

            const info = document.createElement("div");
            const title = document.createElement("h2");
            title.className = "h6 mb-1";
            title.textContent = result.title;
            const meta = document.createElement("span");
            meta.className = "small text-secondary";
            meta.textContent = "TheMealDB · ID " + result.source_id;
            info.append(title, meta);

            const button = document.createElement("button");
            button.type = "button";
            button.className = "btn btn-outline-primary btn-sm import-result-button";
            button.textContent = "Импортировать";
            button.addEventListener("click", function () {
                importMeal(result.source_id);
            });

            item.append(info, button);
            list.append(item);
        });

        resultsContainer.append(heading, list);
    }

    async function search(query) {
        clearMessages();
        setLoading(true, "Ищем рецепты в TheMealDB...");
        searchButton.disabled = true;
        try {
            const url = new URL(searchUrl, window.location.origin);
            url.searchParams.set("source", "mealdb");
            url.searchParams.set("q", query);
            const response = await fetch(url, {
                headers: { Accept: "application/json" },
                credentials: "same-origin",
            });
            if (response.status === 401 || response.status === 403) {
                throw new Error("Сессия истекла. Войдите в аккаунт заново.");
            }
            if (!response.ok) {
                throw new Error(
                    await readError(
                        response,
                        "Не удалось выполнить поиск. Попробуйте позже."
                    )
                );
            }
            const results = await response.json();
            renderResults(Array.isArray(results) ? results : []);
        } catch (error) {
            resultsContainer.replaceChildren();
            showError(
                error.message ||
                    "Не удалось выполнить поиск. Проверьте соединение."
            );
        } finally {
            setLoading(false);
            searchButton.disabled = false;
        }
    }

    async function importMeal(mealId) {
        if (importing) {
            return;
        }
        importing = true;
        clearMessages();
        setLoading(true, "Импортируем рецепт...");
        disableResultButtons(true);
        try {
            const response = await fetch(importUrl, {
                method: "POST",
                credentials: "same-origin",
                headers: {
                    Accept: "application/json",
                    "Content-Type": "application/json",
                    "X-CSRFToken": csrfInput ? csrfInput.value : "",
                },
                body: JSON.stringify({ source: "mealdb", meal_id: mealId }),
            });
            if (response.status === 401 || response.status === 403) {
                throw new Error(
                    "Не удалось импортировать рецепт: проверьте вход в аккаунт."
                );
            }
            if (!response.ok) {
                throw new Error(
                    await readError(
                        response,
                        "Не удалось импортировать рецепт. Попробуйте другой рецепт."
                    )
                );
            }
            const data = await response.json();
            const editUrl =
                editUrlTemplate.replace("__id__", String(data.id)) +
                "?imported=1";
            window.location.assign(editUrl);
        } catch (error) {
            showError(
                error.message ||
                    "Не удалось импортировать рецепт. Попробуйте позже."
            );
            disableResultButtons(false);
            setLoading(false);
            importing = false;
        }
    }

    if (searchForm) {
        searchForm.addEventListener("submit", function (event) {
            event.preventDefault();
            const query = queryInput.value.trim();
            if (!query) {
                showError("Введите название блюда для поиска.");
                queryInput.focus();
                return;
            }
            search(query);
        });
    }

    resultsContainer
        .querySelectorAll(".import-result-form")
        .forEach(function (form) {
            form.addEventListener("submit", function (event) {
                event.preventDefault();
                const mealId = form.querySelector('input[name="meal_id"]').value;
                importMeal(mealId);
            });
        });
})();
