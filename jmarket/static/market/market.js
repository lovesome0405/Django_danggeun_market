(() => {
  "use strict";
  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => [
    ...root.querySelectorAll(selector),
  ];
  let toastTimer;
  function toast(message) {
    const el = $("[data-toast]");
    if (!el) return;
    clearTimeout(toastTimer);
    el.textContent = message;
    el.hidden = false;
    toastTimer = setTimeout(() => {
      el.hidden = true;
    }, 3800);
  }
  $$("[data-toggle-password]").forEach((button) => {
    button.addEventListener("click", () => {
      const input = document.getElementById(button.dataset.togglePassword);
      if (!input) return;
      const show = input.type === "password";
      input.type = show ? "text" : "password";
      button.setAttribute("aria-pressed", String(show));
      button.setAttribute(
        "aria-label",
        `${input.name === "password2" ? "비밀번호 확인" : "비밀번호"} ${show ? "숨기기" : "표시"}`,
      );
    });
  });
  const fieldSettings = {
    id_username: ["아이디를 입력해 주세요", "username"],
    id_name: ["이름을 입력해 주세요", "name"],
    id_birth_date: ["", "bday"],
    id_phone: ["010-1234-5678", "tel"],
    id_password1: ["안전한 비밀번호를 입력해 주세요", "new-password"],
    id_password2: ["비밀번호를 한 번 더 입력해 주세요", "new-password"],
  };
  Object.entries(fieldSettings).forEach(([id, [placeholder, autocomplete]]) => {
    const input = document.getElementById(id);
    if (!input) return;
    input.placeholder = placeholder;
    input.autocomplete = autocomplete;
    if (id === "id_phone") input.inputMode = "tel";
    const error = $(`#${id}_error`);
    if (error)
      input.setAttribute(
        "aria-describedby",
        [input.getAttribute("aria-describedby"), error.id]
          .filter(Boolean)
          .join(" "),
      );
  });
  const grid = $("[data-product-grid]");
  if (!grid) return;
  const products = $$("[data-product]", grid);
  const knownKeys = new Set(products.map((card) => card.dataset.key));
  const storageKey = "poly-market-sample-favorites";
  let favorites = new Set();
  try {
    const saved = JSON.parse(localStorage.getItem(storageKey) || "[]");
    if (Array.isArray(saved))
      favorites = new Set(saved.filter((key) => knownKeys.has(key)));
  } catch (_) {
    /* Browser storage can be unavailable. The page still works. */
  }
  let activeFilter = "all";
  let query = "";
  let previewCard = null;
  const search = $("#market-search");
  const dialog = $("[data-product-dialog]");
  const dialogFavorite = $("[data-dialog-favorite]");
  const sectionTitle = $("#products-title");
  function updateFavoriteButtons() {
    products.forEach((card) => {
      const selected = favorites.has(card.dataset.key);
      const button = $("[data-favorite]", card);
      button.setAttribute("aria-pressed", String(selected));
      button.setAttribute(
        "aria-label",
        `${card.dataset.title} 관심 상품${selected ? "에서 빼기" : "에 담기"}`,
      );
    });
    $$("[data-favorite-count]").forEach((el) => {
      el.textContent = favorites.size;
      if (el.classList.contains("favorite-count"))
        el.hidden = favorites.size === 0;
    });
    if (previewCard && dialogFavorite) {
      const selected = favorites.has(previewCard.dataset.key);
      $("span", dialogFavorite).textContent = selected
        ? "관심 상품에서 빼기"
        : "관심 상품에 담기";
      dialogFavorite.setAttribute("aria-pressed", String(selected));
    }
  }
  function render() {
    let visible = 0;
    products.forEach((card) => {
      const categoryMatches =
        activeFilter === "all" ||
        (activeFilter === "favorites"
          ? favorites.has(card.dataset.key)
          : card.dataset.categoryName === activeFilter);
      const searchable =
        `${card.dataset.title} ${card.dataset.categoryName} ${card.dataset.location}`
          .normalize("NFKC")
          .toLocaleLowerCase();
      card.hidden = !(categoryMatches && searchable.includes(query));
      if (!card.hidden) visible++;
    });
    $$("[data-filter]").forEach((button) => {
      const selected = button.dataset.filter === activeFilter;
      button.classList.toggle("active", selected);
      button.setAttribute("aria-pressed", String(selected));
    });
    $$("[data-category]").forEach((button) =>
      button.setAttribute(
        "aria-pressed",
        String(button.dataset.category === activeFilter),
      ),
    );
    $("[data-empty-state]").hidden = visible !== 0;
    $("[data-results-status]").textContent =
      `${query ? `“${search.value.trim()}” 검색 결과, ` : ""}${activeFilter === "all" ? "전체" : activeFilter === "favorites" ? "관심" : activeFilter} 상품 ${visible}개`;
    $("[data-empty-title]").textContent =
      activeFilter === "favorites" && !query
        ? "마음에 드는 물건을 담아보세요"
        : "아직 만나지 못한 물건이에요";
    $("[data-empty-description]").textContent =
      activeFilter === "favorites" && !query
        ? "상품의 하트를 누르면 이곳에서 다시 만날 수 있어요."
        : "다른 검색어나 카테고리로 새로운 발견을 해보세요.";
    if (query) sectionTitle.textContent = `“${search.value.trim()}” 검색 결과`;
    else if (activeFilter === "favorites")
      sectionTitle.textContent = "마음에 담아둔 발견들";
    else if (activeFilter !== "all")
      sectionTitle.textContent = `${activeFilter}, 새로운 발견`;
    else
      sectionTitle.innerHTML =
        '오늘, 이런 발견 어때요<span class="green-dot">.</span>';
  }
  function setFilter(filter, scroll = false) {
    activeFilter = filter;
    query = "";
    if (search) search.value = "";
    render();
    if (scroll)
      $("#products").scrollIntoView({ behavior: "smooth", block: "start" });
  }
  function toggleFavorite(card) {
    const key = card.dataset.key;
    const selected = favorites.has(key);
    selected ? favorites.delete(key) : favorites.add(key);
    try {
      localStorage.setItem(storageKey, JSON.stringify([...favorites]));
    } catch (_) {
      /* Keep in-memory favorites. */
    }
    updateFavoriteButtons();
    render();
    toast(
      selected
        ? "관심 상품에서 뺐어요."
        : "관심 상품에 담았어요. 이 브라우저에서 다시 볼 수 있어요.",
    );
  }
  products.forEach((card) => {
    $("[data-favorite]", card).addEventListener("click", () =>
      toggleFavorite(card),
    );
    $$("[data-preview]", card).forEach((button) =>
      button.addEventListener("click", () => {
        previewCard = card;
        const image = $("[data-dialog-image]");
        image.src = $("img", card).src;
        image.alt = card.dataset.title;
        $("#dialog-title").textContent = card.dataset.title;
        $("[data-dialog-category]").textContent = card.dataset.categoryName;
        $("[data-dialog-price]").textContent =
          `${Number(card.dataset.price).toLocaleString("ko-KR")}원`;
        $("[data-dialog-location]").textContent = card.dataset.location;
        updateFavoriteButtons();
        dialog.showModal();
      }),
    );
  });
  $("[data-dialog-close]").addEventListener("click", () => dialog.close());
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) {
      const rect = dialog.getBoundingClientRect();
      if (
        event.clientX < rect.left ||
        event.clientX > rect.right ||
        event.clientY < rect.top ||
        event.clientY > rect.bottom
      )
        dialog.close();
    }
  });
  dialogFavorite.addEventListener("click", () => {
    if (previewCard) toggleFavorite(previewCard);
  });
  $$("[data-filter]").forEach((button) =>
    button.addEventListener("click", () => setFilter(button.dataset.filter)),
  );
  $$("[data-category]").forEach((button) =>
    button.addEventListener("click", () =>
      setFilter(button.dataset.category, true),
    ),
  );
  $$("[data-favorites-link]").forEach((link) =>
    link.addEventListener("click", (event) => {
      event.preventDefault();
      setFilter("favorites", true);
    }),
  );
  $$("[data-reset-filters], [data-browse-all]").forEach((button) =>
    button.addEventListener("click", () => setFilter("all")),
  );
  $("[data-search-form]").addEventListener("submit", (event) => {
    event.preventDefault();
    activeFilter = "all";
    query = search.value.trim().normalize("NFKC").toLocaleLowerCase();
    render();
    $("#products").scrollIntoView({ behavior: "smooth", block: "start" });
  });
  search.addEventListener("input", () => {
    if (!search.value) {
      query = "";
      render();
    }
  });
  document.addEventListener("keydown", (event) => {
    if (
      event.key === "/" &&
      !event.ctrlKey &&
      !event.metaKey &&
      !dialog.open &&
      !["INPUT", "TEXTAREA", "SELECT"].includes(
        document.activeElement.tagName,
      ) &&
      !document.activeElement.isContentEditable
    ) {
      event.preventDefault();
      search.focus();
    }
  });
  $("[data-sort]").addEventListener("change", (event) => {
    const mode = event.target.value;
    const sorted = [...products];
    if (mode !== "recommended")
      sorted.sort(
        (a, b) =>
          (Number(a.dataset.price) - Number(b.dataset.price)) *
          (mode === "price-low" ? 1 : -1),
      );
    sorted.forEach((card) => grid.appendChild(card));
    $("[data-results-status]").textContent =
      `${event.target.selectedOptions[0].textContent}으로 정렬했어요.`;
  });
  updateFavoriteButtons();
  render();
})();
