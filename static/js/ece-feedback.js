(() => {
    const dismissFlash = (flash) => {
        flash.classList.add("ece-toast--leaving");
        window.setTimeout(() => flash.remove(), 220);
    };

    document.querySelectorAll("[data-auto-dismiss]").forEach((flash) => {
        const delay = Number.parseInt(flash.dataset.autoDismiss, 10);
        window.setTimeout(() => dismissFlash(flash), Number.isFinite(delay) ? delay : 7000);

        if (!flash.querySelector("[data-dismiss-flash]")) {
            const dismissButton = document.createElement("button");
            dismissButton.type = "button";
            dismissButton.dataset.dismissFlash = "";
            dismissButton.className = "ece-toast__dismiss";
            dismissButton.setAttribute("aria-label", "Fermer la notification");
            dismissButton.textContent = "×";
            flash.append(dismissButton);
        }
    });

    document.addEventListener("click", (event) => {
        const dismissButton = event.target instanceof Element
            ? event.target.closest("[data-dismiss-flash]")
            : null;
        if (dismissButton) {
            const flash = dismissButton.closest("[data-auto-dismiss]");
            if (flash) dismissFlash(flash);
        }
    });

    const dialog = document.getElementById("ece-confirm-dialog");
    if (!dialog) return;

    const title = dialog.querySelector("[data-confirm-title]");
    const message = dialog.querySelector("[data-confirm-message]");
    const confirmButton = dialog.querySelector("[data-confirm-accept]");
    let pendingForm = null;
    let pendingSubmitter = null;
    const approvedForms = new WeakSet();

    document.addEventListener("submit", (event) => {
        const form = event.target;
        if (!(form instanceof HTMLFormElement) || !form.dataset.confirmMessage) return;
        if (approvedForms.has(form)) {
            approvedForms.delete(form);
            return;
        }

        event.preventDefault();
        pendingForm = form;
        pendingSubmitter = event.submitter;
        title.textContent = form.dataset.confirmTitle || "Confirmer cette action";
        message.textContent = form.dataset.confirmMessage;
        confirmButton.textContent = form.dataset.confirmLabel || "Confirmer";
        dialog.showModal();
    });

    dialog.querySelector("[data-confirm-cancel]").addEventListener("click", () => {
        pendingForm = null;
        pendingSubmitter = null;
        dialog.close();
    });

    confirmButton.addEventListener("click", () => {
        if (!pendingForm) return;

        const form = pendingForm;
        const submitter = pendingSubmitter;
        pendingForm = null;
        pendingSubmitter = null;
        approvedForms.add(form);
        dialog.close();
        if (submitter && submitter.form === form) {
            form.requestSubmit(submitter);
        } else {
            form.requestSubmit();
        }
    });

    dialog.addEventListener("close", () => {
        pendingForm = null;
        pendingSubmitter = null;
    });
})();
