(() => {
  "use strict";
  const room = document.querySelector("[data-chat-room]");
  if (!room) return;
  const log = document.getElementById("chat-log");
  const input = document.getElementById("chat-message-input");
  const sendButton = document.getElementById("chat-message-submit");
  const form = document.getElementById("chat-compose");
  const status = document.querySelector("[data-connection-status]");
  const reconnect = document.querySelector("[data-reconnect-panel]");
  let socket;
  function scrollToLatest() {
    requestAnimationFrame(() => {
      log.scrollTop = log.scrollHeight;
    });
  }
  function receive(data) {
    if (typeof data.message !== "string" || typeof data.username !== "string")
      return;
    const line = document.createElement("div");
    line.className = "message";
    if (data.username === room.dataset.chatUser)
      line.classList.add("message-own");
    const content = document.createElement("div");
    content.className = "message-content";
    const author = document.createElement("span");
    author.className = "message-author";
    author.textContent = data.username;
    const bubble = document.createElement("p");
    bubble.className = "message-bubble";
    if (data.kind === "pay") {
      // 당근페이 송금 메시지는 금색 말풍선 + 태그로 표시
      line.classList.add("message-pay");
      const tag = document.createElement("span");
      tag.className = "pay-tag";
      tag.innerHTML =
        '<svg class="icon" aria-hidden="true"><use href="#icon-coin" /></svg>';
      tag.append("당근페이 송금");
      bubble.append(tag, data.message);
    } else {
      bubble.textContent = data.message;
    }
    const time = document.createElement("time");
    time.textContent = data.created_at || "";
    content.append(author, bubble);
    line.append(content, time);
    document.querySelector("[data-chat-empty]")?.setAttribute("hidden", "");
    log.appendChild(line);
    scrollToLatest();
    if (data.kind === "pay" && data.username !== room.dataset.chatUser)
      refreshBalance();
  }
  async function refreshBalance() {
    // 송금을 받았으면 헤더·다이얼로그 잔액을 새로고침 없이 갱신
    try {
      const response = await fetch(room.dataset.balanceUrl, {
        credentials: "same-origin",
      });
      if (!response.ok) return;
      const { balance } = await response.json();
      document.querySelectorAll("[data-wallet-balance]").forEach((el) => {
        el.textContent = `${Number(balance).toLocaleString("ko-KR")}원`;
      });
    } catch (_) {
      /* 다음 새로고침 때 반영된다 */
    }
  }
  function connect() {
    if (
      socket &&
      [WebSocket.CONNECTING, WebSocket.OPEN].includes(socket.readyState)
    )
      return;
    status.textContent = "연결 중";
    status.classList.remove("is-connected");
    sendButton.disabled = true;
    reconnect.hidden = true;
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    socket = new WebSocket(
      `${protocol}//${window.location.host}/ws/chat/${encodeURIComponent(room.dataset.chatRoom)}/`,
    );
    socket.addEventListener("open", () => {
      status.textContent = "연결됨";
      status.classList.add("is-connected");
      sendButton.disabled = false;
      reconnect.hidden = true;
    });
    socket.addEventListener("message", (event) => {
      try {
        receive(JSON.parse(event.data));
      } catch (_) {
        status.textContent = "메시지를 확인할 수 없어요";
      }
    });
    socket.addEventListener("close", () => {
      status.textContent = "연결 끊김";
      status.classList.remove("is-connected");
      sendButton.disabled = true;
      reconnect.hidden = false;
    });
    socket.addEventListener("error", () => {
      status.textContent = "연결을 확인해주세요";
    });
  }
  function sendMessage() {
    const message = input.value.trim();
    if (!message || socket?.readyState !== WebSocket.OPEN) return;
    socket.send(JSON.stringify({ message }));
    input.value = "";
    input.focus();
  }
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    sendMessage();
  });
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      sendMessage();
    }
  });
  document.querySelector("[data-reconnect]").addEventListener("click", connect);
  window.addEventListener("pagehide", () => socket?.close());
  connect();
  scrollToLatest();
})();
