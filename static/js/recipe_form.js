(function () {
    "use strict";

    const addButton = document.getElementById("add-ingredient");
    const rows = document.getElementById("ingredient-rows");
    const template = document.getElementById("empty-ingredient-row");
    const totalForms = document.querySelector(
        'input[name="ingredients-TOTAL_FORMS"]'
    );

    if (!addButton || !rows || !template || !totalForms) {
        return;
    }

    addButton.addEventListener("click", function () {
        const index = parseInt(totalForms.value, 10);
        const html = template.innerHTML.replace(/__prefix__/g, index);
        const wrapper = document.createElement("tbody");
        wrapper.innerHTML = html.trim();
        const row = wrapper.querySelector("tr");
        if (!row) {
            return;
        }
        rows.appendChild(row);
        totalForms.value = index + 1;
        const firstInput = row.querySelector(
            'input:not([type="hidden"]):not([type="checkbox"])'
        );
        if (firstInput) {
            firstInput.focus();
        }
    });

    rows.addEventListener("click", function (event) {
        const button = event.target.closest(".remove-ingredient");
        if (!button) {
            return;
        }
        const row = button.closest(".ingredient-row");
        if (!row) {
            return;
        }
        const deleteInput = row.querySelector('input[name$="-DELETE"]');
        if (deleteInput) {
            deleteInput.checked = true;
        }
        row.classList.add("d-none");
    });
})();
