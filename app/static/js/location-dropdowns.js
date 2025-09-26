// /app/static/js/location-dropdowns.js
document.addEventListener("DOMContentLoaded", function () {
    const countrySelect = document.getElementById("country");
    const stateSelect = document.getElementById("state");
    const citySelect = document.getElementById("city");

    async function fetchStates(countryCode) {
        if (!countryCode) {
            stateSelect.innerHTML = "<option value=''>Select state</option>";
            citySelect.innerHTML = "<option value=''>Select city</option>";
            return;
        }
        try {
            const res = await fetch(`/api/states/${countryCode}`);
            const data = await res.json();
            stateSelect.innerHTML = "<option value=''>Select state</option>";
            data.forEach(st => {
                const opt = document.createElement("option");
                opt.value = st.state_code;
                opt.textContent = st.name;
                stateSelect.appendChild(opt);
            });
            citySelect.innerHTML = "<option value=''>Select city</option>";
        } catch (err) {
            console.error("Error fetching states:", err);
        }
    }

    async function fetchCities(countryCode, stateCode) {
        if (!countryCode || !stateCode) {
            citySelect.innerHTML = "<option value=''>Select city</option>";
            return;
        }
        try {
            const res = await fetch(`/api/cities/${countryCode}/${stateCode}`);
            const data = await res.json();
            citySelect.innerHTML = "<option value=''>Select city</option>";
            data.forEach(ct => {
                const opt = document.createElement("option");
                opt.value = ct.name; // using name as backend expects
                opt.textContent = ct.name;
                citySelect.appendChild(opt);
            });
        } catch (err) {
            console.error("Error fetching cities:", err);
        }
    }

    if (countrySelect) {
        countrySelect.addEventListener("change", e => {
            fetchStates(e.target.value);
        });
    }

    if (stateSelect) {
        stateSelect.addEventListener("change", e => {
            fetchCities(countrySelect.value, e.target.value);
        });
    }
});
