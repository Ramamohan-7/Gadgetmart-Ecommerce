document.addEventListener('DOMContentLoaded', function () {
    // --- STATE & SELECTORS ---
    const tableStates = {
        category_overview: { page: 1, limit: 5 },
        category_details: { page: 1, limit: 5 },
    };
    const statsContainer = document.getElementById('stats-container');
    const addCategoryForm = document.getElementById('addCategoryForm');
    const addSubcategoriesForm = document.getElementById('addSubcategoriesForm');
    const parentCategorySelect = document.getElementById('parentCategory');
    const tagInputContainer = document.getElementById('tag-input-container');
    const subcategoryInput = document.getElementById('subcategoryInput');
    let subcategoryTags = [];

    // --- INITIALIZATION ---
    initializePage();

    function initializePage() {
        setupFormListeners();
        setupTagInput();
        loadAllData();
    }
    
    // --- DATA FETCHING & RENDERING (UNCHANGED) ---
    async function loadAllData() {
        await Promise.all([
            loadStats(),
            populateCategoryDropdown(),
            fetchTableData('category_overview'),
            fetchTableData('category_details'),
        ]);
    }
    async function loadStats() {
        try {
            const response = await fetch('/admin/api/category_stats');
            const { stats } = await response.json();
            statsContainer.innerHTML = `
                <div class="stat-card card-lg gradient-users"><div class="card-body d-flex align-items-center gap-3"><div class="stat-icon icon-3d users"><i class="bi bi-grid-fill"></i></div><div class="flex-grow-1"><div class="small text-muted">Total Categories</div><div class="stat-value">${stats.totalCategories}</div></div></div></div>
                <div class="stat-card card-lg gradient-approvals"><div class="card-body d-flex align-items-center gap-3"><div class="stat-icon icon-3d approvals"><i class="bi bi-diagram-3-fill"></i></div><div class="flex-grow-1"><div class="small text-muted">Total Subcategories</div><div class="stat-value">${stats.totalSubcategories}</div></div></div></div>`;
        } catch (e) { console.error("Failed to load stats:", e); }
    }
    async function populateCategoryDropdown() {
        try {
            const response = await fetch('/admin/api/all_categories');
            const categories = await response.json();
            parentCategorySelect.innerHTML = '<option value="">Select a category</option>';
            categories.forEach(cat => { parentCategorySelect.innerHTML += `<option value="${cat.category_id}">${cat.name}</option>`; });
        } catch (e) { parentCategorySelect.innerHTML = '<option value="">Could not load categories</option>'; }
    }
    async function fetchTableData(tableName) {
        // ... (This function is correct and unchanged)
        const state = tableStates[tableName];
        const url = `/admin/api/${tableName}_table?page=${state.page}&limit=${state.limit}`;
        const tableCard = document.getElementById(`${tableName}TableCard`);
        const tableBody = tableCard.querySelector('tbody');
        tableBody.innerHTML = `<tr><td colspan="3" class="text-center p-4"><div class="spinner-border spinner-border-sm"></div></td></tr>`;
        try {
            const response = await fetch(url);
            if (!response.ok) throw new Error(`HTTP error! Status: ${response.status}`);
            const result = await response.json();
            if (result.error) throw new Error(result.error);
            renderTable(tableName, result.data, result.pagination);
        } catch (error) {
            console.error(`Error fetching ${tableName}:`, error);
            const colspan = window.tableHeaderGenerators[tableName]().match(/<th/g).length;
            tableBody.innerHTML = `<tr><td colspan="${colspan}" class="text-center p-4 text-danger">Could not load data. Check server logs.</td></tr>`;
        }
    }
    function renderTable(tableName, data, pagination) {
        // ... (This function is correct and unchanged)
        const tableCard = document.getElementById(`${tableName}TableCard`);
        const thead = tableCard.querySelector('thead');
        const tbody = tableCard.querySelector('tbody');
        const footer = tableCard.querySelector('.card-footer');
        thead.innerHTML = window.tableHeaderGenerators[tableName]();
        tbody.innerHTML = '';
        if (!data || data.length === 0) {
            const colspan = thead.querySelector('tr').children.length;
            tbody.innerHTML = `<tr><td colspan="${colspan}" class="text-center text-muted p-4">No data found.</td></tr>`;
        } else {
            data.forEach(item => tbody.insertAdjacentHTML('beforeend', window.tableRowGenerators[tableName](item)));
        }
        renderPaginationControls(tableName, pagination, footer);
    }
    function renderPaginationControls(tableName, pagination, footer) {
        // ... (This function is correct and unchanged)
        const { current_page, total_pages, total_records } = pagination;
        const state = tableStates[tableName];
        let paginationLinks = '';
        if (total_pages > 1) {
             paginationLinks += `<li class="page-item ${current_page === 1 ? 'disabled' : ''}"><a class="page-link" href="#" data-page="${current_page - 1}">&laquo;</a></li>`;
             for(let i = 1; i <= total_pages; i++) {
                 if (i === current_page) paginationLinks += `<li class="page-item active"><a class="page-link" href="#" data-page="${i}">${i}</a></li>`;
                 else if (Math.abs(i - current_page) < 2 || i === 1 || i === total_pages) paginationLinks += `<li class="page-item"><a class="page-link" href="#" data-page="${i}">${i}</a></li>`;
                 else if (Math.abs(i - current_page) === 2) paginationLinks += `<li class="page-item disabled"><a class="page-link" href="#">...</a></li>`;
             }
             paginationLinks += `<li class="page-item ${current_page === total_pages ? 'disabled' : ''}"><a class="page-link" href="#" data-page="${current_page + 1}">&raquo;</a></li>`;
        }
        footer.innerHTML = `
            <div class="d-flex align-items-center gap-2">
                <select class="form-select form-select-sm filter-select" id="${tableName}-limit-select" style="width: auto;">
                    <option value="5" ${state.limit == 5 ? 'selected' : ''}>5</option>
                    <option value="10" ${state.limit == 10 ? 'selected' : ''}>10</option>
                </select> <span class="text-muted small">rows</span>
            </div>
            <span class="text-muted small">Page ${current_page} of ${total_pages}</span>
            <nav><ul class="pagination pagination-sm mb-0">${paginationLinks}</ul></nav>`;
        const limitSelect = footer.querySelector(`#${tableName}-limit-select`);
        const pageLinks = footer.querySelectorAll('.page-link');
        limitSelect.addEventListener('change', (e) => { state.limit = parseInt(e.target.value, 10); state.page = 1; fetchTableData(tableName); });
        pageLinks.forEach(link => {
            link.addEventListener('click', (e) => { e.preventDefault(); const newPage = parseInt(e.target.dataset.page, 10); if (newPage && state.page !== newPage) { state.page = newPage; fetchTableData(tableName); } });
        });
    }
    window.tableHeaderGenerators = { category_overview: () => `<tr><th>Category</th><th>Subcategories</th><th>Products</th></tr>`, category_details: () => `<tr><th>Category</th><th>Subcategories List</th></tr>` };
    window.tableRowGenerators = { category_overview: cat => `<tr><td><div class="fw-bold">${cat.name}</div><div class="small text-muted">${cat.description || ''}</div></td><td>${cat.subcategory_count}</td><td>${cat.product_count}</td></tr>`, category_details: cat => `<tr><td><div class="fw-bold">${cat.name}</div></td><td class="small text-muted" style="white-space: normal;">${cat.subcategories || 'None'}</td></tr>` };
    
    // --- FORM & TAG INPUT LOGIC (REWRITTEN) ---
    function setupFormListeners() {
        addCategoryForm.addEventListener('submit', handleAddCategory);
        addSubcategoriesForm.addEventListener('submit', handleAddSubcategories);
    }
    function setupTagInput() {
        // ... (This function is correct and unchanged)
        tagInputContainer.addEventListener('click', () => subcategoryInput.focus());
        subcategoryInput.addEventListener('keydown', e => {
            if (e.key === 'Enter' || e.key === ',') {
                e.preventDefault();
                const tagName = subcategoryInput.value.trim();
                if (tagName) { addTag(tagName); subcategoryInput.value = ''; }
            } else if (e.key === 'Backspace' && subcategoryInput.value === '') {
                removeTag(subcategoryTags.length - 1);
            }
        });
    }
    function addTag(name) { /* Unchanged */ if (!subcategoryTags.includes(name)) { subcategoryTags.push(name); renderTags(); } }
    function removeTag(index) { /* Unchanged */ subcategoryTags.splice(index, 1); renderTags(); }
    function renderTags() { /* Unchanged */ tagInputContainer.querySelectorAll('.tag-input-tag').forEach(tag => tag.remove()); subcategoryTags.slice().reverse().forEach((tag, index) => { const tagEl = document.createElement('div'); tagEl.className = 'tag-input-tag'; tagEl.innerHTML = `<span>${tag}</span><span class="tag-input-remove" data-index="${subcategoryTags.length - 1 - index}">&times;</span>`; tagInputContainer.prepend(tagEl); }); tagInputContainer.querySelectorAll('.tag-input-remove').forEach(btn => { btn.addEventListener('click', e => removeTag(parseInt(e.target.dataset.index))); }); }

    // THIS IS THE PRIMARY FIX: The form handlers are rewritten for inline feedback
    async function handleAddCategory(e) {
        e.preventDefault();
        const feedbackEl = document.getElementById('category-form-feedback');
        
        // 1. Clear previous feedback
        feedbackEl.className = 'form-feedback-box';
        feedbackEl.textContent = '';
        
        const name = document.getElementById('categoryName').value;
        const description = document.getElementById('categoryDescription').value;
        
        try {
            const response = await fetch('/admin/api/add_category', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ name, description })
            });
            const result = await response.json();

            // 2. Display new feedback with animation
            const messageClass = response.ok ? 'alert-success' : 'alert-danger';
            feedbackEl.classList.add(messageClass, 'show');
            feedbackEl.textContent = result.message || result.error;

            if (response.ok) {
                addCategoryForm.reset();
                loadAllData(); // Refresh tables and dropdowns

                // 3. Set timeout to fade out success messages
                setTimeout(() => {
                    feedbackEl.classList.remove('show');
                }, 4000); // Message stays for 4 seconds
            }
        } catch (error) {
            console.error('Error submitting category:', error);
            feedbackEl.className = 'form-feedback-box alert-danger show';
            feedbackEl.textContent = 'A network error occurred. Please try again.';
        }
    }
    
    async function handleAddSubcategories(e) {
        e.preventDefault();
        const feedbackEl = document.getElementById('subcategory-form-feedback');

        // 1. Clear previous feedback
        feedbackEl.className = 'form-feedback-box';
        feedbackEl.textContent = '';

        const categoryId = parentCategorySelect.value;
        if (!categoryId || subcategoryTags.length === 0) {
            feedbackEl.className = 'form-feedback-box alert-danger show';
            feedbackEl.textContent = 'Please select a parent category and add at least one subcategory name.';
            return;
        }

        try {
            const response = await fetch('/admin/api/add_subcategories', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ categoryId, subcategories: subcategoryTags })
            });
            const result = await response.json();

            // 2. Display new feedback with animation
            const messageClass = response.ok ? 'alert-success' : 'alert-danger';
            feedbackEl.classList.add(messageClass, 'show');
            feedbackEl.textContent = result.message || result.error;

            if (response.ok) {
                subcategoryTags = [];
                renderTags();
                subcategoryInput.value = '';
                parentCategorySelect.value = '';
                loadAllData();

                // 3. Set timeout to fade out success messages
                setTimeout(() => {
                    feedbackEl.classList.remove('show');
                }, 4000); // Message stays for 4 seconds
            }
        } catch(error) {
            console.error('Error submitting subcategories:', error);
            feedbackEl.className = 'form-feedback-box alert-danger show';
            feedbackEl.textContent = 'A network error occurred. Please try again.';
        }
    }
});