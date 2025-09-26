document.addEventListener('DOMContentLoaded', function () {
    // --- STATE MANAGEMENT ---
    const globalState = { period: 'month' };
    const tableStates = {
        users: { page: 1, limit: 10, filter: 'all', totalPages: 1 },
        approvals: { page: 1, limit: 5, filter: 'pending', totalPages: 1 },
        reactivations: { page: 1, limit: 5, filter: 'all', totalPages: 1 },
    };

    // --- DOM ELEMENT SELECTORS ---
    const globalTimeFilter = document.getElementById('globalTimeFilter');
    const loadingState = document.getElementById('loadingState');
    const statsContainer = document.getElementById('stats-container');

    // --- MODAL INSTANCES ---
    const reasonModal = new bootstrap.Modal(document.getElementById('reasonModal'));
    const confirmModal = new bootstrap.Modal(document.getElementById('confirmModal'));
    let currentAction = null;

    // --- INITIALIZATION ---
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
        // --- Table-specific filter event listeners ---
        document.getElementById('usersFilter').addEventListener('change', e => { tableStates.users.filter = e.target.value; tableStates.users.page = 1; fetchTableData('users'); });
        document.getElementById('approvalsFilter').addEventListener('change', e => { tableStates.approvals.filter = e.target.value; tableStates.approvals.page = 1; fetchTableData('approvals'); });
        document.getElementById('reactivationsFilter').addEventListener('change', e => { tableStates.reactivations.filter = e.target.value; tableStates.reactivations.page = 1; fetchTableData('reactivations'); });
    }

    async function loadAllData() {
        showLoading(true);
        await loadStats();
        await Promise.all([ fetchTableData('users'), fetchTableData('approvals'), fetchTableData('reactivations') ]);
        showLoading(false);
    }

    async function loadStats() {
        try {
            const response = await fetch(`/admin/api/user_management_stats?period=${globalState.period}`);
            const data = await response.json();
            renderStats(data.stats);
        } catch (e) { console.error("Failed to load stats:", e); statsContainer.innerHTML = '<p class="text-danger">Could not load stats.</p>'; }
    }

    async function fetchTableData(tableName) {
        const state = tableStates[tableName];
        const url = `/admin/api/${tableName}_table?period=${globalState.period}&filter=${state.filter}&page=${state.page}&limit=${state.limit}`;
        const tableBody = document.querySelector(`#${tableName}TableCard tbody`);
        
        // Show loading spinner
        if (tableBody) {
             document.getElementById(`${tableName}TableCard`).style.display = 'block';
             tableBody.innerHTML = `<tr><td colspan="5" class="text-center p-4"><div class="spinner-border spinner-border-sm"></div></td></tr>`;
        }

        try {
            const response = await fetch(url);
            if (!response.ok) throw new Error(await response.text());
            const result = await response.json();
            
            state.totalPages = result.pagination.total_pages;
            renderTable(tableName, result.data, result.pagination);
        } catch (error) {
            console.error(`Error fetching ${tableName}:`, error);
            if (tableBody) {
                tableBody.innerHTML = `<tr><td colspan="5" class="text-center p-4 text-danger">Error loading data.</td></tr>`;
            }
        }
    }

    function showLoading(isLoading) { loadingState.style.display = isLoading ? 'flex' : 'none'; }

    function renderStats(stats) {
        statsContainer.innerHTML = `
        <div class="stat-card card-lg gradient-users" data-target-table="#usersTableCard"><div class="card-body d-flex align-items-center gap-3"><div class="stat-icon icon-3d users"><i class="bi bi-people-fill"></i></div><div class="flex-grow-1"><div class="small text-muted">Sellers (Approved)</div><div class="stat-value">${stats.totalSellers}</div><div class="small text-muted mt-1">Active: <span>${stats.activeSellers}</span></div></div></div></div>
        <div class="stat-card card-lg gradient-users" data-target-table="#usersTableCard"><div class="card-body d-flex align-items-center gap-3"><div class="stat-icon icon-3d users"><i class="bi bi-person-check-fill"></i></div><div class="flex-grow-1"><div class="small text-muted">Buyers</div><div class="stat-value">${stats.totalBuyers}</div><div class="small text-muted mt-1">Active: <span>${stats.activeBuyers}</span></div></div></div></div>
        <div class="stat-card card-lg gradient-approvals" data-target-table="#approvalsTableCard"><div class="card-body d-flex align-items-center gap-3"><div class="stat-icon icon-3d approvals"><i class="bi bi-person-plus"></i></div><div class="flex-grow-1"><div class="small text-muted">Approval Requests</div><div class="stat-value">${stats.approvalRequests}</div><div class="small text-muted mt-1">Rejected: <span>${stats.rejectedApprovals}</span></div></div></div></div>
        <div class="stat-card card-lg gradient-orders" data-target-table="#reactivationsTableCard"><div class="card-body d-flex align-items-center gap-3"><div class="stat-icon icon-3d orders"><i class="bi bi-arrow-counterclockwise"></i></div><div class="flex-grow-1"><div class="small text-muted">Activation Requests</div><div class="stat-value">${stats.activationRequests}</div><div class="small text-muted mt-1">Sellers: <span>${stats.sellerActivation}</span> | Buyers: <span>${stats.buyerActivation}</span></div></div></div></div>
        `;
        statsContainer.querySelectorAll('.stat-card').forEach(card => {
            card.addEventListener('click', () => {
                const targetId = card.getAttribute('data-target-table');
                const targetTable = document.querySelector(targetId);
                if (targetTable) {
                    targetTable.scrollIntoView({ behavior: 'smooth', block: 'center' });
                    targetTable.classList.add('table-highlight');
                    setTimeout(() => targetTable.classList.remove('table-highlight'), 1500);
                }
            });
        });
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
            tbody.innerHTML = `<tr><td colspan="${colspan}" class="text-center text-muted p-4">No data found matching your criteria.</td></tr>`;
        } else {
            data.forEach(item => tbody.insertAdjacentHTML('beforeend', window.tableRowGenerators[tableName](item)));
        }
        renderPaginationControls(tableName, pagination, footer);
    }

    function renderPaginationControls(tableName, pagination, footer) {
        const { current_page, total_pages, total_records } = pagination;
        const state = tableStates[tableName];
        
        let paginationHtml = '';
        if (total_pages > 1) {
            paginationHtml += `<li class="page-item ${current_page === 1 ? 'disabled' : ''}"><a class="page-link" href="#" data-page="${current_page - 1}">&laquo;</a></li>`;
            for(let i = 1; i <= total_pages; i++) {
                if (i === current_page) {
                    paginationHtml += `<li class="page-item active"><a class="page-link" href="#" data-page="${i}">${i}</a></li>`;
                } else if (Math.abs(i - current_page) < 2 || i === 1 || i === total_pages) {
                    paginationHtml += `<li class="page-item"><a class="page-link" href="#" data-page="${i}">${i}</a></li>`;
                } else if (Math.abs(i - current_page) === 2) {
                    paginationHtml += `<li class="page-item disabled"><a class="page-link" href="#">...</a></li>`;
                }
            }
            paginationHtml += `<li class="page-item ${current_page === total_pages ? 'disabled' : ''}"><a class="page-link" href="#" data-page="${current_page + 1}">&raquo;</a></li>`;
        }

        const paginationControlsHtml = `
            <div class="d-flex align-items-center gap-2">
                <select class="form-select form-select-sm filter-select" id="${tableName}-limit-select" style="width: auto;">
                    <option value="5" ${state.limit == 5 ? 'selected' : ''}>5</option>
                    <option value="10" ${state.limit == 10 ? 'selected' : ''}>10</option>
                    <option value="25" ${state.limit == 25 ? 'selected' : ''}>25</option>
                </select>
                <span class="text-muted small">rows per page</span>
            </div>
            <span class="text-muted small">Page ${current_page} of ${total_pages} (${total_records} records)</span>
            <nav><ul class="pagination pagination-sm mb-0">${paginationHtml}</ul></nav>
        `;
        footer.innerHTML = paginationControlsHtml;

        document.getElementById(`${tableName}Filter`).addEventListener('change', e => { state.filter = e.target.value; state.page = 1; fetchTableData(tableName); });
        footer.querySelector(`#${tableName}-limit-select`).addEventListener('change', e => { state.limit = parseInt(e.target.value, 10); state.page = 1; fetchTableData(tableName); });
        footer.querySelectorAll('.page-link').forEach(link => {
            link.addEventListener('click', e => {
                e.preventDefault();
                const newPage = parseInt(e.target.dataset.page, 10);
                if (newPage && state.page !== newPage) { state.page = newPage; fetchTableData(tableName); }
            });
        });
    }

    // --- HELPER FUNCTION TO SAFELY ESCAPE STRINGS FOR HTML ATTRIBUTES ---
    function escapeJs(str) {
        if (str === null || str === undefined) return '';
        return JSON.stringify(str).slice(1, -1);
    }

    // --- TABLE GENERATOR FUNCTIONS ---
    window.tableHeaderGenerators = {
        users: () => `<tr><th>User Info</th><th>Role</th><th>Joined</th><th>Status</th><th class="text-center">Actions</th></tr>`,
        approvals: () => `<tr><th>Seller Info</th><th>Request Date</th><th class="text-center">Actions</th></tr>`,
        reactivations: () => `<tr><th>User Info</th><th>Role</th><th>Request Date</th><th class="text-center">Action</th></tr>`
    };

    window.tableRowGenerators = {
        users: user => {
        const avatarUrl = user.profile_image ? `/static/images/profile_pics/${user.profile_image}` : '/static/images/default-avatar.jpg';
        const roleBadgeClass = user.role === 'seller' ? 'bg-primary' : 'bg-secondary';
        const isChecked = user.is_active === 1;
        const toggle = `<label class="toggle-switch"><input type="checkbox" ${isChecked ? 'checked' : ''} onchange="handleStatusChange(this, ${user.id}, '${escapeJs(user.name)}', ${isChecked})"><span class="slider"></span></label>`;
        
        let reasonRowHtml = '';
        if (user.deactivation_reason) {
            reasonRowHtml = `<tr class="reason-row bg-light"><td colspan="5" class="py-2 px-4 small"><i class="bi bi-info-circle-fill me-2 text-warning"></i><span class="text-muted">Reason: ${user.deactivation_reason}</span></td></tr>`;
        }

        const mainRowHtml = `<tr id="user-row-${user.id}">
            <td>
                <div class="d-flex align-items-center">
                    <img src="${avatarUrl}" class="user-avatar me-3">
                    <div>
                        <div class="fw-bold">${user.name}</div>
                        <div class="text-muted small">${user.email}</div>
                    </div>
                </div>
            </td>
            <td><span class="badge ${roleBadgeClass}">${user.role.charAt(0).toUpperCase() + user.role.slice(1)}</span></td>
            <td>${user.joined}</td>
            <td>${toggle}</td>
            <td class="text-center">
                <button class="action-btn btn-delete" title="Delete User" onclick="handleDelete(${user.id}, '${escapeJs(user.name)}')">
                    <i class="bi bi-trash"></i>
                </button>
            </td>
        </tr>`;
        
        // Combine the main row and the reason row
        return mainRowHtml + reasonRowHtml;
    },
        approvals: req => {
            const avatarUrl = req.profile_image ? `/static/images/profile_pics/${req.profile_image}` : '/static/images/default-avatar.jpg';
            const actions = `<button class="action-btn btn-approve" title="Approve" onclick="handleApprove(${req.id}, '${escapeJs(req.name)}')"><i class="bi bi-check-circle-fill"></i></button><button class="action-btn btn-reject" title="Reject" onclick="handleReject(${req.id}, '${escapeJs(req.name)}')"><i class="bi bi-x-circle-fill"></i></button>`;
            let row = `<tr id="approval-row-${req.id}"><td><div class="d-flex align-items-center"><img src="${avatarUrl}" class="user-avatar me-3"><div><div class="fw-bold">${req.name}</div><div class="text-muted small">${req.email}</div></div></div></td><td>${req.requestDate}</td><td class="text-center">${actions}</td></tr>`;
            if (req.rejection_reason) { row += `<tr class="reason-row bg-light"><td colspan="3" class="py-2 px-4 small"><i class="bi bi-info-circle-fill me-2 text-warning"></i><span class="text-muted">Reason: ${req.rejection_reason}</span></td></tr>`; }
            return row;
        },
        reactivations: req => {
            const avatarUrl = req.profile_image ? `/static/images/profile_pics/${req.profile_image}` : '/static/images/default-avatar.jpg';
            const roleBadgeClass = req.role === 'seller' ? 'bg-primary' : 'bg-secondary';
            return `<tr><td><div class="d-flex align-items-center"><img src="${avatarUrl}" class="user-avatar me-3"><div><div class="fw-bold">${req.name}</div><div class="text-muted small">${req.email}</div></div></div></td><td><span class="badge ${roleBadgeClass}">${req.role.charAt(0).toUpperCase() + req.role.slice(1)}</span></td><td>${req.requestDate}</td><td class="text-center"><button class="btn btn-sm btn-raised btn-gradient-action" onclick="handleApproveReactivation(${req.id}, '${escapeJs(req.name)}')">Approve Reactivation</button></td></tr>`;
        }
    };
    
    // --- API ACTION HANDLERS ---
    async function performApiAction(endpoint, body, successCallback) {
        try {
            const response = await fetch(endpoint, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
            const result = await response.json();
            if (!response.ok) {
                // If API call fails, show an alert and re-fetch data to restore UI state
                alert(`Error: ${result.error || 'Action failed'}`);
                await loadAllData();
                throw new Error(result.error);
            }
            if (successCallback) successCallback(result);
            // Load all data after a successful action
            loadAllData();
        } catch (error) { 
            console.error('API Action Error:', error); 
        }
    }
    
    // The core deactivation/activation logic
    window.handleStatusChange = (checkbox, userId, userName, isCurrentlyActive) => {
        const action = isCurrentlyActive ? 'deactivate' : 'activate';
        
        if (action === 'deactivate') {
            // DEACTIVATION: 2-step process (Confirmation -> Reason)
            openConfirmModal(
                'Confirm Deactivation', 
                `Are you sure you want to deactivate the account for <strong>${userName}</strong>?`,
                () => {
                    // On confirm, open the reason modal
                    openReasonModal(
                        'Deactivate Account',
                        'deactivating',
                        userName,
                        (reason) => {
                            // On submitting reason, perform the API call
                            performApiAction('/admin/api/update_user_status', { userId, status: 'inactive', reason }, (result) => {
                                console.log(result.message); // Log success message
                            });
                        }
                    );
                }
            );
        } else {
            // ACTIVATION: 1-step process
            openConfirmModal(
                'Activate Account', 
                `Are you sure you want to activate the account for <strong>${userName}</strong>?`,
                () => {
                    performApiAction('/admin/api/update_user_status', { userId, status: 'active', reason: null }, (result) => {
                        console.log(result.message); // Log success message
                    });
                }
            );
        }
    };
    
    window.handleDelete = (userId, userName) => openConfirmModal('Delete User', `Are you sure you want to permanently delete the account for <strong>${userName}</strong>? This cannot be undone.`, () => performApiAction('/admin/api/delete_user', { userId }, () => { loadAllData(); }));
    window.handleApprove = (approvalId, userName) => openConfirmModal('Approve Request', `Are you sure you want to approve the seller account for <strong>${userName}</strong>?`, () => performApiAction('/admin/api/process_approval', { approvalId, action: 'approved' }, () => { loadAllData(); }));
    window.handleReject = (approvalId, userName) => openReasonModal('Reject Request', 'rejecting', userName, (reason) => performApiAction('/admin/api/process_approval', { approvalId, action: 'rejected', reason }, () => { loadAllData(); }));
    
    window.handleApproveReactivation = (userId, userName) => {
        openConfirmModal('Approve Reactivation', `Are you sure you want to approve the reactivation request for <strong>${userName}</strong>?`, () => {
            performApiAction('/admin/api/update_user_status', { userId, status: 'active', reason: null }, (result) => {
                console.log(result.message); // Log success message
            });
        });
    };
    
    function openConfirmModal(title, body, onConfirm) { document.getElementById('confirmModalLabel').textContent = title; document.getElementById('confirmModalBody').innerHTML = body; currentAction = onConfirm; confirmModal.show(); }
    function openReasonModal(title, actionText, userName, onConfirm) { document.getElementById('reasonModalLabel').textContent = title; document.getElementById('reason-action-text').textContent = actionText; document.getElementById('reason-user-name').textContent = userName; document.getElementById('reasonInput').value = ''; document.getElementById('reasonForm').classList.remove('was-validated'); currentAction = onConfirm; reasonModal.show(); }
});