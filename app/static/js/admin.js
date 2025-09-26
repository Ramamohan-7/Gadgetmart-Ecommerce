// admin.js
document.addEventListener('DOMContentLoaded', function () {
    const body = document.body;
    const sidebar = document.getElementById('adminSidebar');
    const sidebarToggle = document.getElementById('sidebarToggle');
    const sidebarCollapseBtn = document.getElementById('sidebarCollapse');
    const content = document.getElementById('adminContent') || document.querySelector('#adminContent');
    const globalFilter = document.getElementById('globalFilter');

    // Helper functions
    const isMobile = () => window.innerWidth < 992;
    const trimSlash = (s) => (s || '').replace(/\/+$/, '');

    // Function to mark active nav links
    function markActiveNavLinks() {
        try {
            const links = Array.from(document.querySelectorAll('.sidebar-nav .nav-link'));
            if (!links.length) return;
            const cur = trimSlash(location.pathname || '');
            let bestMatch = null;
            let bestLen = -1;
            links.forEach(link => {
                const href = link.getAttribute('href') || '';
                if (!href || href === '#' || href.startsWith('javascript:')) return;
                const a = document.createElement('a');
                a.href = href;
                const path = trimSlash(a.pathname || '');
                if (cur === path && path.length > bestLen) {
                    bestMatch = link;
                    bestLen = path.length;
                } else if (cur.startsWith(path) && path.length > bestLen) {
                    bestMatch = link;
                    bestLen = path.length;
                }
            });
            if (bestMatch) {
                document.querySelectorAll('.sidebar-nav .nav-link').forEach(l => l.classList.remove('active'));
                bestMatch.classList.add('active');
                document.querySelectorAll('.sidebar-nav .nav-link i').forEach(i => i.classList.remove('active-icon'));
                const icon = bestMatch.querySelector('i');
                if (icon) icon.classList.add('active-icon');
            }
        } catch (e) {
            console.warn('markActiveNavLinks error', e);
        }
    }

    // Sidebar behavior
    function enableDesktopHover() {
        if (!sidebar) return;
        sidebar.addEventListener('mouseenter', onSidebarEnter);
        sidebar.addEventListener('mouseleave', onSidebarLeave);
    }

    function disableDesktopHover() {
        if (!sidebar) return;
        sidebar.removeEventListener('mouseenter', onSidebarEnter);
        sidebar.removeEventListener('mouseleave', onSidebarLeave);
    }

    function onSidebarEnter() {
        if (!isMobile()) body.classList.add('sidebar-expanded');
    }

    function onSidebarLeave() {
        if (!isMobile() && !body.dataset.sidebarPinned) body.classList.remove('sidebar-expanded');
    }

    if (sidebarCollapseBtn) {
        sidebarCollapseBtn.addEventListener('click', function(e) {
            e.preventDefault();
            const expanded = body.classList.toggle('sidebar-expanded');
            if (expanded) body.dataset.sidebarPinned = '1';
            else delete body.dataset.sidebarPinned;
            const icon = sidebarCollapseBtn.querySelector('i');
            if (icon) {
                icon.classList.toggle('bi-chevron-right', !expanded);
                icon.classList.toggle('bi-chevron-left', expanded);
            }
            window.dispatchEvent(new Event('resize'));
        });
    }

    if (sidebarToggle) {
        sidebarToggle.addEventListener('click', function(e) {
            if (isMobile()) {
                const showing = sidebar.classList.toggle('show');
                if (showing) body.classList.add('sidebar-mobile-open');
                else body.classList.remove('sidebar-mobile-open');
            } else {
                const expanded = body.classList.toggle('sidebar-expanded');
                if (expanded) body.dataset.sidebarPinned = '1';
                else delete body.dataset.sidebarPinned;
            }
        });
    }

    document.addEventListener('click', function(e) {
        if (isMobile() && sidebar && sidebar.classList.contains('show')) {
            const toggleContains = sidebarToggle && sidebarToggle.contains(e.target);
            if (!sidebar.contains(e.target) && !toggleContains) {
                sidebar.classList.remove('show');
                body.classList.remove('sidebar-mobile-open');
            }
        }
    });

    function handleResize() {
        if (isMobile()) {
            disableDesktopHover();
            body.classList.remove('sidebar-expanded');
            if (sidebar) sidebar.classList.remove('show');
            body.classList.remove('sidebar-mobile-open');
            delete body.dataset.sidebarPinned;
        } else {
            enableDesktopHover();
            if (sidebar) sidebar.classList.remove('show');
            body.classList.remove('sidebar-mobile-open');
        }
        markActiveNavLinks();
    }
    window.addEventListener('resize', handleResize);
    handleResize();

    document.querySelectorAll('.sidebar-nav .nav-link i').forEach(i => i.classList.add('bi-3d'));

    // Profile submenu behavior
    const sidebarProfileItem = document.querySelector('.profile-nav-item');
    const sidebarProfileToggle = document.querySelector('.profile-toggle');
    const sidebarSubmenu = document.getElementById('profileSubmenu');

    if (sidebarProfileItem && sidebarSubmenu) {
        sidebarProfileItem.addEventListener('mouseenter', function() {
            if (!isMobile()) {
                sidebarProfileItem.classList.add('hover-open');
                sidebarSubmenu.classList.add('open');
                sidebarSubmenu.setAttribute('aria-hidden', 'false');
            }
        });
        sidebarProfileItem.addEventListener('mouseleave', function() {
            if (!isMobile()) {
                sidebarProfileItem.classList.remove('hover-open');
                sidebarSubmenu.classList.remove('open');
                sidebarSubmenu.setAttribute('aria-hidden', 'true');
            }
        });
        sidebarProfileToggle && sidebarProfileToggle.addEventListener('click', function(e) {
            e.preventDefault();
            if (isMobile() || body.classList.contains('sidebar-expanded')) {
                sidebarSubmenu.classList.toggle('open');
                const open = sidebarSubmenu.classList.contains('open');
                sidebarSubmenu.setAttribute('aria-hidden', !open);
                sidebarProfileToggle.setAttribute('aria-expanded', open);
            }
        });
        sidebarProfileToggle && sidebarProfileToggle.addEventListener('keydown', function(e) {
            if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                sidebarSubmenu.classList.toggle('open');
                const open = sidebarSubmenu.classList.contains('open');
                sidebarSubmenu.setAttribute('aria-hidden', !open);
                sidebarProfileToggle.setAttribute('aria-expanded', open);
            }
        });
        document.addEventListener('click', function(e) {
            if (!sidebarProfileItem.contains(e.target) && !sidebarSubmenu.contains(e.target)) {
                sidebarSubmenu.classList.remove('open');
                sidebarSubmenu.setAttribute('aria-hidden', 'true');
            }
        });
    }

    // Stat card click routing
    document.querySelectorAll('.stat-card').forEach(card => {
        card.addEventListener('click', function(e) {
            const url = card.getAttribute('data-target-url');
            if (url) {
                window.location.href = url;
            }
        });
    });

    // Animated counters
    function easeOutCubic(t) {
        return (--t) * t * t + 1;
    }

    function animateCount(el, start, end, duration = 900, prefix = '', suffix = '') {
        start = Number(start) || 0;
        end = Number(end) || 0;
        const diff = end - start;
        if (!el) return;
        let startTime = null;
        if (diff === 0) {
            el.textContent = prefix + formatNumber(end) + suffix;
            return;
        }

        function step(ts) {
            if (!startTime) startTime = ts;
            const elapsed = ts - startTime;
            const progress = Math.min(elapsed / duration, 1);
            const cur = start + diff * easeOutCubic(progress);
            el.textContent = prefix + formatNumber(cur) + suffix;
            if (progress < 1) {
                requestAnimationFrame(step);
            } else {
                el.textContent = prefix + formatNumber(end) + suffix;
            }
        }
        requestAnimationFrame(step);
    }

    function formatNumber(n) {
        if (typeof n !== 'number') n = Number(n) || 0;
        if (n % 1 !== 0) { // Check for decimal numbers
            return n.toLocaleString('en-IN', {
                minimumFractionDigits: 2,
                maximumFractionDigits: 2
            });
        }
        return n.toLocaleString('en-IN');
    }

    function initialStatAnimate() {
        document.querySelectorAll('.stat-card .stat-value').forEach(el => {
            const raw = el.getAttribute('data-value') || el.dataset.value;
            const end = Number(raw) || 0;
            let prefix = '';
            const card = el.closest('.stat-card');
            if (card && card.id && card.id.toLowerCase().includes('earn')) prefix = '₹';
            el.textContent = prefix + formatNumber(0);
            animateCount(el, 0, end, 900, prefix, '');
        });
    }

    async function fetchStats(filter = 'month') {
        try {
            const res = await fetch(`/admin/api/stats?filter=${encodeURIComponent(filter)}`, {
                credentials: 'same-origin'
            });
            if (!res.ok) throw new Error('Network response not ok');
            return await res.json();
        } catch (err) {
            console.error('Failed to fetch stats', err);
            return null;
        }
    }

    function updateStatsUI(payload) {
        if (!payload) return;
        const earningsEl = document.querySelector('#card-earnings .stat-value');
        if (earningsEl) animateCount(earningsEl, 0, Number(payload.total_earnings || 0), 1200, '₹');

        const usersEl = document.querySelector('#card-users .stat-value');
        if (usersEl) animateCount(usersEl, 0, Number(payload.total_users || 0), 1100);
        document.querySelectorAll('.sub-buyers').forEach(e => e.textContent = payload.buyers || 0);
        document.querySelectorAll('.sub-sellers').forEach(e => e.textContent = payload.sellers || 0);

        const approvalsEl = document.querySelector('#card-approvals .stat-value');
        if (approvalsEl) animateCount(approvalsEl, 0, Number((payload.seller_requests || 0) + (payload.product_requests || 0)), 1000);
        document.querySelectorAll('.sub-seller-req').forEach(e => e.textContent = payload.seller_requests || 0);
        document.querySelectorAll('.sub-product-req').forEach(e => e.textContent = payload.product_requests || 0);

        const ordersEl = document.querySelector('#card-orders .stat-value');
        if (ordersEl) animateCount(ordersEl, 0, Number(payload.orders || 0), 1000);
        document.querySelectorAll('.sub-processed-orders').forEach(e => e.textContent = payload.orders_processed || 0);
        document.querySelectorAll('.sub-pending-orders').forEach(e => e.textContent = payload.orders_pending || 0);
    }

    async function loadInitial(filter = 'month') {
        initialStatAnimate();
        const stats = await fetchStats(filter);
        if (stats) updateStatsUI(stats);
    }

    loadInitial(globalFilter ? globalFilter.value : 'month');

    if (globalFilter) {
        globalFilter.addEventListener('change', async function() {
            const f = this.value;
            const stats = await fetchStats(f);
            updateStatsUI(stats);
            document.querySelectorAll('.chart-filter').forEach(s => {
                s.value = f;
                s.dispatchEvent(new Event('change'));
            });
        });
    }

    // Chart instances and loading functions
    let chartRefs = {};

    function makeChart(ctx, type, labels, data, label) {
        let options = {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: {
                    display: type !== 'pie'
                }
            },
            animation: {
                duration: 700
            },
            scales: {
                y: {
                    beginAtZero: true,
                    grid: {
                        color: '#f1f3f6'
                    }
                },
                x: {
                    grid: {
                        display: false
                    }
                }
            }
        };

        let datasets = [];
        if (type === 'pie') {
            options.scales = {}; // Remove scales for pie chart
            datasets.push({
                label: label,
                data: data,
                backgroundColor: [
                    '#42A5F5', '#FFCA28', '#EF5350', '#66BB6A', '#9C27B0', '#78909C'
                ],
                hoverOffset: 4
            });
        } else { // Line or Bar chart
            datasets.push({
                label: label,
                data: data,
                borderColor: '#1976d2',
                backgroundColor: 'rgba(25,118,210,0.08)',
                fill: true,
                tension: 0.35
            });
        }

        return new Chart(ctx, {
            type: type,
            data: {
                labels: labels,
                datasets: datasets
            },
            options: options
        });
    }

    async function loadChart(endpoint, filter, ctx_id, chartType, label) {
        const ctx = document.getElementById(ctx_id)?.getContext('2d');
        if (!ctx) return;
        
        try {
            const res = await fetch(`${endpoint}?filter=${encodeURIComponent(filter)}`, {
                credentials: 'same-origin'
            });
            if (!res.ok) throw new Error('Network response not ok');
            const json = await res.json();
            const labels = json.labels || [];
            const values = json.values || [];

            if (chartRefs[ctx_id]) {
                chartRefs[ctx_id].data.labels = labels;
                chartRefs[ctx_id].data.datasets[0].data = values;
                if (chartType === 'pie') {
                    // Update pie chart colors
                    chartRefs[ctx_id].data.datasets[0].backgroundColor = [
                        '#42A5F5', '#FFCA28', '#EF5350', '#66BB6A', '#9C27B0', '#78909C'
                    ];
                }
                chartRefs[ctx_id].update();
            } else {
                chartRefs[ctx_id] = makeChart(ctx, chartType, labels, values, label);
            }
        } catch (err) {
            console.error('Chart error', err);
        }
    }

    // Initial chart load
    loadChart('/admin/api/revenue', 'month', 'chartRevenue', 'line', 'Revenue');
    loadChart('/admin/api/sales_category', 'month', 'chartCategory', 'pie', 'Sales');
    loadChart('/admin/api/orders_graph', 'month', 'chartOrders', 'line', 'Orders');
    
    // Wire chart-filter selects
    document.querySelectorAll('.chart-filter').forEach(sel => {
        sel.addEventListener('change', function() {
            const endpoint = this.dataset.endpoint;
            const filter = this.value;
            const targetId = this.parentElement.nextElementSibling.querySelector('canvas').id;
            
            if (!endpoint || !targetId) return;

            let chartType = 'line';
            let label = 'Data';
            if (targetId === 'chartCategory') {
                chartType = 'pie';
                label = 'Sales';
            } else if (targetId === 'chartRevenue') {
                label = 'Revenue';
            } else if (targetId === 'chartOrders') {
                label = 'Orders';
            }
            
            loadChart(endpoint, filter, targetId, chartType, label);
        });
        
    });

    // Set active nav link initially
    markActiveNavLinks();

    // Accessibility: Esc closes mobile/expanded sidebar and submenus
    document.addEventListener('keydown', function(e) {
        if (e.key === 'Escape') {
            body.classList.remove('sidebar-expanded');
            if (sidebar) sidebar.classList.remove('show');
            body.classList.remove('sidebar-mobile-open');
            const openSub = document.querySelector('.nav-submenu.open');
            if (openSub) openSub.classList.remove('open');
        }
    });

});