let map;
let rainChart;
let waterChart;
let aqChart;
let currentMarker = null;
let lastForecast = null; // store forecast for hourly/daily/monthly panel

document.addEventListener("DOMContentLoaded", () => {
  initMap();
  initCharts();
  initChat();
  initLocateButton();
  initForecastTabs();
});

// -------- MAP --------
function initMap() {
  map = L.map("map").setView([20, 0], 2);

  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 18,
    attribution: "© OpenStreetMap"
  }).addTo(map);

  map.on("click", async (e) => {
    const { lat, lng } = e.latlng;
    setMarker(lat, lng);
    await fetchLocationData(lat, lng);
  });
}

function setMarker(lat, lon) {
  if (currentMarker) {
    currentMarker.setLatLng([lat, lon]);
  } else {
    currentMarker = L.marker([lat, lon]).addTo(map);
  }
}

// -------- "MY LOCATION" --------
function initLocateButton() {
  const panel = document.querySelector(".map-panel");
  if (!panel || !navigator.geolocation) return;

  const btn = document.createElement("button");
  btn.id = "locate-btn";
  btn.textContent = "📍 My Location";

  btn.addEventListener("click", () => {
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const { latitude, longitude } = pos.coords;
        map.setView([latitude, longitude], 10);
        setMarker(latitude, longitude);
        fetchLocationData(latitude, longitude);
      },
      (err) => {
        alert("Unable to get your location: " + err.message);
      }
    );
  });

  panel.appendChild(btn);
}

// -------- CHARTS --------
function initCharts() {
  const rainCtx = document.getElementById("rainChart").getContext("2d");
  rainChart = new Chart(rainCtx, {
    type: "bar",
    data: {
      labels: [],
      datasets: [
        {
          label: "Rain (mm)",
          data: [],
          yAxisID: "y1",
          type: "bar"
        },
        {
          label: "Temp (°C)",
          data: [],
          yAxisID: "y2",
          type: "line",
          borderWidth: 2,
          tension: 0.3
        },
        {
          label: "Rain probability (%)",
          data: [],
          yAxisID: "y3",
          type: "line",
          borderWidth: 1.5,
          borderDash: [4, 3],
          tension: 0.3
        }
      ]
    },
    options: {
      responsive: true,
      interaction: { mode: "index", intersect: false },
      scales: {
        x: {
          ticks: { autoSkip: true, maxTicksLimit: 6 }
        },
        y1: {
          position: "left",
          title: { display: true, text: "Rain (mm)" }
        },
        y2: {
          position: "right",
          grid: { drawOnChartArea: false },
          title: { display: true, text: "Temp (°C)" }
        },
        y3: {
          position: "right",
          grid: { drawOnChartArea: false },
          offset: true,
          min: 0,
          max: 100,
          title: { display: true, text: "Rain probability (%)" }
        }
      }
    }
  });

  const waterCtx = document.getElementById("waterChart").getContext("2d");
  waterChart = new Chart(waterCtx, {
    type: "doughnut",
    data: {
      labels: [],
      datasets: [
        {
          label: "Water usage",
          data: []
        }
      ]
    },
    options: {
      responsive: true
    }
  });

  const aqCtx = document.getElementById("aqChart").getContext("2d");
  aqChart = new Chart(aqCtx, {
    type: "bar",
    data: {
      labels: [],
      datasets: [
        {
          label: "AQI",
          type: "bar",
          data: [],
          yAxisID: "yAqi"
        },
        {
          label: "PM2.5 (µg/m³)",
          type: "line",
          data: [],
          yAxisID: "yPm",
          borderWidth: 2,
          tension: 0.3
        },
        {
          label: "PM10 (µg/m³)",
          type: "line",
          data: [],
          yAxisID: "yPm",
          borderWidth: 2,
          borderDash: [4, 3],
          tension: 0.3
        }
      ]
    },
    options: {
      responsive: true,
      interaction: { mode: "index", intersect: false },
      scales: {
        x: {
          ticks: { autoSkip: true, maxTicksLimit: 6 }
        },
        yAqi: {
          position: "left",
          min: 0,
          max: 5,
          ticks: { stepSize: 1 },
          title: { display: true, text: "AQI (1–5)" }
        },
        yPm: {
          position: "right",
          grid: { drawOnChartArea: false },
          title: { display: true, text: "PM (µg/m³)" }
        }
      }
    }
  });
}

// -------- DATA FETCH --------
async function fetchLocationData(lat, lon) {
  try {
    const wRes = await fetch(`/api/weather?lat=${lat}&lon=${lon}`);
    const wJson = await wRes.json();

    if (wJson.error) {
      alert(wJson.error);
      return;
    }

    updateWeatherUI(wJson);

    const waterRes = await fetch(`/api/water_resources?lat=${lat}&lon=${lon}`);
    const waterJson = await waterRes.json();
    updateWaterUI(waterJson);

    const aqRes = await fetch(`/api/air_forecast?lat=${lat}&lon=${lon}`);
    const aqJson = await aqRes.json();
    updateAQForecastUI(aqJson.forecast || []);
  } catch (err) {
    console.error(err);
    alert("Failed to load data");
  }
}

function formatTimeFromUnix(dt) {
  const d = new Date(dt * 1000);
  return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function formatDayFromUnix(dt) {
  const d = new Date(dt * 1000);
  return d.toLocaleDateString([], { weekday: "short" });
}

function classifyUv(uv) {
  if (uv < 3) return "Low";
  if (uv < 6) return "Moderate";
  if (uv < 8) return "High";
  if (uv < 11) return "Very high";
  return "Extreme";
}

function applyWaterStatusBadge(status) {
  const el = document.getElementById("water-status-badge");
  if (!el) return;

  el.classList.remove("badge-green", "badge-amber", "badge-red");
  el.textContent = status || "Unknown";

  const s = (status || "").toLowerCase();
  if (s.includes("low")) {
    el.classList.add("badge-amber");
  } else if (s.includes("heavy")) {
    el.classList.add("badge-red");
  } else if (s.includes("normal")) {
    el.classList.add("badge-green");
  }
}

function updateWeatherUI(data) {
  const current = data.current || {};
  const forecast = data.forecast || {};
  const air = data.air_quality || {};

  lastForecast = forecast; // store for forecast panel

  document.getElementById("loc-name").textContent =
    current.location?.name || "Unknown";
  document.getElementById("loc-country").textContent =
    current.location?.country || "";

  document.getElementById("temp").textContent =
    current.temp != null ? current.temp.toFixed(1) : "–";
  document.getElementById("humidity").textContent =
    current.humidity != null ? current.humidity : "–";
  document.getElementById("wind").textContent =
    current.wind_speed != null ? current.wind_speed : "–";

  // AQI + interpreted status
  const aqiVal = air.aqi;
  document.getElementById("aqi").textContent =
    aqiVal != null ? aqiVal : "–";

  let aqiStatus = "–";
  if (aqiVal != null) {
    if (aqiVal === 1) aqiStatus = "Good";
    else if (aqiVal === 2) aqiStatus = "Fair";
    else if (aqiVal === 3) aqiStatus = "Moderate";
    else if (aqiVal === 4) aqiStatus = "Poor";
    else if (aqiVal === 5) aqiStatus = "Very poor";
  }
  const aqiStatusEl = document.getElementById("aqi-status");
  if (aqiStatusEl) aqiStatusEl.textContent = aqiStatus;

  // UV + category from live forecast
  const uvVal = forecast.current_uv;
  document.getElementById("uv").textContent =
    uvVal != null ? uvVal : "–";

  const uvStatusEl = document.getElementById("uv-status");
  if (uvStatusEl) {
    uvStatusEl.textContent =
      uvVal != null ? classifyUv(uvVal) : "Not available";
  }

  document.getElementById("next-hour-rain").textContent =
    forecast.next_hour_rain_mm != null
      ? forecast.next_hour_rain_mm.toFixed(1)
      : "–";

  // Charts: rainfall + temp + rain probability next 24h (live from forecast)
  const rainData = forecast.next_24h_rain || [];
  const tempData = forecast.hourly_temps || [];

  const source = tempData.length ? tempData : rainData;
  const labels = source.map((p) => formatTimeFromUnix(p.dt));

  // simple probability estimate based on rain intensity (0–100%)
  const probData = rainData.map((r) => {
    const mm = r && typeof r.rain_mm === "number" ? r.rain_mm : 0;
    return Math.min(mm * 25, 100); // 0mm=0%, 4mm+=100%
  });

  rainChart.data.labels = labels;
  rainChart.data.datasets[0].data = rainData.map((r) => r.rain_mm || 0);
  rainChart.data.datasets[1].data = tempData.map((t) =>
    t.temp != null ? t.temp : null
  );
  rainChart.data.datasets[2].data = probData;
  rainChart.update();

  // refresh forecast table with latest forecast
  renderHourlyForecast();
}

function updateWaterUI(data) {
  const water = data.water || {};
  const sectors = water.sectors || [];

  waterChart.data.labels = sectors.map((s) => s.sector);
  waterChart.data.datasets[0].data = sectors.map((s) => s.usage_percent);
  waterChart.update();

  applyWaterStatusBadge(water.status || "Unknown");

  const riskEl = document.getElementById("water-risk");
  if (riskEl) riskEl.textContent = water.risk || "–";

  // live 24h rain total from backend forecast
  const rain24 = data.total_rain_24h_mm;
  const rainEl = document.getElementById("water-rain-24h");
  if (rainEl) {
    rainEl.textContent =
      typeof rain24 === "number" ? rain24.toFixed(1) : "–";
  }

  const qualityEl = document.getElementById("water-quality");
  if (qualityEl) {
    const q = water.quality || {};
    qualityEl.textContent = q.status
      ? `${q.status} – ${q.details || ""}`
      : "–";
  }

  const adviceEl = document.getElementById("water-advice");
  if (adviceEl) {
    const status = (water.status || "").toLowerCase();
    if (status.includes("low")) {
      adviceEl.textContent =
        "Prioritise essential use, fix leaks, avoid non-critical irrigation.";
    } else if (status.includes("heavy")) {
      adviceEl.textContent =
        "Prepare drainage, protect crops, avoid contamination of surface water.";
    } else {
      adviceEl.textContent = "Normal supply – maintain balanced, efficient usage.";
    }
  }
}

function updateAQForecastUI(list) {
  if (!Array.isArray(list) || list.length === 0) {
    aqChart.data.labels = [];
    aqChart.data.datasets.forEach((d) => (d.data = []));
    aqChart.update();
    return;
  }

  aqChart.data.labels = list.map((p) => formatTimeFromUnix(p.dt));
  aqChart.data.datasets[0].data = list.map((p) =>
    typeof p.aqi === "number" ? p.aqi : null
  );
  aqChart.data.datasets[1].data = list.map((p) =>
    typeof p.pm2_5 === "number" ? p.pm2_5 : null
  );
  aqChart.data.datasets[2].data = list.map((p) =>
    typeof p.pm10 === "number" ? p.pm10 : null
  );
  aqChart.update();
}

// -------- FORECAST TABS (Hourly / Daily / Monthly) --------
function initForecastTabs() {
  const btnH = document.getElementById("btn-hourly");
  const btnD = document.getElementById("btn-daily");
  const btnM = document.getElementById("btn-monthly");

  btnH.addEventListener("click", () => {
    setActiveTab(btnH);
    renderHourlyForecast();
  });
  btnD.addEventListener("click", () => {
    setActiveTab(btnD);
    renderDailyForecast();
  });
  btnM.addEventListener("click", () => {
    setActiveTab(btnM);
    renderMonthlyForecast();
  });
}

function setActiveTab(btn) {
  document
    .querySelectorAll(".forecast-tabs .tab")
    .forEach((b) => b.classList.remove("active"));
  btn.classList.add("active");
}

// ---- Structured forecast renderers ----
function renderHourlyForecast() {
  const container = document.getElementById("forecast-list");
  container.innerHTML = "";

  if (!lastForecast || !Array.isArray(lastForecast.hourly_temps)) {
    container.textContent = "No hourly forecast loaded. Click on the map first.";
    return;
  }

  const rainByDt = {};
  (lastForecast.next_24h_rain || []).forEach((r) => {
    if (r && r.dt != null) {
      rainByDt[r.dt] = r.rain_mm || 0;
    }
  });

  const rows = lastForecast.hourly_temps.slice(0, 12).map((h) => {
    if (!h) return "";
    const time = formatTimeFromUnix(h.dt);
    const temp =
      h.temp != null ? `${h.temp.toFixed(1)} °C` : "–";
    const rainVal = rainByDt[h.dt] != null ? rainByDt[h.dt] : 0;
    const rain = `${rainVal.toFixed(2)} mm`;
    return `<tr>
      <td>${time}</td>
      <td>${temp}</td>
      <td>${rain}</td>
    </tr>`;
  });

  container.innerHTML = `
    <table class="forecast-table">
      <thead>
        <tr>
          <th>Time</th>
          <th>Temp (°C)</th>
          <th>Rain (mm)</th>
        </tr>
      </thead>
      <tbody>
        ${rows.join("")}
      </tbody>
    </table>
  `;
}

function renderDailyForecast() {
  const container = document.getElementById("forecast-list");
  container.innerHTML = "";

  if (!lastForecast || !Array.isArray(lastForecast.daily)) {
    container.textContent = "No daily forecast loaded. Click on the map first.";
    return;
  }

  const rows = lastForecast.daily.map((d) => {
    if (!d) return "";
    const day = formatDayFromUnix(d.dt);
    const min =
      d.temp_min != null ? `${d.temp_min.toFixed(1)} °C` : "–";
    const max =
      d.temp_max != null ? `${d.temp_max.toFixed(1)} °C` : "–";
    const rain =
      d.rain_mm != null ? `${d.rain_mm.toFixed(1)} mm` : "–";
    return `<tr>
      <td>${day}</td>
      <td>${min} – ${max}</td>
      <td>${rain}</td>
    </tr>`;
  });

  container.innerHTML = `
    <table class="forecast-table">
      <thead>
        <tr>
          <th>Day</th>
          <th>Temp Range</th>
          <th>Rain (mm)</th>
        </tr>
      </thead>
      <tbody>
        ${rows.join("")}
      </tbody>
    </table>
  `;
}

function renderMonthlyForecast() {
  const container = document.getElementById("forecast-list");
  container.innerHTML = "";

  if (
    !lastForecast ||
    !Array.isArray(lastForecast.daily) ||
    lastForecast.daily.length === 0
  ) {
    container.textContent = "No forecast loaded. Click on the map first.";
    return;
  }

  const days = lastForecast.daily;
  const validTemps = days.filter(
    (d) => d && d.temp_min != null && d.temp_max != null
  );

  let avgMin = null;
  let avgMax = null;
  let totalRain = 0;

  if (validTemps.length > 0) {
    avgMin =
      validTemps.reduce((sum, d) => sum + d.temp_min, 0) / validTemps.length;
    avgMax =
      validTemps.reduce((sum, d) => sum + d.temp_max, 0) / validTemps.length;
  }

  days.forEach((d) => {
    if (d && d.rain_mm != null) totalRain += d.rain_mm;
  });

  const summaryParts = [];
  summaryParts.push(
    "Exact 30-day monthly forecast is not available from the live API."
  );
  if (avgMin != null && avgMax != null) {
    summaryParts.push(
      `Next 7-day average temperature is about ${avgMin.toFixed(
        1
      )}–${avgMax.toFixed(1)} °C.`
    );
  }
  summaryParts.push(
    `Total expected rainfall over the next 7 days is ~${totalRain.toFixed(
      1
    )} mm.`
  );

  const rows = days.map((d) => {
    if (!d) return "";
    const day = formatDayFromUnix(d.dt);
    const min =
      d.temp_min != null ? `${d.temp_min.toFixed(1)} °C` : "–";
    const max =
      d.temp_max != null ? `${d.temp_max.toFixed(1)} °C` : "–";
    const rain =
      d.rain_mm != null ? `${d.rain_mm.toFixed(1)} mm` : "–";
    return `<tr>
      <td>${day}</td>
      <td>${min} – ${max}</td>
      <td>${rain}</td>
    </tr>`;
  });

  container.innerHTML = `
    <div class="forecast-summary">
      ${summaryParts.join(" ")}
    </div>
    <table class="forecast-table">
      <thead>
        <tr>
          <th>Day</th>
          <th>Temp Range</th>
          <th>Rain (mm)</th>
        </tr>
      </thead>
      <tbody>
        ${rows.join("")}
      </tbody>
    </table>
  `;
}

// -------- AI ASSISTANT --------
function initChat() {
  const input = document.getElementById("chat-input");
  const sendBtn = document.getElementById("chat-send");

  sendBtn.addEventListener("click", () => {
    sendMessage();
  });

  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      sendMessage();
    }
  });
}

async function sendMessage() {
  const input = document.getElementById("chat-input");
  const text = input.value.trim();
  if (!text) return;

  appendChat("user", text);
  input.value = "";

  try {
    const res = await fetch("/api/assistant", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: text })
    });
    const json = await res.json();
    appendChat("bot", json.answer || "No reply.");
  } catch (err) {
    console.error(err);
    appendChat("bot", "Error contacting assistant.");
  }
}

function appendChat(who, text) {
  const win = document.getElementById("chat-window");
  const div = document.createElement("div");
  div.className = `chat-message ${who}`;
  div.textContent = text;
  win.appendChild(div);
  win.scrollTop = win.scrollHeight;
}
