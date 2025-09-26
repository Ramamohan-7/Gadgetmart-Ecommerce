// product-management.js
document.addEventListener('DOMContentLoaded', function () {
    // --- STATE MANAGEMENT ---
    const globalState = { period: 'month' };
    const tableStates = {
        products: { page: 1, limit: 10, filter: 'all' },
        product_approvals: { page: 1, limit: 5, filter: 'pending' },
        product_reactivations: { page: 1, limit: 5, filter: 'all' },
    };

    // --- DOM & MODAL SELECTORS ---
    const globalTimeFilter = document.getElementById('globalTimeFilter');
    const loadingState = document.getElementById('loadingState');
    const statsContainer = document.getElementById('stats-container');
    const reasonModal = new bootstrap.Modal(document.getElementById('reasonModal'));
    const confirmModal = new bootstrap.Modal(document.getElementById('confirmModal'));
    const productDetailModal = new bootstrap.Modal(document.getElementById('productDetailModal'));
    let currentAction = null;

    // --- INITIALIZATION & EVENT LISTENERS ---
    initializePage();

    function initializePage() {
        setupEventListeners();
        loadAllData();
    }

    function setupEventListeners() {
        globalTimeFilter.addEventListener('change', (e) => {
            globalState.period = e.target.value;
            Object.values(tableStates).forEach(state => state.page = 1);
            loadAllData();
        });
        document.getElementById('confirmActionBtn').addEventListener('click', () => { if (typeof currentAction === 'function') currentAction(); confirmModal.hide(); });
        document.getElementById('confirmReasonSubmit').addEventListener('click', () => {
            const form = document.getElementById('reasonForm');
            if (!form.checkValidity()) { form.classList.add('was-validated'); return; }
            if (typeof currentAction === 'function') currentAction(document.getElementById('reasonInput').value);
            reasonModal.hide();
        });
        document.getElementById('productsFilter').addEventListener('change', e => { tableStates.products.filter = e.target.value; tableStates.products.page = 1; fetchTableData('products'); });
        document.getElementById('product_approvalsFilter').addEventListener('change', e => { tableStates.product_approvals.filter = e.target.value; tableStates.product_approvals.page = 1; fetchTableData('product_approvals'); });
    }

    async function loadAllData() {
        showLoading(true);
        try {
            await loadStats();
            await Promise.all([fetchTableData('products'), fetchTableData('product_approvals'), fetchTableData('product_reactivations')]);
        } catch (error) {
            console.error("A critical error occurred during data load:", error);
        } finally {
            showLoading(false);
        }
    }

    async function fetchTableData(tableName) {
        const state = tableStates[tableName];
        const url = `/admin/api/${tableName}_table?period=${globalState.period}&filter=${state.filter}&page=${state.page}&limit=${state.limit}`;
        document.getElementById(`${tableName}TableCard`).style.display = 'block';
        const tableBody = document.querySelector(`#${tableName}TableCard tbody`);
        tableBody.innerHTML = `<tr><td colspan="6" class="text-center p-4"><div class="spinner-border spinner-border-sm"></div></td></tr>`;
        try {
            const response = await fetch(url);
            if (!response.ok) { throw new Error(`HTTP error! Status: ${response.status}`); }
            const result = await response.json();
            if (result.error) { throw new Error(result.error); }
            renderTable(tableName, result.data, result.pagination);
        } catch (error) {
            console.error(`Error fetching ${tableName}:`, error);
            const colspan = window.tableHeaderGenerators[tableName]().match(/<th/g).length;
            tableBody.innerHTML = `<tr><td colspan="${colspan}" class="text-center p-4 text-danger">Could not load data. Check server logs.</td></tr>`;
        }
    }

    // --- ALL HELPER FUNCTIONS, FULLY DEFINED ---

    async function loadStats() {
        try {
            const response = await fetch(`/admin/api/product_management_stats?period=${globalState.period}`);
            if (!response.ok) throw new Error(`HTTP error! status: ${response.status}`);
            const data = await response.json();
            renderStats(data.stats);
        } catch (e) {
            console.error("Failed to load stats:", e);
            statsContainer.innerHTML = '<p class="text-danger small p-3">Could not load stats.</p>';
        }
    }

    function showLoading(isLoading) {
        loadingState.style.display = isLoading ? 'flex' : 'none';
    }

    function renderStats(stats) {
        statsContainer.innerHTML = `
            <div class="stat-card card-lg gradient-orders" data-target-table="#productsTableCard"><div class="card-body d-flex align-items-center gap-3"><div class="stat-icon icon-3d orders"><i class="bi bi-box-seam"></i></div><div class="flex-grow-1"><div class="small text-muted">Total Products</div><div class="stat-value">${stats.totalProducts}</div><div class="small text-muted mt-1">Subcategories: <span>${stats.totalSubcategories}</span></div></div></div></div>
            <div class="stat-card card-lg gradient-approvals" data-target-table="#product_approvalsTableCard"><div class="card-body d-flex align-items-center gap-3"><div class="stat-icon icon-3d approvals"><i class="bi bi-check2-circle"></i></div><div class="flex-grow-1"><div class="small text-muted">Approval Requests</div><div class="stat-value">${stats.approvalRequests}</div><div class="small text-muted mt-1">Approved: <span>${stats.approvedRequests}</span> | Rejected: <span>${stats.rejectedRequests}</span></div></div></div></div>
            <div class="stat-card card-lg gradient-users" data-target-table="#product_reactivationsTableCard"><div class="card-body d-flex align-items-center gap-3"><div class="stat-icon icon-3d users"><i class="bi bi-arrow-counterclockwise"></i></div><div class="flex-grow-1"><div class="small text-muted">Reactivation Requests</div><div class="stat-value">${stats.reactivationRequests}</div></div></div></div>
        `;
        statsContainer.querySelectorAll('.stat-card').forEach(card => card.addEventListener('click', () => {
            const targetTable = document.querySelector(card.dataset.targetTable);
            if (targetTable) {
                targetTable.scrollIntoView({ behavior: 'smooth', block: 'center' });
                targetTable.classList.add('table-highlight');
                setTimeout(() => targetTable.classList.remove('table-highlight'), 1500);
            }
        }));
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

        const tableBody = document.querySelector(`#${tableName}TableCard tbody`);
        tableBody.addEventListener('click', (event) => {
            const row = event.target.closest('tr');
            if (row && row.dataset.productId) {
                handleProductClick(row.dataset.productId, tableName);
            }
        });
    }

    function renderPaginationControls(tableName, pagination, footer) {
        const { current_page, total_pages, total_records } = pagination;
        const state = tableStates[tableName];

        let paginationLinks = '';
        if (total_pages > 1) {
            paginationLinks += `<li class="page-item ${current_page === 1 ? 'disabled' : ''}"><a class="page-link" href="#" data-page="${current_page - 1}">&laquo;</a></li>`;
            for (let i = 1; i <= total_pages; i++) {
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
                </select>
                <span class="text-muted small">rows per page</span>
            </div>
            <span class="text-muted small">Page ${current_page} of ${total_pages} (${total_records} records)</span>
            <nav><ul class="pagination pagination-sm mb-0">${paginationLinks}</ul></nav>
        `;

        const limitSelect = footer.querySelector(`#${tableName}-limit-select`);
        const pageLinks = footer.querySelectorAll('.page-link');
        const filterSelect = document.getElementById(`${tableName}Filter`);

        if (limitSelect) {
            limitSelect.addEventListener('change', (e) => {
                tableStates[tableName].limit = parseInt(e.target.value, 10);
                tableStates[tableName].page = 1;
                fetchTableData(tableName);
            });
        }
        if (filterSelect) {
            filterSelect.addEventListener('change', e => {
                tableStates[tableName].filter = e.target.value;
                tableStates[tableName].page = 1;
                fetchTableData(tableName);
            });
        }
        pageLinks.forEach(link => {
            link.addEventListener('click', (e) => {
                e.preventDefault();
                const newPage = parseInt(e.target.dataset.page, 10);
                if (newPage && tableStates[tableName].page !== newPage) {
                    tableStates[tableName].page = newPage;
                    fetchTableData(tableName);
                }
            });
        });
    }

    // --- TABLE GENERATORS ---
    window.tableHeaderGenerators = {
        products: () => `<tr><th>Product Name</th><th>Seller</th><th>Price</th><th>Stock</th><th>Status</th><th class="text-center">Actions</th></tr>`,
        product_approvals: () => `<tr><th>Product Name</th><th>Seller</th><th>Request Date</th><th class="text-center">Actions</th></tr>`,
        product_reactivations: () => `<tr><th>Product Name</th><th>Seller</th><th>Request Date</th><th class="text-center">Action</th></tr>`
    };

    // Corrected image path
    const getProductImageUrl = (image_url) => image_url ? `/static/images/product_images/${image_url}` : '/static/images/placeholder.png';

    window.tableRowGenerators = {
        products: p => {
            const status = p.is_active ? 'active' : 'inactive';
            const toggle = `<label class="toggle-switch" onclick="event.stopPropagation();"><input type="checkbox" ${p.is_active ? 'checked' : ''} onchange="handleProductStatusChange(this, ${p.id}, '${p.name}', '${status}')"><span class="slider"></span></label>`;
            const priceDisplay = Number.isFinite(Number(p.price)) ? `₹${Number(p.price).toFixed(2)}` : '—';
            const imageUrl = getProductImageUrl(p.image_url);

            let row = `<tr data-product-id="${p.id}" style="cursor: pointer;">
                <td>
                    <div class="d-flex align-items-center">
                        <img src="${imageUrl}" class="product-avatar me-3" alt="Product Image">
                        <div class="fw-bold">${p.name}</div>
                    </div>
                </td>
                <td>${p.seller_name}</td>
                <td>${priceDisplay}</td>
                <td>${p.stock}</td>
                <td>${toggle}</td>
                <td class="text-center" onclick="event.stopPropagation();">
                    <button class="action-btn btn-delete" onclick="handleDeleteProduct(${p.id}, '${p.name}')">
                        <i class="bi bi-trash"></i>
                    </button>
                </td>
            </tr>`;
            if (!p.is_active && p.deactivation_reason) {
                row += `<tr class="reason-row bg-light"><td colspan="6" class="py-2 px-4 small"><i class="bi bi-info-circle-fill me-2 text-warning"></i><span>${p.deactivation_reason}</span></td></tr>`;
            }
            return row;
        },
        product_approvals: req => {
            const actions = `<button class="action-btn btn-approve" onclick="event.stopPropagation();handleApproveProduct(${req.id}, '${req.name}')"><i class="bi bi-check-circle-fill"></i></button><button class="action-btn btn-reject" onclick="event.stopPropagation();handleRejectProduct(${req.id}, '${req.name}')"><i class="bi bi-x-circle-fill"></i></button>`;
            const imageUrl = getProductImageUrl(req.image_url);

            let row = `<tr data-product-id="${req.id}" style="cursor: pointer;">
                <td>
                    <div class="d-flex align-items-center">
                        <img src="${imageUrl}" class="product-avatar me-3" alt="Product Image">
                        <div class="fw-bold">${req.name}</div>
                    </div>
                </td>
                <td>${req.seller_name}</td>
                <td>${req.requestDate}</td>
                <td class="text-center" onclick="event.stopPropagation();">${actions}</td>
            </tr>`;
            if (req.rejection_reason) {
                row += `<tr class="reason-row bg-light"><td colspan="4" class="py-2 px-4 small"><i class="bi bi-info-circle-fill me-2 text-warning"></i><span>${req.rejection_reason}</span></td></tr>`;
            }
            return row;
        },
        product_reactivations: req => {
            const imageUrl = getProductImageUrl(req.image_url);

            return `<tr data-product-id="${req.id}" style="cursor: pointer;">
                <td>
                    <div class="d-flex align-items-center">
                        <img src="${imageUrl}" class="product-avatar me-3" alt="Product Image">
                        <div class="fw-bold">${req.name}</div>
                    </div>
                </td>
                <td>${req.seller_name}</td>
                <td>${req.requestDate}</td>
                <td class="text-center" onclick="event.stopPropagation();"><button class="btn btn-sm btn-raised btn-gradient-action" onclick="handleProductStatusChange(null, ${req.id}, '${req.name}', 'inactive')">Approve Reactivation</button></td>
            </tr>`;
        }
    };

    // **FIXED:** getActionButtons is now a global function
    window.getActionButtons = function (product, tableName) {
        let buttons = '';
        const name = `'${product.name.replace(/'/g, "\\'")}'`; // Safely escape single quotes for JS
        const id = product.product_id;

        if (tableName === 'products') {
            buttons += `<button type="button" class="btn btn-raised btn-danger" onclick="window.handleDeleteProduct(${id}, ${name})">Delete</button>`;
            buttons += product.is_active ?
                `<button type="button" class="btn btn-raised btn-warning" onclick="window.handleProductStatusChange(null, ${id}, ${name}, 'active')">Deactivate</button>` :
                `<button type="button" class="btn btn-raised btn-success" onclick="window.handleProductStatusChange(null, ${id}, ${name}, 'inactive')">Activate</button>`;
        } else if (tableName === 'product_approvals') {
            buttons += `<button type="button" class="btn btn-raised btn-success" onclick="window.handleApproveProduct(${id}, ${name})">Approve</button>`;
            buttons += `<button type="button" class="btn btn-raised btn-warning" onclick="window.handleRejectProduct(${id}, ${name})">Reject</button>`;
        } else if (tableName === 'product_reactivations') {
            buttons += `<button type="button" class="btn btn-raised btn-success" onclick="window.handleProductStatusChange(null, ${id}, ${name}, 'inactive')">Approve Reactivation</button>`;
        }

        buttons += `<button type="button" class="btn btn-raised" data-bs-dismiss="modal">Close</button>`;

        return buttons;
    }

    // Function to open the product detail modal
    function openProductDetailModal(product, tableName) {
        const carouselInner = document.getElementById('product-images-carousel-inner');
        const modalFooter = document.getElementById('product-modal-footer');

        // Clear previous data
        carouselInner.innerHTML = '';
        modalFooter.innerHTML = '';
        document.getElementById('product-name').textContent = product.name;
        document.getElementById('product-status').textContent = `Status: ${product.approval_status}`;
        document.getElementById('product-price').textContent = `₹${product.price.toFixed(2)}`;
        document.getElementById('product-description').textContent = product.description;
        document.getElementById('product-stock').textContent = product.stock_quantity;
        document.getElementById('seller-name').textContent = product.seller_name;
        document.getElementById('product-category').textContent = product.category_name;
        document.getElementById('product-subcategory').textContent = product.subcategory_name;

        document.getElementById('rejection-reason-container').style.display = product.rejection_reason ? 'block' : 'none';
        document.getElementById('rejection-reason').textContent = product.rejection_reason || '';
        document.getElementById('deactivation-reason-container').style.display = product.deactivation_reason ? 'block' : 'none';
        document.getElementById('deactivation-reason').textContent = product.deactivation_reason || '';

        // Populate carousel images
        if (product.images && product.images.length > 0) {
            product.images.forEach((img, index) => {
                const div = document.createElement('div');
                div.className = `carousel-item ${index === 0 ? 'active' : ''}`;
                // **FIX:** Corrected image path
                const imageUrl = `/static/images/products/${img.image_url}`;
                div.innerHTML = `<img src="${imageUrl}" class="d-block w-100" alt="Product image">`;
                carouselInner.appendChild(div);
            });
        } else {
            carouselInner.innerHTML = `<div class="carousel-item active"><img src="/static/images/placeholder.png" class="d-block w-100" alt="No image available"></div>`;
        }

        modalFooter.innerHTML = window.getActionButtons(product, tableName);

        productDetailModal.show();
    }

    // Function to handle the click event on a table row
    async function handleProductClick(productId, tableName) {
        showLoading(true);
        try {
            const response = await fetch(`/admin/api/product/${productId}`);
            if (!response.ok) throw new Error('Failed to fetch product details.');
            const product = await response.json();

            if (product.error) {
                throw new Error(product.error);
            }

            openProductDetailModal(product, tableName);
        } catch (e) {
            console.error("Error loading product details:", e);
            alert("Failed to load product details.");
        } finally {
            showLoading(false);
        }
    }

    window.handleProductClick = handleProductClick;
    window.handleProductStatusChange = (checkbox, productId, name, currentStatus) => {
        // FIX: Close the main modal before opening the reason modal
        productDetailModal.hide();

        const action = currentStatus === 'active' ? 'deactivate' : 'activate';
        const callback = () => { loadAllData(); };

        if (action === 'deactivate') {
            openReasonModal('Deactivate Product', 'deactivating', name, (reason) => {
                performApiAction('/admin/api/update_product_status', { productId, status: 'inactive', reason }, callback);
            });
        } else {
            openConfirmModal('Activate Product', `Are you sure you want to activate the product <strong>${name}</strong>?`, () => {
                performApiAction('/admin/api/update_product_status', { productId, status: 'active', reason: null }, callback);
            });
        }
    };

    window.handleDeleteProduct = (productId, name) => {
        productDetailModal.hide(); // Hide the product detail modal
        openConfirmModal('Delete Product', `Are you sure you want to permanently delete <strong>${name}</strong>?`, () => {
            performApiAction('/admin/api/delete_product', { productId }, () => { loadAllData(); });
        });
    };

    window.handleApproveProduct = (productId, name) => {
        productDetailModal.hide(); // Hide the product detail modal
        openConfirmModal('Approve Product', `Are you sure you want to approve <strong>${name}</strong>?`, () => {
            performApiAction('/admin/api/process_product_approval', { productId, action: 'approved' }, () => { loadAllData(); });
        });
    };

    window.handleRejectProduct = (productId, name) => {
        productDetailModal.hide(); // Hide the product detail modal
        openReasonModal('Reject Product', 'rejecting', name, (reason) => {
            performApiAction('/admin/api/process_product_approval', { productId, action: 'rejected', reason }, () => { loadAllData(); });
        });
    };

    async function performApiAction(endpoint, body, successCallback) {
        try {
            const response = await fetch(endpoint, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
            if (!response.ok) throw new Error('Action failed');
            await response.json();
            if (successCallback) successCallback();
        } catch (error) { console.error('API Action Error:', error); }
    }

    function openConfirmModal(title, body, onConfirm) {
        document.getElementById('confirmModalLabel').textContent = title;
        document.getElementById('confirmModalBody').innerHTML = body;
        currentAction = onConfirm;
        confirmModal.show();
    }

    function openReasonModal(title, actionText, itemName, onConfirm) {
        document.getElementById('reasonModalLabel').textContent = title;
        document.getElementById('reason-action-text').textContent = actionText;
        document.getElementById('reason-item-name').textContent = itemName;
        document.getElementById('reasonInput').value = '';
        document.getElementById('reasonForm').classList.remove('was-validated');
        currentAction = onConfirm;
        reasonModal.show();
    }
});