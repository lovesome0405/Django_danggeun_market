/*
 * 황금고블린 이벤트
 *
 * 로그인 사용자: 잡으면 서버가 정한 당근페이가 적립된다.
 * 비회원(data-guest): 고블린이 지나가기만 하고, 잡으면 로그인 안내를 띄운다.
 *   비회원 출현 간격은 탭(sessionStorage)에 기억해 페이지를 옮길 때마다 나오지 않게 한다.
 *
 * 브라우저는 "언제 다시 물어볼지"만 기억한다. 고블린을 낼지, 보상이 얼마인지,
 * 클릭이 유효한지는 전부 서버가 결정한다.
 *   1) POST spawn  → { spawn, token?, rare?, lifetime?, retry_in }
 *   2) 고블린 클릭 → POST claim(token) → { amount, balance, rare } 또는 { error }
 */
(() => {
  "use strict";
  const layer = document.getElementById("goblin-layer");
  if (!layer) return;

  const goblin = layer.querySelector(".goblin");
  const sign = goblin.querySelector(".goblin-sign");
  const signImage = sign.querySelector("img");
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  let timer = null;
  let token = null;
  let rare = false;
  let flight = null;
  let adTitle = "";

  const won = (n) => `${Number(n).toLocaleString("ko-KR")}원`;
  const isGuest = layer.dataset.guest === "1";
  const GUEST_KEY = "goblin-guest-next";

  // 저장소가 막힌 브라우저(시크릿 모드 등)에서도 고블린은 동작해야 한다
  function guestWait() {
    try {
      const next = Number(sessionStorage.getItem(GUEST_KEY) || 0);
      return Math.ceil((next - Date.now()) / 1000);
    } catch (_) {
      return 0;
    }
  }
  function rememberGuestNext(seconds) {
    try {
      sessionStorage.setItem(GUEST_KEY, String(Date.now() + seconds * 1000));
    } catch (_) {
      /* 기억 못 해도 괜찮다 */
    }
  }

  async function post(url, body) {
    const response = await fetch(url, {
      method: "POST",
      credentials: "same-origin",
      headers: { "X-CSRFToken": layer.dataset.csrf },
      body,
    });
    const data = await response.json().catch(() => ({}));
    return { ok: response.ok, data };
  }

  function schedule(seconds) {
    clearTimeout(timer);
    timer = setTimeout(requestSpawn, Math.max(1, seconds) * 1000);
  }

  async function requestSpawn() {
    // 안 보는 탭에서는 고블린을 낭비하지 않는다. 다시 보이면 바로 물어본다.
    if (document.hidden) return;
    if (token) return schedule(3); // 아직 화면에 고블린이 있으면 잠시 뒤에
    if (isGuest) {
      const wait = guestWait();
      if (wait > 0) return schedule(wait);
    }
    try {
      const { ok, data } = await post(layer.dataset.spawnUrl);
      if (!ok) return schedule(60);
      if (data.spawn) appear(data);
      if (isGuest) rememberGuestNext(data.retry_in);
      schedule(data.retry_in);
    } catch (_) {
      schedule(30);
    }
  }

  function appear(data) {
    // 비회원 고블린은 서버 토큰이 없어서 "화면에 있음" 표시만 한다
    token = data.token || (data.guest ? "guest" : null);
    rare = Boolean(data.rare);
    goblin.classList.toggle("is-rare", rare);
    goblin.classList.remove("is-caught");
    goblin.disabled = false;
    goblin.hidden = false;
    showSign(data.ad);
    goblin.setAttribute(
      "aria-label",
      `${rare ? "희귀 황금고블린 잡기" : "황금고블린 잡기"}${adTitle ? ` (광고: ${adTitle})` : ""}`,
    );

    const size = goblin.offsetWidth;
    const width = window.innerWidth;
    const top = window.innerHeight * (0.18 + Math.random() * 0.55);
    goblin.style.top = `${Math.round(top)}px`;
    const duration = (data.lifetime || 8) * 1000;

    if (reduceMotion.matches) {
      // 움직임 최소화: 제자리에서 나타났다 사라진다.
      const left = Math.random() * Math.max(0, width - size);
      goblin.style.left = `${Math.round(left)}px`;
      flight = goblin.animate(
        [{ opacity: 0 }, { opacity: 1, offset: 0.1 }, { opacity: 1, offset: 0.9 }, { opacity: 0 }],
        { duration },
      );
    } else {
      const fromLeft = Math.random() < 0.5;
      goblin.classList.toggle("facing-left", !fromLeft);
      goblin.style.left = "0px";
      const start = fromLeft ? -size : width;
      const end = fromLeft ? width : -size;
      const frames = [];
      for (let i = 0; i <= 5; i += 1) {
        const x = start + ((end - start) * i) / 5;
        const y = i === 0 || i === 5 ? 0 : Math.round((Math.random() - 0.5) * 90);
        frames.push({ transform: `translate(${Math.round(x)}px, ${y}px)` });
      }
      flight = goblin.animate(frames, { duration, easing: "linear" });
    }
    flight.onfinish = vanish;
  }

  function showSign(ad) {
    // 광고 고블린: 판매자가 당근페이로 산 상품 팻말을 들고 지나간다
    adTitle = ad ? ad.title : "";
    goblin.classList.toggle("has-ad", Boolean(ad));
    sign.hidden = !ad;
    if (!ad) return;
    sign.querySelector("b").textContent = ad.title;
    sign.querySelector("small").textContent =
      ad.price === 0 ? "나눔" : won(ad.price);
    signImage.hidden = !ad.image_url;
    if (ad.image_url) signImage.src = ad.image_url;
    else signImage.removeAttribute("src");
  }

  function vanish() {
    flight?.cancel();
    flight = null;
    token = null;
    goblin.hidden = true;
    goblin.classList.remove("is-caught", "is-rare", "facing-left", "has-ad");
    sign.hidden = true;
  }

  function toast(text, x, y, variant, link, linkText = "상품 보러가기") {
    const note = document.createElement("div");
    note.className = `goblin-toast ${variant || ""}`.trim();
    note.setAttribute("role", "status");
    note.textContent = text;
    if (link) {
      // 광고 고블린을 잡으면 상품으로 가는 링크를 잠시 보여준다
      const anchor = document.createElement("a");
      anchor.href = link;
      anchor.textContent = linkText;
      note.append(" · ", anchor);
      note.classList.add("has-link");
    }
    note.style.left = `${Math.round(x)}px`;
    note.style.top = `${Math.round(y)}px`;
    layer.appendChild(note);
    note.addEventListener("animationend", () => note.remove());
  }

  function showBalance(balance) {
    document.querySelectorAll("[data-wallet-balance]").forEach((el) => {
      el.textContent = won(balance);
      const chip = el.closest(".header-wallet");
      if (!chip) return;
      chip.classList.remove("is-bumped");
      void chip.offsetWidth; // 애니메이션 재시작
      chip.classList.add("is-bumped");
    });
  }

  goblin.addEventListener("click", async () => {
    if (!token) return;
    const claimed = token;
    token = null;
    goblin.disabled = true;
    flight?.pause();
    goblin.classList.add("is-caught");

    const box = goblin.getBoundingClientRect();
    const x = box.left + box.width / 2;
    const y = box.top;
    if (isGuest) {
      toast(
        "로그인하면 당근페이로 모을 수 있어요",
        x,
        y,
        "is-guest",
        layer.dataset.loginUrl,
        "로그인하기",
      );
      setTimeout(vanish, 450);
      return;
    }
    try {
      const { ok, data } = await post(
        layer.dataset.claimUrl,
        new URLSearchParams({ token: claimed }),
      );
      if (ok) {
        const label = data.rare ? "희귀 황금고블린! " : "";
        toast(
          `${label}+${won(data.amount)}`,
          x,
          y,
          data.rare ? "is-rare" : "",
          data.ad_url,
        );
        showBalance(data.balance);
      } else {
        toast(data.error || "앗, 놓쳤어요.", x, y, "is-error");
      }
    } catch (_) {
      toast("연결이 불안정해요.", x, y, "is-error");
    }
    setTimeout(vanish, 450);
  });

  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) requestSpawn();
  });
  window.addEventListener("pagehide", () => clearTimeout(timer));

  requestSpawn();
})();
