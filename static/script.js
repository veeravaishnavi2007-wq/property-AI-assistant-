document.addEventListener('DOMContentLoaded', () => {
    const loginForm = document.getElementById('login-form');
    const otpForm = document.getElementById('otp-form');
    const loginContainer = document.getElementById('login-container');
    const chatMapWrapper = document.getElementById('chat-map-wrapper');
    const mapPanel = document.getElementById('map-panel');
    const mapToggleBtn = document.getElementById('map-toggle-btn');
    const mapCloseBtn = document.getElementById('map-close-btn');

    // Login
    loginForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const phone = document.getElementById('phone').value;
        const email = document.getElementById('email').value;
        const btn = loginForm.querySelector('button');
        btn.textContent = "Sending...";

        try {
            const res = await fetch('/api/login', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ phone, email })
            });
            const data = await res.json();
            if (data.status === 'success') {
                loginForm.classList.add('hidden');
                otpForm.classList.remove('hidden');
                otpForm.classList.add('fade-in');
            }
        } catch (err) {
            console.error(err);
            btn.textContent = "Get Started";
        }
    });

    // OTP
    otpForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const otp = document.getElementById('otp').value;

        try {
            const res = await fetch('/api/verify-otp', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ otp })
            });
            const data = await res.json();

            if (data.status === 'success') {
                loginContainer.classList.add('hidden');
                chatMapWrapper.classList.remove('hidden');
                chatMapWrapper.classList.add('fade-in');
            } else {
                alert('Invalid OTP');
            }
        } catch (err) {
            console.error(err);
        }
    });

    // Chat
    const sendBtn = document.getElementById('send-btn');
    const voiceBtn = document.getElementById('voice-btn');
    const speakerBtn = document.getElementById('speaker-btn');
    const userInput = document.getElementById('user-input');
    const chatBox = document.getElementById('chat-box');
    const recordingStatus = document.getElementById('recording-status');

    let lastBotMessage = "";

    // --- MAP SETUP ---
    let leafletMap = null;
    let mapMarkers = [];

    // Indian city fallback coordinates
    const CITY_COORDS = {
        'chennai':    [13.0827, 80.2707],
        'mumbai':     [19.0760, 72.8777],
        'delhi':      [28.6139, 77.2090],
        'bangalore':  [12.9716, 77.5946],
        'bengaluru':  [12.9716, 77.5946],
        'hyderabad':  [17.3850, 78.4867],
        'pune':       [18.5204, 73.8567],
        'kolkata':    [22.5726, 88.3639],
        'ahmedabad':  [23.0225, 72.5714],
        'surat':      [21.1702, 72.8311],
        'coimbatore': [11.0168, 76.9558],
        'jaipur':     [26.9124, 75.7873],
        'lucknow':    [26.8467, 80.9462],
        'kochi':      [9.9312,  76.2673],
    };

    function initMap() {
        if (leafletMap) return; // already initialised
        leafletMap = L.map('property-map', {
            zoomControl: true,
            scrollWheelZoom: true
        }).setView([20.5937, 78.9629], 5); // default: India

        L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
            attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
            maxZoom: 18
        }).addTo(leafletMap);
    }

    function clearMapMarkers() {
        mapMarkers.forEach(m => leafletMap.removeLayer(m));
        mapMarkers = [];
    }

    // Custom pin icon
    function createMarkerIcon(index) {
        return L.divIcon({
            className: '',
            html: `<div class="map-marker-pin"><span style="transform:rotate(45deg);display:inline-block">${index}</span></div>`,
            iconSize: [32, 38],
            iconAnchor: [16, 38],
            popupAnchor: [0, -40]
        });
    }

    async function geocodeAddress(address, city) {
        // 1. Try city fallback first (instant)
        const cityKey = (city || '').toLowerCase().trim();
        if (CITY_COORDS[cityKey]) {
            // Add slight random offset so markers don't stack
            const base = CITY_COORDS[cityKey];
            return [base[0] + (Math.random() - 0.5) * 0.04,
                    base[1] + (Math.random() - 0.5) * 0.04];
        }

        // 2. Try Nominatim geocoding
        try {
            const query = encodeURIComponent(address + ', India');
            const url = `https://nominatim.openstreetmap.org/search?q=${query}&format=json&limit=1`;
            const res = await fetch(url, {
                headers: { 'Accept-Language': 'en', 'User-Agent': 'LuxeEstateChatbot/1.0' }
            });
            const results = await res.json();
            if (results && results.length > 0) {
                return [parseFloat(results[0].lat), parseFloat(results[0].lon)];
            }
        } catch (e) {
            console.warn('Nominatim geocoding failed:', e);
        }

        // 3. Final fallback: centre of India
        return [20.5937 + (Math.random() - 0.5) * 2, 78.9629 + (Math.random() - 0.5) * 2];
    }

    async function renderPropertyMap(locations) {
        // Show map panel
        mapPanel.classList.remove('hidden');
        mapPanel.classList.add('slide-in');
        mapToggleBtn.classList.add('active');

        // Initialise map (safe to call multiple times)
        initMap();
        clearMapMarkers();

        // Wait a tick so Leaflet can measure the container
        await new Promise(r => setTimeout(r, 100));
        leafletMap.invalidateSize();

        const bounds = [];
        const geocodePromises = locations.map((loc, i) =>
            geocodeAddress(loc.address, loc.city).then(coords => ({ coords, loc, i }))
        );

        const resolved = await Promise.all(geocodePromises);

        resolved.forEach(({ coords, loc, i }) => {
            const marker = L.marker(coords, { icon: createMarkerIcon(i + 1) })
                .addTo(leafletMap)
                .bindPopup(`
                    <div class="map-popup">
                        <strong>${i + 1}. ${loc.title}</strong><br>
                        <span>📍 ${loc.address}</span><br>
                        <span class="map-popup-price">💰 ${loc.price}</span><br>
                        <span>🛏️ ${loc.bedrooms} BHK</span>
                    </div>
                `);
            mapMarkers.push(marker);
            bounds.push(coords);
        });

        if (bounds.length > 0) {
            leafletMap.fitBounds(bounds, { padding: [30, 30], maxZoom: 14 });
        }

        // Update panel title
        document.getElementById('map-title').textContent =
            `${locations.length} Propert${locations.length === 1 ? 'y' : 'ies'} on Map`;
    }

    // Map toggle button
    if (mapToggleBtn) {
        mapToggleBtn.addEventListener('click', () => {
            if (mapPanel.classList.contains('hidden')) {
                if (mapMarkers.length > 0) {
                    mapPanel.classList.remove('hidden');
                    mapPanel.classList.add('slide-in');
                    mapToggleBtn.classList.add('active');
                    setTimeout(() => leafletMap && leafletMap.invalidateSize(), 200);
                } else {
                    // No results yet — flash a hint
                    mapToggleBtn.style.animation = 'shake 0.4s ease';
                    setTimeout(() => mapToggleBtn.style.animation = '', 500);
                }
            } else {
                mapPanel.classList.add('hidden');
                mapToggleBtn.classList.remove('active');
            }
        });
    }

    if (mapCloseBtn) {
        mapCloseBtn.addEventListener('click', () => {
            mapPanel.classList.add('hidden');
            mapToggleBtn.classList.remove('active');
        });
    }

    // --- SPEECH RECOGNITION ---
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    let recognition = null;
    let isRecording = false;

    if (SpeechRecognition) {
        recognition = new SpeechRecognition();
        recognition.continuous = false;
        recognition.interimResults = false;
        recognition.lang = 'en-US';

        recognition.onstart = () => {
            isRecording = true;
            voiceBtn.classList.add('recording');
            recordingStatus.classList.remove('hidden');
        };

        recognition.onresult = (event) => {
            const transcript = event.results[0][0].transcript;
            userInput.value = transcript;
            sendMessage();
        };

        recognition.onerror = (event) => {
            console.error('Speech recognition error:', event.error);
            stopRecording();
        };

        recognition.onend = () => { stopRecording(); };
    }

    function stopRecording() {
        isRecording = false;
        voiceBtn.classList.remove('recording');
        recordingStatus.classList.add('hidden');
    }

    if (voiceBtn && recognition) {
        voiceBtn.addEventListener('click', () => {
            if (isRecording) recognition.stop();
            else recognition.start();
        });
    }

    // Text-to-Speech
    function speakText(text) {
        if ('speechSynthesis' in window) {
            window.speechSynthesis.cancel();
            const utterance = new SpeechSynthesisUtterance(text);
            utterance.rate = 0.9;
            utterance.pitch = 1;
            utterance.volume = 1;
            utterance.lang = 'en-US';
            window.speechSynthesis.speak(utterance);
        }
    }

    if (speakerBtn) {
        speakerBtn.addEventListener('click', () => {
            if (lastBotMessage) speakText(lastBotMessage);
        });
    }

    // --- SEND MESSAGE ---
    async function sendMessage() {
        const text = userInput.value.trim();
        if (!text) return;

        appendMessage(text, 'user-message');
        userInput.value = '';

        // Typing indicator
        const typingDiv = appendTyping();

        try {
            const res = await fetch('/api/chat', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ message: text })
            });
            const data = await res.json();

            typingDiv.remove();
            appendMessage(data.response, 'bot-message');
            lastBotMessage = data.response;

            // Property images
            if (data.property_images && data.property_images.length > 0) {
                appendPropertyImages(data.property_images);
            }

            // Contact card
            if (data.contact_card) {
                appendContactCard(data.contact_card);
            }

            // 🗺️ MAP: render if property locations returned
            if (data.property_locations && data.property_locations.length > 0) {
                renderPropertyMap(data.property_locations);
                appendMapHint(data.property_locations.length);
            }

            // 📅 VISIT CARD: render booking confirmation
            if (data.visit_card) {
                appendVisitCard(data.visit_card);
            }

        } catch (err) {
            typingDiv.remove();
            const errorMsg = "Oops 😅 Something went wrong on my side. Give me a second… or you can try again! 👍";
            appendMessage(errorMsg, 'bot-message');
            lastBotMessage = errorMsg;
        }
    }

    // --- MESSAGE RENDERERS ---
    function appendMessage(text, className) {
        const div = document.createElement('div');
        div.className = `message ${className}`;

        if (className === 'bot-message') {
            let html = text
                .replace(/✅ \*\*Verified Listing\*\*/g, '<span class="verified-badge">VERIFIED</span>')
                .replace(/⚠️ \*Under Verification\*/g, '<span class="unverified-badge">UNDER VERIFICATION</span>')
                .replace(/💡 \*\*Pro Tip from LuxeEstate:\*\*/g, '<div class="pro-tip"><strong>Pro Tip:</strong>')
                .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
                .replace(/\*([^*]+)\*/g, '<em>$1</em>')
                .replace(/\n\n/g, '<br><br>')
                .replace(/\n/g, '<br>');

            if (html.includes('pro-tip')) html += '</div>';
            div.innerHTML = html;
        } else {
            div.textContent = text;
        }

        chatBox.appendChild(div);
        chatBox.scrollTop = chatBox.scrollHeight;
        return div;
    }

    function appendTyping() {
        const div = document.createElement('div');
        div.className = 'message bot-message typing-indicator';
        div.innerHTML = '<span></span><span></span><span></span>';
        chatBox.appendChild(div);
        chatBox.scrollTop = chatBox.scrollHeight;
        return div;
    }

    function appendMapHint(count) {
        const div = document.createElement('div');
        div.className = 'message bot-message map-hint';
        div.innerHTML = `<i class="fa-solid fa-map-location-dot"></i> <strong>${count} location${count > 1 ? 's' : ''} pinned on the map below!</strong> Click the <i class="fa-solid fa-map-location-dot"></i> button above to toggle the map.`;
        chatBox.appendChild(div);
        chatBox.scrollTop = chatBox.scrollHeight;
    }

    function appendContactCard(card) {
        const div = document.createElement('div');
        div.className = 'message bot-message contact-card';
        div.innerHTML = `
            <strong>Agent Details</strong><br>
            <i class="fa-solid fa-user"></i> ${card.agent_name}<br>
            <i class="fa-solid fa-envelope"></i> ${card.agent_email}<br>
            <i class="fa-solid fa-phone"></i> ${card.agent_phone}
        `;
        chatBox.appendChild(div);
        chatBox.scrollTop = chatBox.scrollHeight;
    }

    function appendPropertyImages(images) {
        const div = document.createElement('div');
        div.className = 'message bot-message property-images';

        let html = '<div class="image-gallery">';
        images.slice(0, 3).forEach((img, idx) => {
            html += `<img src="${img}" alt="Property ${idx + 1}" class="property-img" onclick="window.open('${img}', '_blank')">`;
        });
        html += '</div>';

        div.innerHTML = html;
        chatBox.appendChild(div);
        chatBox.scrollTop = chatBox.scrollHeight;
    }

    function appendVisitCard(card) {
        const div = document.createElement('div');
        div.className = 'visit-card';
        div.innerHTML = `
            <div class="visit-card-header">
                <i class="fa-solid fa-calendar-check"></i>
                <span>Visit Confirmed!</span>
            </div>
            <div class="visit-card-body">
                <div class="visit-row">
                    <i class="fa-solid fa-building"></i>
                    <div>
                        <span class="visit-label">Property</span>
                        <span class="visit-value">${card.property}</span>
                    </div>
                </div>
                <div class="visit-row">
                    <i class="fa-solid fa-location-dot"></i>
                    <div>
                        <span class="visit-label">Address</span>
                        <span class="visit-value">${card.address}</span>
                    </div>
                </div>
                <div class="visit-row">
                    <i class="fa-solid fa-clock"></i>
                    <div>
                        <span class="visit-label">Date & Time</span>
                        <span class="visit-value visit-datetime">${card.date_time}</span>
                    </div>
                </div>
                <div class="visit-row">
                    <i class="fa-solid fa-user-tie"></i>
                    <div>
                        <span class="visit-label">Agent</span>
                        <span class="visit-value">${card.agent_name}</span>
                    </div>
                </div>
                <div class="visit-row">
                    <i class="fa-solid fa-phone"></i>
                    <div>
                        <span class="visit-label">Agent Phone</span>
                        <span class="visit-value">${card.agent_phone}</span>
                    </div>
                </div>
            </div>
            <div class="visit-card-footer">
                <i class="fa-solid fa-circle-check"></i> The agent will call you to confirm the visit shortly.
            </div>
        `;
        chatBox.appendChild(div);
        chatBox.scrollTop = chatBox.scrollHeight;
    }

    sendBtn.addEventListener('click', sendMessage);
    userInput.addEventListener('keypress', (e) => {
        if (e.key === 'Enter') sendMessage();
    });
});
