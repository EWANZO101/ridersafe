// RiderSafe Service Worker v3 - Enhanced Notifications
const CACHE_NAME = 'ridersafe-v3';
const STATIC_ASSETS = [
    '/',
    '/dashboard',
    '/contacts',
    '/static/icons/icon-192.png',
    '/static/icons/icon-512.png'
];

// Install - cache static assets
self.addEventListener('install', event => {
    event.waitUntil(
        caches.open(CACHE_NAME)
            .then(cache => {
                console.log('Caching static assets');
                return cache.addAll(STATIC_ASSETS);
            })
            .catch(err => console.log('Cache failed:', err))
    );
    self.skipWaiting();
});

// Activate - clean old caches
self.addEventListener('activate', event => {
    event.waitUntil(
        caches.keys().then(cacheNames => {
            return Promise.all(
                cacheNames
                    .filter(name => name !== CACHE_NAME)
                    .map(name => caches.delete(name))
            );
        })
    );
    self.clients.claim();
});

// Fetch - network first, fallback to cache
self.addEventListener('fetch', event => {
    if (event.request.method !== 'GET') return;
    if (event.request.url.includes('/api/')) return;
    
    event.respondWith(
        fetch(event.request)
            .then(response => {
                const responseClone = response.clone();
                caches.open(CACHE_NAME).then(cache => {
                    cache.put(event.request, responseClone);
                });
                return response;
            })
            .catch(() => {
                return caches.match(event.request).then(response => {
                    if (response) return response;
                    if (event.request.mode === 'navigate') {
                        return caches.match('/dashboard');
                    }
                    return new Response('Offline', { status: 503 });
                });
            })
    );
});

// ============================================
// PUSH NOTIFICATIONS - Enhanced for Emergency
// ============================================

self.addEventListener('push', event => {
    console.log('Push notification received');
    
    // Default notification data
    let data = {
        type: 'general',
        title: 'RiderSafe',
        body: 'You have a new notification',
        icon: '/static/icons/icon-192.png',
        badge: '/static/icons/icon-192.png',
        tag: 'ridersafe-general',
        url: '/dashboard'
    };
    
    // Parse incoming data
    if (event.data) {
        try {
            const payload = event.data.json();
            data = { ...data, ...payload };
        } catch (e) {
            data.body = event.data.text();
        }
    }
    
    // Configure notification based on type
    let options = getNotificationOptions(data);
    
    event.waitUntil(
        self.registration.showNotification(data.title, options)
    );
});

function getNotificationOptions(data) {
    // Base options
    let options = {
        body: data.body,
        icon: data.icon || '/static/icons/icon-192.png',
        badge: data.badge || '/static/icons/icon-192.png',
        tag: data.tag || 'ridersafe-' + data.type,
        data: { url: data.url || '/dashboard', type: data.type },
        renotify: true
    };
    
    // EMERGENCY NOTIFICATIONS - Always high priority, bypass DND
    if (data.type === 'emergency' || data.type === 'rider_down' || data.type === 'sos') {
        options = {
            ...options,
            // Critical alert styling
            tag: 'ridersafe-emergency-' + Date.now(), // Unique tag ensures it shows
            
            // Urgency settings
            requireInteraction: true,  // Don't auto-dismiss
            silent: false,             // Always make sound
            vibrate: [500, 200, 500, 200, 500, 200, 1000], // Urgent pattern
            
            // Actions
            actions: [
                { action: 'respond', title: '🆘 RESPOND NOW' },
                { action: 'call', title: '📞 Call 911' },
                { action: 'view', title: '👁️ View Details' }
            ],
            
            // Additional data for emergency
            data: {
                ...options.data,
                isEmergency: true,
                alertId: data.alertId,
                riderName: data.riderName,
                location: data.location
            }
        };
    }
    // Group messages
    else if (data.type === 'group_message' || data.type === 'chat') {
        options = {
            ...options,
            vibrate: [100, 50, 100],
            requireInteraction: false,
            actions: [
                { action: 'reply', title: '💬 Reply' },
                { action: 'view', title: '👁️ View' }
            ]
        };
    }
    // Direct messages
    else if (data.type === 'dm' || data.type === 'direct_message') {
        options = {
            ...options,
            vibrate: [100, 50, 100],
            requireInteraction: false,
            actions: [
                { action: 'reply', title: '💬 Reply' },
                { action: 'view', title: '👁️ View' }
            ]
        };
    }
    // Road hazard reports
    else if (data.type === 'hazard' || data.type === 'road_report') {
        options = {
            ...options,
            vibrate: [200, 100, 200],
            requireInteraction: false,
            actions: [
                { action: 'view', title: '🗺️ View Map' },
                { action: 'dismiss', title: '✕ Dismiss' }
            ]
        };
    }
    // Nearby rider alerts (community)
    else if (data.type === 'nearby_alert') {
        options = {
            ...options,
            vibrate: [300, 100, 300, 100, 500],
            requireInteraction: true,
            actions: [
                { action: 'help', title: '🆘 Help Rider' },
                { action: 'view', title: '👁️ View' },
                { action: 'dismiss', title: '✕' }
            ]
        };
    }
    // Default/general notifications
    else {
        options = {
            ...options,
            vibrate: [100, 50, 100],
            requireInteraction: false,
            actions: [
                { action: 'view', title: '👀 View' },
                { action: 'dismiss', title: '✕ Dismiss' }
            ]
        };
    }
    
    return options;
}

// Notification click handler
self.addEventListener('notificationclick', event => {
    console.log('Notification clicked:', event.action, event.notification.data);
    event.notification.close();
    
    const data = event.notification.data || {};
    let urlToOpen = data.url || '/dashboard';
    
    // Handle specific actions
    switch (event.action) {
        case 'dismiss':
            return; // Just close
            
        case 'call':
            // Try to initiate emergency call
            urlToOpen = 'tel:911';
            break;
            
        case 'respond':
        case 'help':
            // Go to alert details
            if (data.alertId) {
                urlToOpen = '/alert/' + data.alertId;
            }
            break;
            
        case 'reply':
        case 'view':
        default:
            // Use the URL from notification data
            break;
    }
    
    event.waitUntil(
        clients.matchAll({ type: 'window', includeUncontrolled: true })
            .then(windowClients => {
                // Focus existing window if open
                for (const client of windowClients) {
                    if (client.url.includes(self.location.origin) && 'focus' in client) {
                        client.navigate(urlToOpen);
                        return client.focus();
                    }
                }
                // Open new window
                if (clients.openWindow) {
                    return clients.openWindow(urlToOpen);
                }
            })
    );
});

// Background sync for offline alerts
self.addEventListener('sync', event => {
    if (event.tag === 'send-alert') {
        event.waitUntil(sendPendingAlerts());
    }
});

async function sendPendingAlerts() {
    console.log('Syncing pending alerts...');
}
