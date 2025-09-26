// // In static/js/product-actions.js

// document.addEventListener('DOMContentLoaded', function() {
//     const actionToastEl = document.getElementById('actionToast');
//     // Important: Add a null check in case the toast isn't on every page
//     const actionToast = actionToastEl ? new bootstrap.Toast(actionToastEl) : null;

//     // --- HELPER FUNCTION TO SHOW NOTIFICATIONS ---
//     function showToast(title, message) {
//         if (!actionToast) return; // Don't run if there's no toast element
//         document.getElementById('toastTitle').textContent = title;
//         document.getElementById('toastBody').textContent = message;
//         actionToast.show();
//     }

//     // This is the only part that needs a slight modification
//     // --- UNIVERSAL CLICK HANDLER FOR PRODUCT ACTIONS ---
//     // We target a more generic container that might exist on multiple pages
//     const productContainer = document.querySelector('.product-grid') || document.body;

//     productContainer.addEventListener('click', function(event) {
//         const cartBtn = event.target.closest('.add-to-cart-btn');
//         const wishlistBtn = event.target.closest('.wishlist-btn');

//         if (cartBtn) {
//             handleAddToCart(cartBtn);
//         }
//         if (wishlistBtn) {
//             handleWishlistToggle(wishlistBtn);
//         }
//     });

//     // --- ADD TO CART LOGIC ---
//     async function handleAddToCart(button) {
//         // We can't use Jinja2 here, so we need to get the URL from a data attribute
//         const url = button.dataset.cartUrl;
//         if (!url) {
//             console.error("Cart URL not found on button's data attribute.");
//             return;
//         }

//         const productId = button.dataset.productId;
//         const originalText = button.innerHTML;
        
//         button.disabled = true;
//         button.innerHTML = `<span class="spinner-border spinner-border-sm"></span> Adding...`;
        
//         const formData = new FormData();
//         formData.append('product_id', productId);

//         try {
//             const response = await fetch(url, { method: 'POST', body: formData });
//             const result = await response.json();

//             if (response.ok) {
//                 const cartBadge = document.getElementById('cart-count-badge');
//                 if (cartBadge) {
//                     cartBadge.textContent = result.cart_count;
//                 }
//                 showToast('Cart', result.message);
//                 button.innerHTML = '<i class="bi bi-check-lg"></i> Added!';
//                 setTimeout(() => {
//                     button.innerHTML = originalText;
//                     button.disabled = false;
//                 }, 2000);
//             } else {
//                 // If login is required, the server should redirect or send a specific status
//                 // For simplicity, we can check for a redirect URL or just alert
//                 if (result.redirect) {
//                      window.location.href = result.redirect;
//                 } else {
//                     alert(result.error || 'Could not add to cart.');
//                     button.innerHTML = originalText;
//                     button.disabled = false;
//                 }
//             }
//         } catch (error) {
//             console.error('Add to cart failed:', error);
//             button.innerHTML = originalText;
//             button.disabled = false;
//         }
//     }

//     // --- WISHLIST LOGIC ---
//     async function handleWishlistToggle(button) {
//         const url = button.dataset.wishlistUrl;
//         if (!url) {
//             console.error("Wishlist URL not found on button's data attribute.");
//             return;
//         }

//         const productId = button.dataset.productId;
//         const formData = new FormData();
//         formData.append('product_id', productId);
        
//         try {
//             const response = await fetch(url, { method: 'POST', body: formData });
//             const result = await response.json();

//             if (response.ok) {
//                 showToast('Wishlist', result.message);
//                 const icon = button.querySelector('i');
//                 if (result.added) {
//                     button.classList.add('active');
//                     icon.className = 'bi bi-heart-fill';
//                 } else {
//                     button.classList.remove('active');
//                     icon.className = 'bi bi-heart';
//                 }
//             } else {
//                  if (result.redirect) {
//                      window.location.href = result.redirect;
//                  } else {
//                      alert(result.error || 'Could not update wishlist.');
//                  }
//             }
//         } catch (error) {
//             console.error('Update wishlist failed:', error);
//         }
//     }

//     // --- INITIAL WISHLIST STATUS CHECK ---
//     async function updateInitialWishlistStatus() {
//         const wishlistStatusUrl = document.body.dataset.wishlistStatusUrl;
//         if (!wishlistStatusUrl) return; // Don't run if the user is not a logged-in buyer

//         try {
//             const response = await fetch(wishlistStatusUrl);
//             const data = await response.json();
//             const wishlistIds = new Set(data.wishlist);

//             document.querySelectorAll('.wishlist-btn').forEach(button => {
//                 const productId = parseInt(button.dataset.productId, 10);
//                 if (wishlistIds.has(productId)) {
//                     button.classList.add('active');
//                     button.querySelector('i').className = 'bi bi-heart-fill';
//                 }
//             });
//         } catch(e) { console.error('Could not fetch initial wishlist status'); }
//     }
    
//     // Run the initial check when the page loads
//     updateInitialWishlistStatus();
// });


// In static/js/product-actions.js

document.addEventListener('DOMContentLoaded', function() {
    // --- SETUP ---
    const loginModal = new bootstrap.Modal(document.getElementById('loginRequiredModal'));
    const isUserLoggedIn = document.body.dataset.loggedin === 'true';

    // --- PRIMARY FIX: RE-IMPLEMENTED INLINE FEEDBACK HELPER ---
    function showInlineFeedback(button, message) {
        const productCard = button.closest('.product-card');
        if (!productCard) return;

        const imageContainer = productCard.querySelector('.product-image-container');
        if (!imageContainer) return;

        // Remove any existing feedback to reset animations
        const existingFeedback = imageContainer.querySelector('.product-action-feedback');
        if (existingFeedback) {
            existingFeedback.remove();
        }

        // Create the new feedback element
        const feedbackEl = document.createElement('div');
        feedbackEl.className = 'product-action-feedback';
        feedbackEl.textContent = message;
        imageContainer.appendChild(feedbackEl);

        // A tiny delay is needed to allow CSS transitions to trigger correctly
        setTimeout(() => {
            feedbackEl.classList.add('show');
        }, 10);

        // Automatically hide and then remove the element after a delay
        setTimeout(() => {
            feedbackEl.classList.remove('show');
            // Wait for the hide animation to finish before removing from the DOM
            setTimeout(() => {
                feedbackEl.remove();
            }, 300);
        }, 2000); // Message is visible for 2 seconds
    }
    
    // --- DELEGATED EVENT LISTENER FOR ALL PRODUCT ACTIONS ---
    document.body.addEventListener('click', function(event) {
        const cartBtn = event.target.closest('.add-to-cart-btn');
        const wishlistBtn = event.target.closest('.wishlist-btn');

        if (!cartBtn && !wishlistBtn) return;
        event.preventDefault();

        if (!isUserLoggedIn) {
            loginModal.show();
            return;
        }
        
        if (cartBtn) {
            handleAddToCart(cartBtn);
        }
        if (wishlistBtn) {
            handleWishlistToggle(wishlistBtn);
        }
    });

    // --- ACTION HANDLERS (UPDATED TO USE INLINE FEEDBACK) ---
    async function handleAddToCart(button) {
        const productId = button.dataset.productId;
        const originalText = button.innerHTML;
        button.disabled = true;
        button.innerHTML = `<span class="spinner-border spinner-border-sm"></span>`;
        
        const formData = new FormData();
        formData.append('product_id', productId);

        try {
            const response = await fetch('/buyer/api/cart/add', { method: 'POST', body: formData });
            const result = await response.json();

            if (response.ok) {
                const cartBadge = document.getElementById('cart-count-badge');
                if (cartBadge) {
                    cartBadge.textContent = result.cart_count;
                    cartBadge.classList.remove('d-none');
                }
                // USE INLINE FEEDBACK INSTEAD OF ALERT/TOAST
                showInlineFeedback(button, result.message);
                button.innerHTML = originalText; // Restore text immediately
            } else {
                // Show the error on the card as well for consistency
                showInlineFeedback(button, result.error || 'Could not add to cart.');
                button.innerHTML = originalText;
            }
        } catch (error) {
            console.error('Add to cart failed:', error);
            showInlineFeedback(button, 'Network error.');
        } finally {
            button.disabled = false;
        }
    }

    async function handleWishlistToggle(button) {
        const productId = button.dataset.productId;
        const formData = new FormData();
        formData.append('product_id', productId);
        
        try {
            const response = await fetch('/buyer/api/wishlist/toggle', { method: 'POST', body: formData });
            const result = await response.json();

            if (response.ok) {
                // USE INLINE FEEDBACK INSTEAD OF ALERT/TOAST
                showInlineFeedback(button, result.message);
                
                // Update wishlist count in header
                const wishlistBadge = document.getElementById('wishlist-count-badge');
                if(wishlistBadge) {
                    wishlistBadge.textContent = result.wishlist_count;
                    wishlistBadge.classList.toggle('d-none', result.wishlist_count === 0);
                }
                
                // Update the button's visual state
                const icon = button.querySelector('i');
                if (result.added) {
                    button.classList.add('active');
                    icon.className = 'bi bi-heart-fill';
                } else {
                    button.classList.remove('active');
                    icon.className = 'bi bi-heart';
                }
            } else {
                 showInlineFeedback(button, result.error || 'Could not update wishlist.');
            }
        } catch (error) {
            console.error('Update wishlist failed:', error);
            showInlineFeedback(button, 'Network error.');
        }
    }

    // --- INITIAL UI SETUP (UNCHANGED) ---
    async function updateInitialWishlistStatus() {
        if (!isUserLoggedIn) return;
        try {
            const response = await fetch('/buyer/api/wishlist/status');
            const data = await response.json();
            const wishlistIds = new Set(data.wishlist);
            document.querySelectorAll('.wishlist-btn').forEach(button => {
                const productId = parseInt(button.dataset.productId, 10);
                if (wishlistIds.has(productId)) {
                    button.classList.add('active');
                    button.querySelector('i').className = 'bi bi-heart-fill';
                }
            });
        } catch(e) {
            console.error('Could not fetch initial wishlist status');
        }
    }
    
    updateInitialWishlistStatus();
});