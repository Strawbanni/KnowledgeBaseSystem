(() => {
  const host = document.getElementById("editor");
  const titleInput = document.getElementById("doc-title");
  const status = document.getElementById("save-status");
  const conflict = document.getElementById("conflict");
  const canEdit = host.dataset.canEdit === "yes";
  const csrf = document.querySelector('meta[name="csrf-token"]').content;

  document.getElementById("print").addEventListener("click", () => window.print());

  if (!window.Quill) {
    host.textContent = "The editor could not be loaded. Check your internet connection and reload.";
    titleInput.readOnly = true;
    return;
  }

  const icons = Quill.import("ui/icons");
  icons.undo = '<svg viewBox="0 0 18 18"><path class="ql-stroke" d="M6 4 3 7l3 3M3 7h7a4 4 0 0 1 0 8H7"/></svg>';
  icons.redo = '<svg viewBox="0 0 18 18"><path class="ql-stroke" d="m12 4 3 3-3 3M15 7H8a4 4 0 0 0 0 8h3"/></svg>';

  const quill = new Quill(host, {
    theme: "snow",
    readOnly: !canEdit,
    placeholder: canEdit ? "Start writing" : "",
    formats: ["header", "font", "size", "bold", "italic", "underline", "strike", "color",
      "background", "script", "link", "image", "align", "list", "indent", "blockquote",
      "code", "code-block"],
    modules: {
      history: { userOnly: true },
      toolbar: canEdit && {
        container: [
          ["undo", "redo"],
          [{ header: [1, 2, 3, false] }],
          [{ font: [] }, { size: ["small", false, "large", "huge"] }],
          ["bold", "italic", "underline", "strike", { color: [] }, { background: [] }],
          ["link", "image"],
          [{ align: [] }, { list: "ordered" }, { list: "bullet" }, { list: "check" },
            { indent: "-1" }, { indent: "+1" }],
          ["blockquote", "code-block", "clean"],
        ],
        handlers: {
          undo() { quill.history.undo(); },
          redo() { quill.history.redo(); },
        },
      },
    },
  });
  quill.setContents(JSON.parse(document.getElementById("doc-content").textContent), "silent");
  quill.history.clear();
  quill.root.setAttribute("aria-label", "Document text");
  document.querySelectorAll(".ql-toolbar button, .ql-toolbar .ql-picker").forEach((control) => {
    const name = [...control.classList].find((c) => /^ql-(?!picker|active|color-picker|icon-picker)/.test(c));
    if (!name) return;
    const label = [name.slice(3).replace("-", " "), control.value].filter(Boolean).join(" ");
    control.title = label;
    control.setAttribute("aria-label", label);
  });

  // ---- Outline ----
  const outline = document.getElementById("outline");
  function drawOutline() {
    outline.replaceChildren();
    quill.root.querySelectorAll("h1, h2, h3").forEach((heading) => {
      const text = heading.textContent.trim();
      if (!text) return;
      const button = document.createElement("button");
      button.textContent = text;
      button.className = `level-${heading.tagName[1]}`;
      button.addEventListener("click", () => heading.scrollIntoView({ behavior: "smooth", block: "start" }));
      const item = document.createElement("li");
      item.append(button);
      outline.append(item);
    });
    document.getElementById("outline-empty").hidden = outline.children.length > 0;
  }
  drawOutline();
  if (!canEdit) return;

  // ---- Autosave: one request at a time, always sending the newest state ----
  let version = Number(host.dataset.version);
  const dirty = { title: false, content: false };
  let timer = null;
  let running = null;
  let blocked = false;
  let leaving = false;
  const isDirty = () => dirty.title || dirty.content;

  function schedule(delay = 800) {
    clearTimeout(timer);
    if (!blocked) timer = setTimeout(save, delay);
  }
  function changed(what) {
    dirty[what] = true;
    if (blocked) return;
    status.textContent = "Saving…";
    schedule();
  }

  function save() {
    clearTimeout(timer);
    timer = null;
    if (running) return running;
    if (!isDirty() || blocked) return Promise.resolve();
    running = send().finally(() => {
      running = null;
      if (isDirty() && !blocked && !timer) schedule();
    });
    return running;
  }

  async function send() {
    const body = { version };
    if (dirty.title) body.title = titleInput.value;
    if (dirty.content) body.content = quill.getContents();
    const sent = { ...dirty };
    dirty.title = dirty.content = false;
    status.textContent = "Saving…";

    let response, data;
    try {
      response = await fetch(host.dataset.url, {
        method: "PATCH",
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrf },
        body: JSON.stringify(body),
      });
      data = await response.json();
    } catch {
      response = null;
    }
    if (response?.ok) {
      version = data.version;
      document.title = data.title;
      if (!isDirty()) status.textContent = "Saved";
      return;
    }
    dirty.title ||= sent.title;
    dirty.content ||= sent.content;
    if (response?.status === 409) {
      blocked = true;
      version = data.version;
      conflict.hidden = false;
      status.textContent = "Not saved";
    } else if (response && response.status < 500) {
      blocked = true; // trying again would fail in the same way
      status.textContent = `Not saved: ${data?.error ?? "unknown error"}`;
    } else {
      status.textContent = "Not saved. Trying again…";
      schedule(5000);
    }
  }

  // Saves everything, including edits made while a request was running.
  async function flush() {
    while (running || (isDirty() && !blocked)) {
      await save();
      if (status.textContent.startsWith("Not saved")) break;
    }
    return !isDirty();
  }

  quill.on("text-change", () => { changed("content"); drawOutline(); });
  titleInput.addEventListener("input", () => changed("title"));
  titleInput.addEventListener("focus", () => {
    if (titleInput.value === "Untitled document") titleInput.select();
  });
  titleInput.addEventListener("blur", () => {
    if (!titleInput.value.trim()) titleInput.value = "Untitled document";
  });
  titleInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter") { event.preventDefault(); quill.focus(); }
  });
  document.addEventListener("keydown", (event) => {
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "s") {
      event.preventDefault();
      save();
    }
  });

  document.getElementById("keep-mine").addEventListener("click", () => {
    blocked = false;
    conflict.hidden = true;
    dirty.title = dirty.content = true;
    save();
  });
  document.getElementById("load-theirs").addEventListener("click", () => {
    leaving = true;
    location.reload();
  });

  // Copy and Move work on what the server has, so save first.
  document.querySelectorAll("form[data-after-save]").forEach((form) => {
    form.addEventListener("submit", async (event) => {
      if (!running && !isDirty()) return;
      event.preventDefault();
      if (await flush()) form.submit();
    });
  });
  document.querySelector("#delete-doc form").addEventListener("submit", () => { leaving = true; });
  window.addEventListener("beforeunload", (event) => {
    if (!leaving && (running || isDirty())) { save(); event.preventDefault(); }
  });
})();
