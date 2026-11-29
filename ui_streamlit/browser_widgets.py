from __future__ import annotations

import json
import streamlit.components.v1 as components


def speak_browser_tts(text: str, lang: str) -> None:
    """Trigger Web Speech API synthesis in the user's browser for spoken assistant replies."""
    bcp47 = "hi-IN" if lang in ("hi", "hinglish") else "en-IN"
    safe_text = json.dumps(text)
    components.html(
        f"""
        <script>
        try {{
          if ('speechSynthesis' in window) {{
            window.speechSynthesis.cancel();
            const u = new SpeechSynthesisUtterance({safe_text});
            u.lang = "{bcp47}";
            u.rate = 1.02;
            window.speechSynthesis.speak(u);
          }}
        }} catch (e) {{}}
        </script>
        """,
        height=0,
    )


def render_voice_mic_widget() -> None:
    """Render Web Speech API microphone control that captures spoken EN/HI/Hinglish queries."""
    components.html(
        """
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;
                    font-family:system-ui,-apple-system,sans-serif;">
          <button id="micBtn" type="button" aria-label="Speak question using microphone" style="
            background:#0f172a;color:#ffffff;border:none;border-radius:8px;
            padding:6px 12px;font-size:12.5px;font-weight:600;cursor:pointer;
            display:inline-flex;align-items:center;gap:6px;
          ">
            🎙️ Speak Question (Voice)
          </button>
          <span id="micStatus" role="status" aria-live="polite" style="font-size:12px;color:#475569;"></span>
        </div>
        <script>
          const micBtn = document.getElementById('micBtn');
          const micStatus = document.getElementById('micStatus');
          const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
          if (!SpeechRec) {
            micBtn.style.display = 'none';
            micStatus.textContent = 'Type your question below (Voice Mic works in Chrome/Edge).';
          } else {
            micBtn.addEventListener('click', () => {
              const rec = new SpeechRec();
              rec.lang = 'en-IN';
              rec.interimResults = false;
              rec.maxAlternatives = 1;
              micBtn.disabled = true;
              micBtn.textContent = '🔴 Listening...';
              micStatus.textContent = 'Speak in English, Hindi, or Hinglish...';
              rec.onresult = (event) => {
                const transcript = event.results?.[0]?.[0]?.transcript || '';
                if (!transcript) return;
                micStatus.textContent = 'Heard: "' + transcript + '"';
                try {
                  const u = new URL(window.parent.location.href);
                  u.searchParams.set('voice_q', transcript);
                  window.parent.location.assign(u.toString());
                  return;
                } catch (e) {}
                try {
                  const u = new URL(window.top.location.href);
                  u.searchParams.set('voice_q', transcript);
                  window.top.location.assign(u.toString());
                } catch (e) {}
              };
              rec.onerror = () => {
                micBtn.disabled = false;
                micBtn.textContent = '🎙️ Speak Question (Voice)';
                micStatus.textContent = 'Mic error or permission denied — type below instead.';
              };
              rec.onend = () => {
                micBtn.disabled = false;
                micBtn.textContent = '🎙️ Speak Question (Voice)';
              };
              rec.start();
            });
          }
        </script>
        """,
        height=40,
    )


def render_gps_locator_button() -> None:
    """Render browser GPS geolocation button with automatic IP-city fallback."""
    components.html(
        """
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;
                    font-family:system-ui,-apple-system,sans-serif;">
          <button id="gpsBtn" type="button" aria-label="Detect my live GPS location" style="
            background:#0d9488;color:#ffffff;border:none;border-radius:8px;
            padding:8px 14px;font-size:13.5px;font-weight:600;cursor:pointer;
            display:inline-flex;align-items:center;gap:6px;box-shadow:0 1px 2px rgba(0,0,0,0.08);
          ">
            📍 Use My Live GPS Location
          </button>
          <span id="gpsStatus" role="status" aria-live="polite" style="font-size:12.5px;color:#475569;"></span>
        </div>
        <script>
          const btn = document.getElementById('gpsBtn');
          const status = document.getElementById('gpsStatus');

          function applyCoords(lat, lon, src) {
            const latStr = Number(lat).toFixed(4);
            const lonStr = Number(lon).toFixed(4);
            try {
              const u = new URL(window.parent.location.href);
              u.searchParams.set('lat', latStr);
              u.searchParams.set('lon', lonStr);
              u.searchParams.set('locsrc', src);
              window.parent.location.assign(u.toString());
              return;
            } catch (e) {}
            try {
              const u = new URL(window.top.location.href);
              u.searchParams.set('lat', latStr);
              u.searchParams.set('lon', lonStr);
              u.searchParams.set('locsrc', src);
              window.top.location.assign(u.toString());
              return;
            } catch (e) {}
            const fallbackHref =
              '?lat=' + encodeURIComponent(latStr) +
              '&lon=' + encodeURIComponent(lonStr) +
              '&locsrc=' + encodeURIComponent(src);
            status.innerHTML =
              '<a target="_top" href="' + fallbackHref +
              '" style="color:#0d9488;font-weight:600;">Click to load detected location →</a>';
          }

          async function fallbackIpLocation() {
            status.textContent = 'GPS unavailable in frame — checking browser IP city...';
            try {
              const resp = await fetch('https://get.geojs.io/v1/ip/geo.json');
              const d = await resp.json();
              if (d && d.latitude && d.longitude) {
                status.textContent = 'Detected ' + (d.city || 'your area') + ' — loading live AQI...';
                applyCoords(d.latitude, d.longitude, 'ip');
                return;
              }
            } catch (err) {}
            status.textContent = 'Could not auto-detect. Use city search or quick-city buttons.';
            btn.disabled = false;
          }

          btn.addEventListener('click', () => {
            btn.disabled = true;
            status.textContent = 'Requesting browser GPS...';
            if (!('geolocation' in navigator)) {
              fallbackIpLocation();
              return;
            }
            navigator.geolocation.getCurrentPosition(
              (pos) => {
                status.textContent = 'GPS locked — fetching live 24h AQI...';
                applyCoords(pos.coords.latitude, pos.coords.longitude, 'gps');
              },
              () => {
                fallbackIpLocation();
              },
              { enableHighAccuracy: false, timeout: 6000, maximumAge: 300000 }
            );
          });
        </script>
        """,
        height=44,
    )
