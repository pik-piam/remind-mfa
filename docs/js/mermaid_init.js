document.addEventListener("DOMContentLoaded", function () {
  // unwrap <pre class="mermaid"><code>...</code></pre> produced by pymdownx.superfences
  document.querySelectorAll("pre.mermaid").forEach(function (el) {
    el.textContent = el.textContent;
  });
  mermaid.initialize({ startOnLoad: false });
  mermaid.run({ querySelector: ".mermaid" });
});
