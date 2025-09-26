// /app/static/js/main.js - FIXED FINAL VERSION
document.addEventListener('DOMContentLoaded', function () {

    // --- 1. Desktop User Profile Dropdown ---
    const userProfileDropdown = document.querySelector('.user-profile-dropdown');
    if (userProfileDropdown) {
        const toggle = userProfileDropdown.querySelector('a');
        toggle.addEventListener('click', function (event) {
            event.preventDefault();
            this.parentElement.classList.toggle('open');
        });
    }
    window.addEventListener('click', function (e) {
        if (userProfileDropdown && !userProfileDropdown.contains(e.target)) {
            userProfileDropdown.classList.remove('open');
        }
    });

    // This function will handle the submission for any search form on the page
    function handleSearchSubmit(event) {
        // 1. Prevent the form from submitting in the default way (reloading the page)
        event.preventDefault();

        // 2. Find the input field within the form that was submitted
        const searchInput = this.querySelector('input[name="q"]');
        if (!searchInput) return; // Failsafe if the form has no input

        // 3. Get the search term from the input, trimming whitespace
        const searchTerm = searchInput.value.trim();

        // 4. Only redirect if the user actually typed something
        if (searchTerm) {
            // 5. Construct the URL for your search page and redirect the user
            // This will go to a URL like: /search?q=iphone
            window.location.href = `/search?q=${encodeURIComponent(searchTerm)}`;
        }
    }

    // Find all search forms on the page (desktop and mobile modal)
    const allSearchForms = document.querySelectorAll('.nav-search-form');

    // Attach the same handler to each form
    allSearchForms.forEach(form => {
        // We need to wrap it in a proper <form> tag in the HTML for this to work
        // Let's find the parent form
        const parentForm = form.closest('form');
        if (parentForm) {
            parentForm.addEventListener('submit', handleSearchSubmit);
        } else {
            // If it's not wrapped in a form, we can listen to the button click
            const submitButton = form.querySelector('button[type="submit"]');
            if(submitButton) {
                submitButton.addEventListener('click', function(e) {
                    e.preventDefault(); // Prevent default button action
                    const searchInput = form.querySelector('input[name="q"]');
                    const searchTerm = searchInput.value.trim();
                    if (searchTerm) {
                        window.location.href = `/search?q=${encodeURIComponent(searchTerm)}`;
                    }
                });
            }
        }
    });

    // --- 2. Mobile Sidebar & Overlay ---
    const mobileNavToggle = document.getElementById('mobile-nav-toggle');
    const mobileSidebar = document.getElementById('mobile-sidebar');
    const sidebarOverlay = document.getElementById('sidebar-overlay');
    const closeSidebarBtn = document.getElementById('close-sidebar-btn');

    const openSidebar = () => {
        mobileSidebar.classList.add('active');
        sidebarOverlay.classList.add('active');
    };
    const closeSidebar = () => {
        mobileSidebar.classList.remove('active');
        sidebarOverlay.classList.remove('active');
    };

    mobileNavToggle?.addEventListener('click', openSidebar);
    sidebarOverlay?.addEventListener('click', closeSidebar);
    closeSidebarBtn?.addEventListener('click', closeSidebar);

    // --- 3. Mobile Search Modal ---
    const mobileSearchIcon = document.getElementById('mobile-search-icon');
    const searchModal = document.getElementById('search-modal');
    const closeSearchBtn = document.getElementById('close-search-btn');

    mobileSearchIcon?.addEventListener('click', (e) => {
        e.preventDefault();
        searchModal?.classList.add('active');
    });
    closeSearchBtn?.addEventListener('click', () => searchModal?.classList.remove('active'));

    // --- 4. Sidebar Category Accordion ---
    const desktopCategories = document.querySelector('.category-navbar-desktop .category-links');
    const sidebarLinksContainer = document.getElementById('sidebar-categories');

    if (desktopCategories && sidebarLinksContainer) {
        desktopCategories.querySelectorAll('li').forEach(li => {
            const clone = li.cloneNode(true);
            sidebarLinksContainer.appendChild(clone);
        });

        // Add accordion behavior
        sidebarLinksContainer.querySelectorAll('.nav-item-dropdown > a').forEach(toggle => {
            toggle.addEventListener('click', function (event) {
                event.preventDefault();
                const parentLi = this.parentElement;

                // Close others
                sidebarLinksContainer.querySelectorAll('.nav-item-dropdown').forEach(item => {
                    if (item !== parentLi) item.classList.remove('open');
                });

                // Toggle current
                parentLi.classList.toggle('open');
            });
        });
    }

    // --- 5. Cart & Wishlist Login Check ---
    const wishlistLinks = document.querySelectorAll('a[aria-label="Wishlist"]');
    const cartLinks = document.querySelectorAll('a[aria-label="Cart"]');
    const loginRequiredModal = new bootstrap.Modal(document.getElementById('loginRequiredModal'));

    function handleProtectedLinkClick(e) {
        const loggedIn = document.body.dataset.loggedin === "true";
        if (!loggedIn) {
            e.preventDefault();
            loginRequiredModal.show(); // show modal instead of alert
        }
    }

    wishlistLinks.forEach(link => link.addEventListener('click', handleProtectedLinkClick));
    cartLinks.forEach(link => link.addEventListener('click', handleProtectedLinkClick));
});
