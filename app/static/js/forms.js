function updateDisclosure(detail) {
  const label = detail.querySelector(":scope > summary [data-disclosure-label]");
  if (label) label.textContent = detail.open ? "Tutup detail" : "Lihat detail";
}
document.addEventListener("toggle", (event) => {
  if (event.target.matches("details[data-disclosure]")) updateDisclosure(event.target);
}, true);
window.addEventListener("pageshow", () => {
  document.querySelectorAll("details[data-disclosure]").forEach(updateDisclosure);
});

document.querySelectorAll("form[data-busy-form]").forEach((form) => {
  const buttons = [...form.querySelectorAll("button[type=submit]")];
  const originals = buttons.map((button) => button.innerHTML);
  form.addEventListener("submit", (event) => {
    const button = event.submitter || buttons[0];
    if (button.name) {
      const choice = document.createElement("input");
      choice.type = "hidden";
      choice.name = button.name;
      choice.value = button.value;
      choice.dataset.submitChoice = "true";
      form.append(choice);
    }
    buttons.forEach((item) => { item.disabled = true; });
    button.textContent = button.dataset.busyLabel || "Menyimpan…";
    form.setAttribute("aria-busy", "true");
  });
  window.addEventListener("pageshow", () => {
    buttons.forEach((button, index) => { button.disabled = false; button.innerHTML = originals[index]; });
    form.querySelectorAll("[data-submit-choice]").forEach((input) => input.remove());
    form.removeAttribute("aria-busy");
  });
});
