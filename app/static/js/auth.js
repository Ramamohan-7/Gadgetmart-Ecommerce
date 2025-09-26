// /app/static/js/auth.js - FINAL & COMPLETE
document.addEventListener('DOMContentLoaded', function () {

    // ---------- 1) PASSWORD TOGGLE ----------
    (function passwordToggle(){
        const toggleBtn = document.getElementById('toggle-password');
        const passwordInput = document.getElementById('password');
        if (toggleBtn && passwordInput) {
            toggleBtn.addEventListener('click', function () {
                if (passwordInput.type === 'password') {
                    passwordInput.type = 'text';
                    this.classList.remove('bi-eye-slash');
                    this.classList.add('bi-eye');
                } else {
                    passwordInput.type = 'password';
                    this.classList.remove('bi-eye');
                    this.classList.add('bi-eye-slash');
                }
            });
        }
    })();

    // ---------- 2) CAPTCHA REFRESH (AJAX) ----------
    (function captchaRefresh(){
        const btn = document.getElementById('captcha-refresh');
        const captcha = document.getElementById('captcha-image');
        if (btn && captcha) {
            btn.addEventListener('click', function () {
                fetch('/refresh_captcha', { credentials: 'same-origin' })
                    .then(r => r.json())
                    .then(data => {
                        // keep <span> markup if the server returned text
                        if (data && data.captcha_text) {
                            captcha.innerHTML = '<span>' + data.captcha_text + '</span>';
                        }
                    })
                    .catch(err => console.error('Captcha refresh failed', err));
            });
        }
    })();

    // ---------- 3) BOOTSTRAP VALIDATION + AUTO-FOCUS ----------
    (function validationAndFocus(){
        const forms = document.querySelectorAll('.needs-validation');
        Array.prototype.slice.call(forms).forEach(function (form) {
            form.addEventListener('submit', function (event) {
                if (!form.checkValidity()) {
                    event.preventDefault();
                    event.stopPropagation();
                    // focus first invalid
                    const firstInvalid = form.querySelector(':invalid');
                    if (firstInvalid) {
                        setTimeout(() => firstInvalid.focus(), 50);
                    }
                }
                form.classList.add('was-validated');
            }, false);
        });
    })();

    // ---------- 4) COUNTRY / STATE / CITY DYNAMIC LOAD ----------
    (function dynamicLocationLoad(){
        const countrySelect = document.getElementById('country-select');
        const stateSelect = document.getElementById('state-select');
        const citySelect = document.getElementById('city-select');

        // helper: fill options
        function fill(selectEl, items, placeholder){
            selectEl.innerHTML = '';
            const p = document.createElement('option');
            p.value = '';
            p.textContent = placeholder || 'Select';
            selectEl.appendChild(p);
            if (Array.isArray(items)) {
                items.forEach(it => {
                    const o = document.createElement('option');
                    // items can be objects like {iso2: 'IN', name:'India'} or {name: 'City'}
                    if (it.iso2) {
                        o.value = it.iso2;
                        o.textContent = it.name;
                    } else if (it.code) {
                        o.value = it.code;
                        o.textContent = it.name;
                    } else {
                        o.value = it.name;
                        o.textContent = it.name;
                    }
                    selectEl.appendChild(o);
                });
            }
        }

        if (countrySelect) {
            countrySelect.addEventListener('change', function () {
                const c = this.value;
                if (!c) {
                    fill(stateSelect, [], 'Select State');
                    fill(citySelect, [], 'Select City');
                    return;
                }
                fetch('/api/states/' + encodeURIComponent(c))
                    .then(r => r.json())
                    .then(states => fill(stateSelect, states, 'Select State'))
                    .catch(err => {
                        console.error('Failed to load states', err);
                        fill(stateSelect, [], 'Select State');
                    });

                // clear cities until state chosen
                fill(citySelect, [], 'Select City');
            });
        }

        if (stateSelect) {
            stateSelect.addEventListener('change', function () {
                const country = countrySelect ? countrySelect.value : '';
                const state = this.value;
                if (!country || !state) {
                    fill(citySelect, [], 'Select City');
                    return;
                }
                fetch('/api/cities/' + encodeURIComponent(country) + '/' + encodeURIComponent(state))
                    .then(r => r.json())
                    .then(cities => fill(citySelect, cities, 'Select City'))
                    .catch(err => {
                        console.error('Failed to load cities', err);
                        fill(citySelect, [], 'Select City');
                    });
            });
        }
    })();

    // ---------- 5) ROLE SELECT: SHOW/HIDE SELLER FIELDS ----------
    (function roleSelectToggle(){
        const roleSelect = document.getElementById('role-select'); // register form should have <select id="role-select">
        if (!roleSelect) return;
        const sellerBlock = document.getElementById('seller-fields'); // seller fields wrapper
        const buyerBlock = document.getElementById('buyer-fields'); // buyer fields wrapper (if present)

        function toggle() {
            const role = roleSelect.value;
            if (role === 'seller') {
                if (sellerBlock) sellerBlock.style.display = 'block';
                if (buyerBlock) buyerBlock.style.display = 'none';
            } else {
                if (sellerBlock) sellerBlock.style.display = 'none';
                if (buyerBlock) buyerBlock.style.display = 'block';
            }
        }

        roleSelect.addEventListener('change', toggle);
        // initial
        toggle();
    })();

});
// /app/static/js/auth.js - FINAL EXTENDED VERSION WITH PASSWORD MATCH CHECK

document.addEventListener('DOMContentLoaded', function () {

    // --- Password Visibility Toggle (login + reset password) ---
    function setupPasswordToggle(inputId, toggleId) {
        const input = document.getElementById(inputId);
        const toggle = document.getElementById(toggleId);

        if (input && toggle) {
            toggle.addEventListener('click', function () {
                const type = input.getAttribute('type') === 'password' ? 'text' : 'password';
                input.setAttribute('type', type);
                this.classList.toggle('bi-eye-slash');
                this.classList.toggle('bi-eye');
            });
        }
    }

    // For login form
    setupPasswordToggle('password', 'toggle-password');

    // For reset password form (new + confirm)
    setupPasswordToggle('new_password', 'toggle-new-password');
    setupPasswordToggle('confirm_password', 'toggle-confirm-password');

    // --- Password Match Validation (Reset Password Page) ---
    const newPasswordInput = document.getElementById('new_password');
    const confirmPasswordInput = document.getElementById('confirm_password');
    const resetForm = document.getElementById('reset-password-form');

    function validatePasswords() {
        if (newPasswordInput && confirmPasswordInput) {
            if (confirmPasswordInput.value !== '' && newPasswordInput.value !== confirmPasswordInput.value) {
                confirmPasswordInput.classList.add('is-invalid');
                return false;
            } else {
                confirmPasswordInput.classList.remove('is-invalid');
                return true;
            }
        }
        return true;
    }

    if (newPasswordInput && confirmPasswordInput) {
        newPasswordInput.addEventListener('input', validatePasswords);
        confirmPasswordInput.addEventListener('input', validatePasswords);

        if (resetForm) {
            resetForm.addEventListener('submit', function (e) {
                if (!validatePasswords()) {
                    e.preventDefault();
                }
            });
        }
    }

    // --- CAPTCHA Refresh Functionality ---
    const captchaRefreshBtn = document.getElementById('captcha-refresh');
    const captchaImage = document.getElementById('captcha-image');

    if (captchaRefreshBtn && captchaImage) {
        captchaRefreshBtn.addEventListener('click', function () {
            fetch('/refresh_captcha')
                .then(response => response.json())
                .then(data => {
                    captchaImage.textContent = data.captcha_text;
                });
        });
    }

    // --- Seller Fields Toggle on Register Page ---
    const buyerRadio = document.getElementById('buyer');
    const sellerRadio = document.getElementById('seller');
    const sellerFields = document.getElementById('seller-fields');
    const businessNameInput = document.getElementById('business_name');
    const businessAddressInput = document.getElementById('business_address');

    function toggleSellerFields() {
        if (sellerRadio && sellerRadio.checked) {
            sellerFields.classList.add('show');
            // Make seller fields required when visible
            if (businessNameInput) businessNameInput.required = true;
            if (businessAddressInput) businessAddressInput.required = true;
        } else if (sellerFields) {
            sellerFields.classList.remove('show');
            // Make seller fields not required when hidden
            if (businessNameInput) businessNameInput.required = false;
            if (businessAddressInput) businessAddressInput.required = false;
        }
    }

    if (buyerRadio) {
        buyerRadio.addEventListener('change', toggleSellerFields);
    }
    if (sellerRadio) {
        sellerRadio.addEventListener('change', toggleSellerFields);
    }

});
