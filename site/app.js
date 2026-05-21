const DATA = window.STORES_MAP_DATA;
const storesById = new Map(DATA.stores.map((store) => [store.id, store]));

const state = {
  keyword: "",
  areas: new Set(DATA.filters.areas),
  categories: new Set(DATA.filters.categories),
  payments: new Set(DATA.filters.payments),
  percents: new Set(DATA.filters.percents),
  address: null,
};

const map = L.map("map", {
  zoomControl: true,
  preferCanvas: true,
}).setView([35.571, 139.373], 12);

L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19,
  attribution: "&copy; OpenStreetMap contributors",
}).addTo(map);

const markerLayer = L.markerClusterGroup({
  showCoverageOnHover: false,
  maxClusterRadius: 46,
});
markerLayer.addTo(map);

const elements = {
  keyword: document.getElementById("keyword"),
  visibleCount: document.getElementById("visibleCount"),
  selectedAddress: document.getElementById("selectedAddress"),
  storeList: document.getElementById("storeList"),
  clearAddressButton: document.getElementById("clearAddressButton"),
  resetButton: document.getElementById("resetButton"),
};

function makeButton(label, value, group, active = true) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = `filter-chip${active ? " active" : ""}`;
  button.textContent = label;
  button.dataset.value = value;
  button.addEventListener("click", () => {
    if (state[group].has(value)) {
      state[group].delete(value);
      button.classList.remove("active");
    } else {
      state[group].add(value);
      button.classList.add("active");
    }
    render();
  });
  return button;
}

function buildFilters() {
  const areaBox = document.getElementById("areaFilters");
  const categoryBox = document.getElementById("categoryFilters");
  const paymentBox = document.getElementById("paymentFilters");
  const percentBox = document.getElementById("percentFilters");

  DATA.filters.areas.forEach((area) => areaBox.append(makeButton(area, area, "areas")));
  DATA.filters.categories.forEach((category) => {
    categoryBox.append(makeButton(category, category, "categories"));
  });
  DATA.filters.payments.forEach((payment) => paymentBox.append(makeButton(payment, payment, "payments")));
  DATA.filters.percents.forEach((percent) => percentBox.append(makeButton(percent, percent, "percents")));
}

function matchesStore(store) {
  if (!state.areas.has(store.area)) return false;
  if (!state.categories.has(store.category)) return false;
  if (!state.percents.has(store.percent)) return false;
  if (state.address && store.address !== state.address) return false;
  if (![...state.payments].some((payment) => store.payments.includes(payment))) return false;
  if (state.keyword && !store.search.includes(state.keyword)) return false;
  return true;
}

function filteredStores() {
  return DATA.stores.filter(matchesStore);
}

function filteredLocations(visibleIds) {
  return DATA.locations
    .map((location) => {
      const ids = location.storeIds.filter((id) => visibleIds.has(id));
      return ids.length ? { ...location, visibleStoreIds: ids, visibleCount: ids.length } : null;
    })
    .filter(Boolean);
}

function markerHtml(count) {
  return `<div class="area-marker">${count}</div>`;
}

function renderMarkers(locations) {
  markerLayer.clearLayers();
  const bounds = [];

  locations.forEach((location) => {
    const marker = L.marker([location.lat, location.lng], {
      icon: L.divIcon({
        className: "",
        html: markerHtml(location.visibleCount),
        iconSize: [42, 42],
        iconAnchor: [21, 21],
      }),
    });

    const popup = document.createElement("div");
    popup.innerHTML = `
      <p class="popup-title">${escapeHtml(location.address)}</p>
      <p class="popup-sub">${location.visibleCount}件 / ${escapeHtml(location.topCategory)}中心<br>${escapeHtml(location.percentSummary)}</p>
    `;
    const button = document.createElement("button");
    button.type = "button";
    button.className = "popup-button";
    button.textContent = "この町名で絞る";
    button.addEventListener("click", () => {
      state.address = location.address;
      render();
    });
    popup.append(button);
    marker.bindPopup(popup);
    markerLayer.addLayer(marker);
    bounds.push([location.lat, location.lng]);
  });

  if (bounds.length) {
    map.fitBounds(bounds, { padding: [28, 28], maxZoom: state.address ? 15 : 13 });
  }
}

function renderList(stores) {
  const limited = stores.slice(0, 300);
  elements.storeList.innerHTML = "";

  if (!stores.length) {
    elements.storeList.innerHTML = '<p class="empty">条件に一致する店舗がありません。</p>';
    return;
  }

  limited.forEach((store) => {
    const item = document.createElement("article");
    item.className = "store-item";
    item.innerHTML = `
      <h2>${escapeHtml(store.name)}</h2>
      <div class="store-meta">
        <span>${escapeHtml(store.area)}</span>
        <span>${escapeHtml(store.category)}</span>
        <span>${escapeHtml(store.percent)}</span>
        <span>${escapeHtml(store.payments.join(" / "))}</span>
      </div>
      <p class="store-address">${escapeHtml(store.address)}</p>
      <div class="store-actions">
        <button type="button" data-address="${escapeHtml(store.address)}">町名で絞る</button>
        <a href="${googleMapsUrl(store)}" target="_blank" rel="noopener">Google Maps</a>
      </div>
    `;
    item.querySelector("button").addEventListener("click", () => {
      state.address = store.address;
      render();
    });
    elements.storeList.append(item);
  });

  if (stores.length > limited.length) {
    const note = document.createElement("p");
    note.className = "empty";
    note.textContent = `表示は先頭${limited.length}件までです。条件を絞ると続きも探しやすくなります。`;
    elements.storeList.append(note);
  }
}

function googleMapsUrl(store) {
  const query = encodeURIComponent(`${store.name} ${store.address}`);
  return `https://www.google.com/maps/search/?api=1&query=${query}`;
}

function render() {
  const stores = filteredStores();
  const ids = new Set(stores.map((store) => store.id));
  const locations = filteredLocations(ids);

  elements.visibleCount.textContent = stores.length.toLocaleString("ja-JP");
  elements.selectedAddress.textContent = state.address || "すべて";
  elements.clearAddressButton.disabled = !state.address;

  renderMarkers(locations);
  renderList(stores);
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (char) => {
    const entities = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
    return entities[char];
  });
}

function resetAll() {
  state.keyword = "";
  state.areas = new Set(DATA.filters.areas);
  state.categories = new Set(DATA.filters.categories);
  state.payments = new Set(DATA.filters.payments);
  state.percents = new Set(DATA.filters.percents);
  state.address = null;
  elements.keyword.value = "";
  document.querySelectorAll(".filter-chip").forEach((button) => button.classList.add("active"));
  render();
}

elements.keyword.addEventListener("input", (event) => {
  state.keyword = event.target.value.trim().toLowerCase();
  render();
});

elements.clearAddressButton.addEventListener("click", () => {
  state.address = null;
  render();
});

elements.resetButton.addEventListener("click", resetAll);

buildFilters();
render();
