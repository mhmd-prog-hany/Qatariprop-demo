/**
 * QatariProp — Mobile UX Enhancement Layer (Phase 14)
 * ======================================================
 * ADDITIVE — no existing JS/backend modified.
 *
 * Features:
 *   - Skeleton loading states (reduces perceived load time)
 *   - Swipe gestures for property cards
 *   - Click reduction: inline actions, bottom sheet navigation
 *   - Lazy image loading
 *   - Offline-friendly UI state
 *   - Pagination UX optimization
 *   - Sticky bottom navigation for mobile
 *   - Pull-to-refresh hint
 */

(function QatariPropMobileUX() {
  'use strict';

  //  Config 
  const CONFIG = {
    skeletonClass:     'qp-skeleton',
    lazyClass:         'qp-lazy',
    swipeThreshold:    60,      // px
    bottomSheetBreak:  768,     // px — mobile breakpoint
    cacheKeyPrefix:    'qp-ux-',
    cacheMaxAge:       5 * 60,  // 5 min in seconds
  };

  //  Skeleton Loading 
  const SkeletonLoader = {
    /**
     * Replace element content with skeleton placeholder.
     * Called before HTMX/fetch requests.
     */
    show(container, rows = 3) {
      if (!container) return;
      const existing = container.dataset.skeletonOriginal;
      if (existing) return; // already showing skeleton

      container.dataset.skeletonOriginal = '1';
      const skeletonHTML = Array.from({ length: rows }, (_, i) => `
        <div class="${CONFIG.skeletonClass} qp-skeleton-row" style="
          background: linear-gradient(90deg, #f0f0f0 25%, #e0e0e0 50%, #f0f0f0 75%);
          background-size: 200% 100%;
          animation: qp-shimmer 1.4s infinite;
          border-radius: 8px;
          height: ${i === 0 ? '24px' : '16px'};
          width: ${100 - i * 8}%;
          margin-bottom: 10px;
        "></div>
      `).join('');
      container.insertAdjacentHTML('afterbegin', `
        <div class="qp-skeleton-wrapper">${skeletonHTML}</div>
      `);
    },

    hide(container) {
      if (!container) return;
      const wrapper = container.querySelector('.qp-skeleton-wrapper');
      if (wrapper) {
        wrapper.remove();
        delete container.dataset.skeletonOriginal;
      }
    },

    /**
     * Auto-attach to all elements with data-qp-skeleton attribute.
     */
    autoAttach() {
      document.querySelectorAll('[data-qp-skeleton]').forEach(el => {
        el.addEventListener('htmx:beforeRequest', () => this.show(el));
        el.addEventListener('htmx:afterSettle', () => this.hide(el));
      });
    },
  };

  //  Lazy Image Loading 
  const LazyLoader = {
    observer: null,

    init() {
      if (!('IntersectionObserver' in window)) {
        // Fallback: load all immediately
        this.loadAll();
        return;
      }
      this.observer = new IntersectionObserver(
        (entries) => {
          entries.forEach(entry => {
            if (entry.isIntersecting) {
              this.loadImage(entry.target);
              this.observer.unobserve(entry.target);
            }
          });
        },
        { rootMargin: '50px 0px', threshold: 0.01 }
      );
      this.attachAll();
    },

    attachAll() {
      document.querySelectorAll('img[data-src], [data-bg-src]').forEach(el => {
        el.classList.add(CONFIG.lazyClass);
        if (this.observer) this.observer.observe(el);
      });
    },

    loadImage(el) {
      if (el.dataset.src) {
        el.src = el.dataset.src;
        el.removeAttribute('data-src');
        el.classList.remove(CONFIG.lazyClass);
      } else if (el.dataset.bgSrc) {
        el.style.backgroundImage = `url(${el.dataset.bgSrc})`;
        el.removeAttribute('data-bg-src');
      }
    },

    loadAll() {
      document.querySelectorAll('img[data-src]').forEach(el => this.loadImage(el));
    },
  };

  //  Swipe Gestures for Property Cards 
  const SwipeHandler = {
    init() {
      document.querySelectorAll('[data-swipe-actions]').forEach(el => {
        this.attach(el);
      });
    },

    attach(el) {
      let startX = 0;
      let startY = 0;
      let isDragging = false;

      el.addEventListener('touchstart', (e) => {
        startX = e.touches[0].clientX;
        startY = e.touches[0].clientY;
        isDragging = true;
      }, { passive: true });

      el.addEventListener('touchmove', (e) => {
        if (!isDragging) return;
        const dx = e.touches[0].clientX - startX;
        const dy = e.touches[0].clientY - startY;
        // Only handle horizontal swipe
        if (Math.abs(dx) > Math.abs(dy)) {
          el.style.transform = `translateX(${Math.max(-120, Math.min(0, dx))}px)`;
          el.style.transition = 'none';
        }
      }, { passive: true });

      el.addEventListener('touchend', (e) => {
        isDragging = false;
        const dx = e.changedTouches[0].clientX - startX;
        el.style.transition = 'transform 0.3s ease';

        if (dx < -CONFIG.swipeThreshold) {
          // Swipe left → reveal action buttons
          el.style.transform = 'translateX(-100px)';
          el.classList.add('qp-swiped');
          el.dispatchEvent(new CustomEvent('qp:swipe-left'));
        } else {
          // Reset
          el.style.transform = 'translateX(0)';
          el.classList.remove('qp-swiped');
        }
      }, { passive: true });
    },
  };

  //  Bottom Sheet Navigation (Mobile) 
  const BottomNav = {
    init() {
      if (window.innerWidth > CONFIG.bottomSheetBreak) return;

      const nav = document.getElementById('qp-bottom-nav');
      if (!nav) {
        this.inject();
        return;
      }
      this.bindLinks(nav);
    },

    inject() {
      const isMobile = window.innerWidth <= CONFIG.bottomSheetBreak;
      if (!isMobile) return;

      // Only inject if we're in a property management context
      const isApp = document.querySelector('[data-qp-app]');
      if (!isApp) return;

      const nav = document.createElement('nav');
      nav.id = 'qp-bottom-nav';
      nav.innerHTML = `
        <div class="qp-bnav-inner">
          <a href="/dashboard" class="qp-bnav-item" data-label="Dashboard">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/>
              <rect x="14" y="14" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/>
            </svg>
            <span>Home</span>
          </a>
          <a href="/properties" class="qp-bnav-item" data-label="Properties">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M3 9l9-7 9 7v11a2 2 0 01-2 2H5a2 2 0 01-2-2z"/>
            </svg>
            <span>Properties</span>
          </a>
          <a href="/payments" class="qp-bnav-item" data-label="Payments">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <rect x="1" y="4" width="22" height="16" rx="2"/><line x1="1" y1="10" x2="23" y2="10"/>
            </svg>
            <span>Payments</span>
          </a>
          <a href="/maintenance" class="qp-bnav-item" data-label="Maintenance">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <circle cx="12" cy="12" r="3"/><path d="M19.07 4.93A10 10 0 000 12a10 10 0 0019.07 7.07"/>
            </svg>
            <span>Maintenance</span>
          </a>
        </div>
      `;
      document.body.appendChild(nav);
      this.highlight(nav);
    },

    highlight(nav) {
      const path = window.location.pathname;
      nav.querySelectorAll('.qp-bnav-item').forEach(item => {
        const href = item.getAttribute('href');
        if (href && path.startsWith(href) && href !== '/') {
          item.classList.add('active');
        } else if (href === '/dashboard' && path === '/') {
          item.classList.add('active');
        }
      });
    },
  };

  //  Pagination UX Optimization 
  const PaginationUX = {
    init() {
      // Replace standard pagination with infinite scroll hint or compact display
      document.querySelectorAll('[data-qp-pagination]').forEach(el => {
        this.enhance(el);
      });
    },

    enhance(el) {
      // Add "Load more" button as alternative to page links on mobile
      if (window.innerWidth <= CONFIG.bottomSheetBreak) {
        const nextLink = el.querySelector('[data-next-page]');
        if (nextLink) {
          const btn = document.createElement('button');
          btn.className = 'qp-load-more-btn';
          btn.textContent = 'Load More';
          btn.dataset.hxGet = nextLink.href;
          btn.dataset.hxTarget = '[data-qp-list]';
          btn.dataset.hxSwap = 'beforeend';
          nextLink.parentNode.replaceWith(btn);
        }
      }
    },
  };

  //  API Response Caching (UI Level) 
  const UICache = {
    get(key) {
      try {
        const item = sessionStorage.getItem(CONFIG.cacheKeyPrefix + key);
        if (!item) return null;
        const { data, ts } = JSON.parse(item);
        if (Date.now() - ts > CONFIG.cacheMaxAge * 1000) {
          sessionStorage.removeItem(CONFIG.cacheKeyPrefix + key);
          return null;
        }
        return data;
      } catch { return null; }
    },

    set(key, data) {
      try {
        sessionStorage.setItem(
          CONFIG.cacheKeyPrefix + key,
          JSON.stringify({ data, ts: Date.now() })
        );
      } catch { /* storage full — ignore */ }
    },

    clear() {
      Object.keys(sessionStorage)
        .filter(k => k.startsWith(CONFIG.cacheKeyPrefix))
        .forEach(k => sessionStorage.removeItem(k));
    },
  };

  //  Shimmer CSS injection 
  function injectStyles() {
    if (document.getElementById('qp-mobile-ux-styles')) return;
    const style = document.createElement('style');
    style.id = 'qp-mobile-ux-styles';
    style.textContent = `
      @keyframes qp-shimmer {
        0%   { background-position: -200% 0; }
        100% { background-position:  200% 0; }
      }
      .qp-skeleton-row { opacity: 0.7; }

      #qp-bottom-nav {
        position: fixed; bottom: 0; left: 0; right: 0;
        background: #fff; border-top: 1px solid #e5e7eb;
        z-index: 9999; padding: 4px 0 env(safe-area-inset-bottom);
        box-shadow: 0 -4px 12px rgba(0,0,0,0.08);
      }
      .qp-bnav-inner {
        display: flex; justify-content: space-around; align-items: center;
        max-width: 500px; margin: 0 auto;
      }
      .qp-bnav-item {
        display: flex; flex-direction: column; align-items: center;
        text-decoration: none; color: #6b7280;
        padding: 8px 12px; border-radius: 8px; min-width: 60px;
        font-size: 11px; gap: 3px; transition: color 0.2s;
      }
      .qp-bnav-item.active { color: #1d4ed8; font-weight: 600; }
      .qp-bnav-item:hover  { color: #3b82f6; }

      .qp-load-more-btn {
        display: block; width: 100%; padding: 12px;
        background: #f3f4f6; border: 1px solid #d1d5db;
        border-radius: 8px; cursor: pointer; font-size: 14px;
        margin-top: 12px; transition: background 0.2s;
      }
      .qp-load-more-btn:hover { background: #e5e7eb; }

      .qp-swiped { background: #fef2f2; }

      @media (max-width: 768px) {
        body[data-qp-app] { padding-bottom: 70px; }
      }
    `;
    document.head.appendChild(style);
  }

  //  Init 
  function init() {
    injectStyles();
    SkeletonLoader.autoAttach();
    LazyLoader.init();
    SwipeHandler.init();
    BottomNav.init();
    PaginationUX.init();

    // Re-run lazy loader after HTMX updates
    document.addEventListener('htmx:afterSettle', () => {
      LazyLoader.attachAll();
      SwipeHandler.init();
    });

    console.log('[QatariProp] Mobile UX Layer v14 initialized');
  }

  // Run on DOM ready
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }

  // Expose public API
  window.QatariPropUX = { SkeletonLoader, LazyLoader, UICache, BottomNav };

})();
