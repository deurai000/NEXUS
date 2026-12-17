(() => {
  const key = "nexus.weatherCity";
  let city;
  try {
    city = JSON.parse(localStorage.getItem(key));
  } catch {}
  async function get(url) {
    const response = await fetch(url, {
      credentials: "omit",
      referrerPolicy: "no-referrer",
      signal: AbortSignal.timeout(8000),
    });
    if (!response.ok) throw Error();
    return response.json();
  }
  if (page === "settings") {
    const status = $("#place"),
      results = $("#results");
    function select(place) {
      try {
        if (place) localStorage.setItem(key, JSON.stringify(place));
        else localStorage.removeItem(key);
        status.textContent = place
          ? "Weather for " + place.label
          : "No city selected";
        results.replaceChildren();
      } catch {
        status.textContent = "Device storage unavailable";
      }
    }
    status.textContent = city
      ? "Weather for " + city.label
      : "No city selected";
    $("#forget").onclick = () => select(null);
    $("#locationForm").onsubmit = async (e) => {
      e.preventDefault();
      results.replaceChildren();
      status.textContent = "Searching…";
      try {
        const data = await get(
          "https://geocoding-api.open-meteo.com/v1/search?count=5&name=" +
            encodeURIComponent($("#city").value.trim()),
        );
        status.textContent = data.results?.length
          ? "Choose a location"
          : "No matching cities";
        for (const {
          name,
          admin1,
          country,
          latitude,
          longitude,
        } of data.results || []) {
          const button = document.createElement("button");
          const label = [
            ...new Set([name, admin1, country].filter(Boolean)),
          ].join(", ");
          button.textContent = label;
          button.onclick = () => select({ label, name, latitude, longitude });
          results.append(button);
        }
      } catch {
        status.textContent = "City search unavailable. Try again later.";
      }
    };
    return;
  }
  const date = new Intl.DateTimeFormat("en-US", {
    weekday: "long",
    month: "long",
    day: "numeric",
    year: "numeric",
  });
  const time = new Intl.DateTimeFormat("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  });
  let timer;
  function tick() {
    clearTimeout(timer);
    if (document.hidden) return;
    const now = new Date();
    $("#clock").textContent = time.format(now);
    $("#date").textContent = date.format(now);
    timer = setTimeout(tick, 60020 - (Date.now() % 60000));
  }
  function condition(code, day) {
    if (code === 0) return day ? "Sunny" : "Clear";
    if (code < 3) return "Partly cloudy";
    if (code === 3) return "Overcast";
    if (code < 50) return "Fog";
    if (code < 60) return "Drizzle";
    if (code < 70) return "Rain";
    if (code < 80 || code === 85 || code === 86) return "Snow";
    return code < 90 ? "Showers" : "Thunderstorms";
  }
  let next = 0;
  async function weather() {
    if (!city || document.hidden || Date.now() < next) return;
    next = Date.now() + 900000;
    const el = $("#weather");
    el.textContent = city.name + " · Updating…";
    try {
      const query = new URLSearchParams({
        latitude: city.latitude,
        longitude: city.longitude,
        current: "temperature_2m,weather_code,is_day",
      });
      const { current: c } = await get(
        "https://api.open-meteo.com/v1/forecast?" + query,
      );
      if (
        !Number.isFinite(c.temperature_2m) ||
        !Number.isFinite(c.weather_code)
      )
        throw Error();
      el.textContent =
        city.name +
        " · " +
        Math.round(c.temperature_2m) +
        "°C · " +
        condition(c.weather_code, c.is_day);
    } catch {
      el.textContent = city.name + " · Weather unavailable";
      next = Date.now() + 60000;
    }
  }
  document.addEventListener("visibilitychange", () => {
    tick();
    weather();
  });
  window.addEventListener("pageshow", (e) => {
    if (e.persisted) location.reload();
  });
  setInterval(weather, 60000);
  tick();
  weather();
})();
