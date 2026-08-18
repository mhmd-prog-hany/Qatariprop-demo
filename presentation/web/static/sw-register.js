/**
 * QatariProp — Service Worker Registration + Push Subscription
 * Supports: Android Chrome, iOS Safari 16.4+, Desktop
 */
(function () {
  'use strict';

  if (!('serviceWorker' in navigator)) return;

  //  Register service worker 
  window.addEventListener('load', () => {
    navigator.serviceWorker
      .register('/static/sw.js', { scope: '/', updateViaCache: 'none' })
      .then(reg => {
        console.info('[PWA] Service worker registered:', reg.scope);
        window.__swRegistration = reg;

        // Check for updates every 30 min
        setInterval(() => reg.update(), 30 * 60 * 1000);

        reg.addEventListener('updatefound', () => {
          const newWorker = reg.installing;
          if (!newWorker) return;
          newWorker.addEventListener('statechange', () => {
            if (newWorker.state === 'installed' && navigator.serviceWorker.controller) {
              showUpdateBanner();
            }
          });
        });
      })
      .catch(err => console.warn('[PWA] SW registration failed:', err));
  });

  //  Update banner 
  function showUpdateBanner() {
    const banner = document.createElement('div');
    banner.id = 'pwa-update-banner';
    banner.style.cssText = `
      position:fixed; bottom:20px; left:50%; transform:translateX(-50%);
      background:#1a2030; border:1px solid rgba(139,26,26,0.4);
      border-radius:12px; padding:12px 20px; display:flex; align-items:center;
      gap:12px; box-shadow:0 8px 32px rgba(0,0,0,0.4); z-index:99999;
      font-family:inherit; direction:rtl;
    `;
    banner.innerHTML = `
      <span style="font-size:0.875rem;color:#f0f4f8;"> تحديث جديد متاح</span>
      <button onclick="window.location.reload()" style="
        padding:6px 14px; background:#8b1a1a; color:#fff; border:none;
        border-radius:6px; font-size:0.8rem; font-weight:600; cursor:pointer;">
        تحديث الآن
      </button>
      <button onclick="this.closest('#pwa-update-banner').remove()" style="
        background:none; border:none; color:#8fa0b0; cursor:pointer; padding:4px; font-size:1rem;"></button>
    `;
    document.body.appendChild(banner);
  }

  //  Install prompt (Add to Home Screen) 
  let deferredPrompt = null;
  window.addEventListener('beforeinstallprompt', e => {
    e.preventDefault();
    deferredPrompt = e;
    // Show install button in sidebar if element exists
    const installBtn = document.getElementById('pwa-install-btn');
    if (installBtn) {
      installBtn.style.display = 'flex';
      installBtn.addEventListener('click', () => {
        deferredPrompt.prompt();
        deferredPrompt.userChoice.then(choice => {
          if (choice.outcome === 'accepted') {
            installBtn.style.display = 'none';
          }
          deferredPrompt = null;
        });
      });
    }
  });

  window.addEventListener('appinstalled', () => {
    console.info('[PWA] App installed to home screen');
    deferredPrompt = null;
    const installBtn = document.getElementById('pwa-install-btn');
    if (installBtn) installBtn.style.display = 'none';
  });

  //  Push subscription helper (callable from settings page) 
  window.qpRequestPushPermission = async function () {
    if (!('PushManager' in window)) {
      return { success: false, error: 'Push not supported in this browser' };
    }
    const permission = await Notification.requestPermission();
    if (permission !== 'granted') {
      return { success: false, error: 'Permission denied' };
    }
    const reg = window.__swRegistration || await navigator.serviceWorker.ready;
    try {
      const sub = await reg.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: urlBase64ToUint8Array(
          window.__VAPID_PUBLIC_KEY__ || ''
        ),
      });
      // Send subscription to backend
      await fetch('/api/v1/notifications/subscribe', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(sub),
        credentials: 'include',
      });
      return { success: true, subscription: sub };
    } catch (err) {
      return { success: false, error: err.message };
    }
  };

  //  Background sync registration 
  window.qpRegisterBackgroundSync = async function (tag) {
    const reg = window.__swRegistration || await navigator.serviceWorker.ready;
    if ('sync' in reg) {
      await reg.sync.register(tag);
    }
  };

  //  Utility 
  function urlBase64ToUint8Array(base64String) {
    const padding = '='.repeat((4 - base64String.length % 4) % 4);
    const base64 = (base64String + padding).replace(/-/g, '+').replace(/_/g, '/');
    const rawData = window.atob(base64);
    return Uint8Array.from([...rawData].map(c => c.charCodeAt(0)));
  }

})();
