const refresh = document.querySelector("#refresh");
const feedback = document.querySelector("#feedback");
const counts = document.querySelectorAll("dd[id]");
const timestamp = new Intl.DateTimeFormat("en-GB", {
  dateStyle: "medium", timeStyle: "medium", timeZone: "UTC",
});

async function loadOverview() {
  refresh.disabled = true;
  feedback.classList.remove("error");
  feedback.textContent = "Loading job counts…";

  try {
    const response = await fetch("/api/handoff/", {
      cache: "no-store",
      signal: AbortSignal.timeout(15000),
    });
    if (!response.ok) throw new Error("Report unavailable");
    const { current, end } = await response.json();
    const values = Array.from(counts, ({ id }) => current[id]);
    if (typeof end !== "string" || !values.every(n => Number.isSafeInteger(n) && n >= 0)) {
      throw new Error("Invalid snapshot");
    }

    feedback.textContent = "As of " + timestamp.format(new Date(end)) + " UTC";
    counts.forEach((field, index) => {
      field.textContent = values[index].toLocaleString();
    });
  } catch {
    counts.forEach(field => { field.textContent = "—"; });
    feedback.classList.add("error");
    feedback.textContent = "Couldn’t load job counts. Try refreshing.";
  } finally {
    refresh.disabled = false;
  }
}

refresh.addEventListener("click", loadOverview);
loadOverview();
