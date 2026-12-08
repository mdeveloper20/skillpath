// htmx leaves the page as it is when a request fails, so say what happened.
const flash = () => document.getElementById("flash");

document.addEventListener("htmx:beforeRequest", () => {
  flash().hidden = true;
});

document.addEventListener("htmx:responseError", (event) => {
  const stale = [404, 409].includes(event.detail.xhr.status);
  flash().textContent = stale
    ? "The plan has changed since this page was loaded. Reload it and try again."
    : "That could not be saved. Check the values and try again.";
  flash().hidden = false;
  flash().scrollIntoView({ block: "nearest" });
});

document.addEventListener("htmx:sendError", () => {
  flash().textContent = "The server could not be reached. Try again.";
  flash().hidden = false;
});

// The whole plan is swapped after an edit. Keep the view on the section that was used.
let editedSection = null;

document.addEventListener("htmx:beforeRequest", (event) => {
  editedSection = event.detail.elt.closest("#plan section")?.id ?? null;
});

document.addEventListener("htmx:afterSwap", (event) => {
  if (event.detail.target.id === "plan" && editedSection) {
    document.getElementById(editedSection)?.scrollIntoView({ block: "start" });
  }
});
