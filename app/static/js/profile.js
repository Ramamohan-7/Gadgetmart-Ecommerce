document.addEventListener("DOMContentLoaded", function () {
    function fetchStates(countryCode, stateSelect) {
        fetch(`/api/states/${countryCode}`)
            .then(res => res.json())
            .then(data => {
                stateSelect.innerHTML = "";
                data.forEach(state => {
                    let option = document.createElement("option");
                    option.value = state.iso2;
                    option.textContent = state.name;
                    stateSelect.appendChild(option);
                });
            });
    }

    function fetchCities(countryCode, stateCode, citySelect) {
        fetch(`/api/cities/${countryCode}/${stateCode}`)
            .then(res => res.json())
            .then(data => {
                citySelect.innerHTML = "";
                data.forEach(city => {
                    let option = document.createElement("option");
                    option.value = city.name;
                    option.textContent = city.name;
                    citySelect.appendChild(option);
                });
            });
    }

    const countrySelects = document.querySelectorAll("select[id$='country-select']");
    countrySelects.forEach(countrySelect => {
        countrySelect.addEventListener("change", function () {
            const stateSelect = this.closest(".row").querySelector("select[id$='state-select']");
            const citySelect = this.closest(".row").querySelector("select[id$='city-select']");
            fetchStates(this.value, stateSelect);
            stateSelect.addEventListener("change", function () {
                fetchCities(countrySelect.value, this.value, citySelect);
            });
        });
    });
});
