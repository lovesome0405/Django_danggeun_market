(() => {
  "use strict";
  const all = (selector) => [...document.querySelectorAll(selector)];
  const closeDialog = (dialog) => {
    if (dialog?.open) dialog.close();
  };
  all("[data-open-dialog]").forEach((button) =>
    button.addEventListener("click", () => {
      const dialog = document.getElementById(button.dataset.openDialog);
      if (dialog && !dialog.open) dialog.showModal();
    }),
  );
  all("[data-close-dialog]").forEach((button) =>
    button.addEventListener("click", () =>
      closeDialog(button.closest("dialog")),
    ),
  );
  all("dialog").forEach((dialog) =>
    dialog.addEventListener("click", (event) => {
      if (event.target !== dialog) return;
      const bounds = dialog.getBoundingClientRect();
      if (
        event.clientX < bounds.left ||
        event.clientX > bounds.right ||
        event.clientY < bounds.top ||
        event.clientY > bounds.bottom
      )
        closeDialog(dialog);
    }),
  );
  all("[data-notice]").forEach((button) =>
    button.addEventListener("click", () => {
      const dialog = document.getElementById("notice-dialog");
      if (!dialog) return;
      dialog.querySelector("[data-notice-text]").textContent =
        button.dataset.notice;
      if (!dialog.open) dialog.showModal();
    }),
  );
  all("[data-auto-submit]").forEach((select) =>
    select.addEventListener("change", () => select.form?.requestSubmit()),
  );
  all("[data-password-target]").forEach((button) =>
    button.addEventListener("click", () => {
      const input = document.getElementById(button.dataset.passwordTarget);
      if (!input) return;
      const visible = input.type === "password";
      input.type = visible ? "text" : "password";
      button.setAttribute("aria-pressed", String(visible));
      button.setAttribute(
        "aria-label",
        visible ? "비밀번호 숨기기" : "비밀번호 표시",
      );
    }),
  );
  const placeholders = {
    id_title: "글 제목",
    id_price: "가격을 입력해주세요",
    id_region: "거래할 지역을 입력해주세요",
    id_content:
      "상품의 상태, 사용 기간 등 이웃이 궁금해할 내용을 자세히 적어주세요.",
    id_username: "아이디",
    id_name: "이름",
    id_phone: "010-1234-5678",
    id_password1: "비밀번호",
    id_password2: "비밀번호 확인",
  };
  Object.entries(placeholders).forEach(([id, text]) => {
    const input = document.getElementById(id);
    if (input) input.placeholder = text;
  });
  const phone = document.getElementById("id_phone");
  if (phone) {
    phone.inputMode = "tel";
    phone.autocomplete = "tel";
  }
  const imageInput = document.getElementById("id_image");
  let imageUrl;
  imageInput?.addEventListener("change", () => {
    const preview = document.querySelector("[data-image-preview]");
    const image = document.querySelector("[data-preview-image]");
    const name = document.querySelector("[data-file-name]");
    if (!preview || !image) return;
    if (imageUrl) URL.revokeObjectURL(imageUrl);
    const file = imageInput.files?.[0];
    if (file) {
      imageUrl = URL.createObjectURL(file);
      image.src = imageUrl;
      preview.hidden = false;
      if (name) name.textContent = file.name;
    } else {
      preview.hidden = true;
      image.removeAttribute("src");
    }
    const count = document.querySelector("[data-upload-count]");
    if (count) count.textContent = file ? "1/1" : "0/1";
  });
  document.addEventListener("click", (event) => {
    all(".account-menu[open], .more-services[open]").forEach((details) => {
      if (!details.contains(event.target)) details.open = false;
    });
  });
  window.addEventListener("pagehide", () => {
    if (imageUrl) URL.revokeObjectURL(imageUrl);
  });
})();
