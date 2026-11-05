(() => {
    const loader = document.getElementById("ece-page-loader");
    if (!loader) return;

    const hideLoader = () => {
        loader.classList.add("ece-loader--hidden");
        window.setTimeout(() => loader.remove(), 350);
    };

    window.addEventListener("load", hideLoader, { once: true });

    document.addEventListener("submit", (event) => {
        if (!(event.target instanceof HTMLFormElement)) return;
        if (!event.target.checkValidity()) return;

        loader.classList.remove("ece-loader--hidden");
        loader.querySelector(".ece-loader__label").textContent = "Connexion en cours…";
    });
})();
