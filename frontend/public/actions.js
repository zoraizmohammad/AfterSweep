const create = document.querySelector("#create-dialog");
const change = document.querySelector("#status-dialog");
const remove = document.querySelector("#delete-dialog");
const newJob = document.querySelector("#new-job");
const nameInput = document.querySelector("#job-name");
const statusInput = document.querySelector("#new-status");
const discard = create.querySelector(".discard");
const submitCreation = create.querySelector("[type=submit]");
const storageKey = "aftersweep.pendingCreation";
let intent = null;
let selected;
let labels;

function requestId() {
  // randomUUID requires a secure context. Compose service names use plain HTTP.
  if (crypto.randomUUID) return crypto.randomUUID();
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 15) | 64;
  bytes[8] = (bytes[8] & 63) | 128;
  const hex = Array.from(bytes, byte => byte.toString(16).padStart(2, "0")).join("");
  return [hex.slice(0, 8), hex.slice(8, 12), hex.slice(12, 16), hex.slice(16, 20), hex.slice(20)].join("-");
}

function remember(pair) {
  intent = pair;
  newJob.textContent = pair ? "Review job" : "New job";
  try {
    if (pair) sessionStorage.setItem(storageKey, JSON.stringify(pair));
    else sessionStorage.removeItem(storageKey);
  } catch {
    // The in-memory pair still protects retries in this page if storage is blocked.
  }
}

function error(dialog, text) {
  dialog.querySelector(".error-message").textContent = text;
}

function readName() {
  // Match Python str.strip() and count code points, including non-BMP characters.
  const name = nameInput.value.replace(/^[\p{White_Space}\u001c-\u001f]+|[\p{White_Space}\u001c-\u001f]+$/gu, "");
  const length = [...name].length;
  document.querySelector("#name-count").textContent = `${length} / 120`;
  return { name, length };
}

function creationForm() {
  nameInput.value = intent?.name ?? "";
  nameInput.readOnly = !!intent;
  readName();
  discard.hidden = !intent;
  submitCreation.textContent = intent ? "Retry creation" : "Create job";
  error(create, intent
    ? "Creation is uncertain. The job may already exist. Retry with the same name and request ID to avoid a duplicate."
    : "");
}

async function write(url, method, data, key) {
  const headers = {};
  if (data) headers["Content-Type"] = "application/json";
  if (key) headers["Idempotency-Key"] = key;
  try {
    const response = await fetch(url, {
      method, headers, body: JSON.stringify(data), redirect: "error",
      signal: AbortSignal.timeout(15000),
    });
    if (response.status === 204) return { status: 204 };
    const job = await response.json();
    if (!response.ok && typeof job.error === "string") return { status: response.status };
    if (Number.isSafeInteger(job.id) && job.id > 0 && Object.hasOwn(labels, job.current_status)) {
      return { status: response.status, job };
    }
  } catch {
    // A timeout, broken connection or unreadable response can follow a committed write.
  }
  return {};
}

async function createJob() {
  const { name, length } = readName();
  if (!length || length > 120 || /[\0\ud800-\udfff]/u.test(name)) {
    error(create, "Enter a valid job name of 1 to 120 characters after trimming spaces.");
    return;
  }
  // Save before sending, so even a reload during the request can recover the pair.
  if (!intent) remember({ name, key: requestId() });
  const { status, job } = await write("/api/jobs/", "POST", { name: intent.name }, intent.key);
  if (job?.name === intent.name && ((status === 201 && job.replayed === false && job.current_status === "PENDING") ||
      (status === 200 && job.replayed === true))) {
    remember(null);
    return {
      message: job.replayed
        ? `Job #${job.id} already exists. Request replayed. Current status is ${labels[job.current_status]}.`
        : `Created job #${job.id} as Pending.`,
      createdStatus: job.current_status,
    };
  }
  const rejection = {
    400: "Creation rejected. Check the name and try again.",
    409: "Request conflict. This request ID belongs to a different name.",
    410: "The original job was deleted. It cannot be recreated by retrying.",
  }[status];
  if (!rejection) {
    creationForm();
    return;
  }
  remember(null);
  nameInput.readOnly = false;
  discard.hidden = true;
  submitCreation.textContent = status === 400 ? "Create job" : "Create separate job";
  error(create, rejection);
}

async function updateJob(dialog) {
  const deleting = dialog === remove;
  const { id } = selected;
  const data = deleting ? undefined : { status_type: statusInput.value };
  const { status, job } = await write(`/api/jobs/${id}/`, deleting ? "DELETE" : "PATCH", data);
  if (deleting && status === 204) return { message: `Deleted job #${id} and its status history.` };
  if (!deleting && status === 200 && job?.id === id && job.current_status === data.status_type) {
    return { message: `Recorded ${labels[job.current_status]} for job #${id}.` };
  }
  if (status === 400) {
    error(dialog, "Request rejected. Check your selection and try again.");
    return;
  }
  if (status === 404) return { uncertain: true, message: `Job #${id} no longer exists.` };
  if (deleting) {
    return { uncertain: true, message: `Deletion for job #${id} is uncertain. Check the refreshed list before trying again.` };
  }
  return {
    uncertain: true,
    historyJobId: id,
    message: `The change to ${labels[data.status_type]} for job #${id} may have been recorded. Check its history before deciding whether to submit again.`,
  };
}

export function setupActions(onResult, statuses) {
  labels = statuses;
  try {
    const saved = JSON.parse(sessionStorage.getItem(storageKey));
    if (typeof saved?.name === "string" && typeof saved.key === "string" &&
        /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(saved.key) &&
        /^[^\0\r\n\ud800-\udfff]{1,120}$/u.test(saved.name)) remember(saved);
  } catch {
    // Session storage can be unavailable in private contexts.
  }
  newJob.addEventListener("click", () => {
    creationForm();
    create.showModal();
  });
  nameInput.addEventListener("input", () => {
    readName();
    error(create, "");
  });
  discard.addEventListener("click", () => {
    remember(null);
    creationForm();
    nameInput.focus();
  });

  for (const dialog of [create, change, remove]) {
    const form = dialog.querySelector("form");
    let busy = false;
    dialog.querySelector(".cancel").addEventListener("click", () => dialog.close());
    dialog.addEventListener("cancel", event => {
      if (busy) event.preventDefault();
    });
    form.addEventListener("submit", async event => {
      event.preventDefault();
      if (busy) return;
      busy = true;
      for (const control of form.elements) control.disabled = true;
      error(dialog, "Saving…");
      let result;
      try {
        result = dialog === create ? await createJob() : await updateJob(dialog);
      } finally {
        for (const control of form.elements) control.disabled = false;
        busy = false;
      }
      if (result) {
        dialog.close();
        onResult(result);
      } else {
        dialog.querySelector("[autofocus]").focus();
      }
    });
  }
}

export function bindActions(row, job) {
  function bind(selector, action, dialog) {
    const button = row.querySelector(selector);
    button.setAttribute("aria-label", `${action} for job #${job.id}`);
    button.addEventListener("click", () => {
      selected = job;
      dialog.querySelector(".job-id").textContent = `#${job.id}`;
      dialog.querySelector(".job-name").textContent = job.name;
      dialog.querySelector(".current-status").textContent = labels[job.current_status];
      statusInput.value = job.current_status;
      error(dialog, "");
      dialog.showModal();
    });
  }
  bind(".change-status", "Change status", change);
  bind(".delete-job", "Delete", remove);
}
