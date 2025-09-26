document.addEventListener('DOMContentLoaded', function () {
    // --- STATE & SELECTORS ---
    const globalState = { period: 'month' };
    const tableStates = {
        orders: { page: 1, limit: 10, filter: 'all' },
    };
    const globalTimeFilter = document.getElementById('globalTimeFilter');
    const loadingState = document.getElementById('loadingState');
    const statsContainer = document.getElementById('stats-container');

    // --- INITIALIZATION ---
    initializePage();

    function initializePage() {
        globalTimeFilter.addEventListener('change', (e) => {
            globalState.period = e.target.value;
            tableStates.orders.page = 1;
            loadAllData();
        });
        loadAllData();
    }
    
    // --- DATA FETCHING & ANIMATION ---
    async function loadAllData() {
        showLoading(true);
        try {
            await Promise.all([
                loadStats(),
                fetchTableData('orders')
            ]);
        } catch (error) {
            console.error("A critical error occurred during data load:", error);
        } finally {
            showLoading(false);
        }
    }

    // THIS IS THE PRIMARY FIX: This function now updates existing HTML elements
    async function loadStats() {
        try {
            const response = await fetch(`/admin/api/order_stats?period=${globalState.period}`);
            if (!response.ok) throw new Error('Stats API failed');
            const { stats } = await response.json();
            
            // Animate each stat card value by its ID
            animateCountUp(document.getElementById('stat-total-orders'), stats.totalOrders);
            animateCountUp(document.getElementById('stat-delivered-orders'), stats.deliveredOrders);
            animateCountUp(document.getElementById('stat-pending-orders'), stats.pendingOrders);
            animateCountUp(document.getElementById('stat-cancelled-orders'), stats.cancelledOrders);

            // Update sub-counts directly
            document.getElementById('stat-pending-delivery').textContent = stats.pendingForDelivery.toLocaleString();
            document.getElementById('stat-not-processed').textContent = stats.notProcessed.toLocaleString();
            document.getElementById('stat-processed').textContent = stats.processed.toLocaleString();
            document.getElementById('stat-refunds-processed').textContent = stats.refundsProcessed.toLocaleString();

        } catch (e) {
            console.error("Failed to load stats:", e);
            statsContainer.innerHTML = `<p class="text-danger p-3">Could not load stats.</p>`;
        }
    }

    async function fetchTableData(tableName) {
        const state = tableStates[tableName];
        const url = `/admin/api/${tableName}_table?period=${globalState.period}&filter=${state.filter}&page=${state.page}&limit=${state.limit}`;
        const tableCard = document.getElementById(`${tableName}TableCard`);
        const tableBody = tableCard.querySelector('tbody');
        tableCard.style.display = 'block';
        tableBody.innerHTML = `<tr><td colspan="6" class="text-center p-4"><div class="spinner-border spinner-border-sm"></div></td></tr>`;
        try {
            const response = await fetch(url);
            if (!response.ok) throw new Error(`HTTP error! Status: ${response.status}`);
            const result = await response.json();
            if (result.error) throw new Error(result.error);
            renderTable(tableName, result.data, result.pagination);
        } catch (error) {
            console.error(`Error fetching ${tableName}:`, error);
            const colspan = window.tableHeaderGenerators[tableName]().match(/<th/g).length;
            tableBody.innerHTML = `<tr><td colspan="${colspan}" class="text-center p-4 text-danger">Could not load order data.</td></tr>`;
        }
    }

    // --- HELPER FUNCTIONS ---
    
    function showLoading(isLoading) {
        loadingState.style.display = isLoading ? 'flex' : 'none';
        if (isLoading) {
            document.querySelectorAll('#dynamic-content-area .card').forEach(card => card.style.display = 'none');
        }
    }

    function animateCountUp(element, endValue, duration = 1500) {
        if (!element) return; // Failsafe if element doesn't exist
        let startValue = 0;
        let startTime = null;
        const step = (timestamp) => {
            if (!startTime) startTime = timestamp;
            const progress = Math.min((timestamp - startTime) / duration, 1);
            const easedProgress = 1 - Math.pow(1 - progress, 3);
            const currentValue = Math.floor(easedProgress * (endValue - startValue) + startValue);
            element.textContent = currentValue.toLocaleString();
            if (progress < 1) {
                window.requestAnimationFrame(step);
            } else {
                element.textContent = endValue.toLocaleString();
            }
        };
        window.requestAnimationFrame(step);
    }
    
    function renderTable(tableName, data, pagination) {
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
                    <option value="25" ${state.limit == 25 ? 'selected' : ''}>25</option>
                </select> <span class="text-muted small">rows</span>
            </div>
            <span class="text-muted small">Page ${current_page} of ${total_pages}</span>
            <nav><ul class="pagination pagination-sm mb-0">${paginationLinks}</ul></nav>`;
        const limitSelect = footer.querySelector(`#${tableName}-limit-select`);
        const pageLinks = footer.querySelectorAll('.page-link');
        const filterSelect = document.getElementById(`${tableName}Filter`);
        
        limitSelect.addEventListener('change', (e) => { state.limit = parseInt(e.target.value, 10); state.page = 1; fetchTableData(tableName); });
        if(filterSelect) { filterSelect.addEventListener('change', e => { state.filter = e.target.value; state.page = 1; fetchTableData(tableName); }); }
        pageLinks.forEach(link => {
            link.addEventListener('click', (e) => { e.preventDefault(); const newPage = parseInt(e.target.dataset.page, 10); if (newPage && state.page !== newPage) { state.page = newPage; fetchTableData(tableName); } });
        });
    }

    window.tableHeaderGenerators = { orders: () => `<tr><th>Order ID</th><th>Buyer</th><th>Seller</th><th>Amount</th><th>Status</th><th>Date</th></tr>` };
    window.tableRowGenerators = {
        orders: order => {
            const statusMap = { 'pending': { class: 'bg-warning text-dark', text: 'Pending' }, 'processed': { class: 'bg-info text-dark', text: 'Processed' }, 'shipped': { class: 'bg-primary text-white', text: 'Shipped' }, 'delivered': { class: 'bg-success text-white', text: 'Delivered' }, 'cancelled': { class: 'bg-danger text-white', text: 'Cancelled' } };
            const statusInfo = statusMap[order.status] || { class: 'bg-secondary text-white', text: order.status };
            return `<tr><td><div class="fw-bold">#${order.order_id}</div></td><td>${order.buyer_name || 'N/A'}</td><td>${order.seller_name || 'N/A'}</td><td><div class="fw-bold">₹${order.total_amount.toFixed(2)}</div></td><td><span class="status-badge ${statusInfo.class}">${statusInfo.text}</span></td><td class="text-muted small">${order.order_date}</td></tr>`;
        }
    };
});