(function () {
  "use strict";

  var API_BASE = ((window.GUARDIAN_CONFIG || {}).API_BASE || "").replace(/\/$/, "");
  var STORAGE_KEY = "deploy-guardian-lang";
  var LANGS = ["en", "es"];
  var TICK = String.fromCharCode(96);
  var T = window.I18N || { en: {}, es: {} };

  var SAMPLES = [
    { id: "risky", labelKey: "sampleRisky", template: "samples/risky-s3-sg.json", changeset: null },
    { id: "costly", labelKey: "sampleCostly", template: "samples/costly-nat-rds.json", changeset: "samples/costly-nat-rds.changeset.json" },
    { id: "clean", labelKey: "sampleClean", template: "samples/clean.json", changeset: null }
  ];
  var SEVERITIES = [
    { key: "critical", labelKey: "sevCritical", emoji: "🔴" },
    { key: "high", labelKey: "sevHigh", emoji: "🟠" },
    { key: "medium", labelKey: "sevMedium", emoji: "🟡" },
    { key: "low", labelKey: "sevLow", emoji: "🔵" }
  ];
  var VERDICTS = {
    block: { key: "verdictBlock", icon: "⛔" },
    warn: { key: "verdictWarn", icon: "⚠️" },
    ok: { key: "verdictOk", icon: "✅" }
  };
  var AI_STATES = { disabled: "aiDisabled", skipped: "aiSkipped", quota_exceeded: "aiQuota", error: "aiError" };
  var CHANGES = { Add: "changeAdd", Modify: "changeModify", Remove: "changeRemove", Replace: "changeReplace" };
  var ERROR_CODES = {
    payload_too_large: "errTooLarge",
    invalid_json: "errInvalidJson",
    unsupported_input: "errUnsupported",
    unsupported_schema_version: "requestFailed",
    internal_error: "serverError"
  };

  var $ = function (id) { return document.getElementById(id); };
  var els = {
    sample: $("sample"), template: $("template"), changeset: $("changeset"), changesetBox: $("changeset-box"),
    file: $("file"), upload: $("upload"), clear: $("clear"),
    analyze: $("analyze"), status: $("status"), empty: $("empty"), report: $("report"),
    markdown: $("markdown"), copy: $("copy"),
    tabReport: $("tab-report"), tabMarkdown: $("tab-markdown"),
    panelReport: $("panel-report"), panelMarkdown: $("panel-markdown")
  };

  // ---- language ----
  var lang = "en";
  var lastReport = null;   // { inputs, data }: what the report on screen was built from
  var statusState = null;  // { key, vars, error }: re-translated when the language changes
  var busy = false;
  var cache = {};          // lang + input -> API response, so switching back and forth does not call the API again

  function t(key, vars) {
    var text = (T[lang] && T[lang][key]) || (T.en && T.en[key]) || key;
    Object.keys(vars || {}).forEach(function (name) { text = text.split("{" + name + "}").join(String(vars[name])); });
    return text;
  }

  function pickLanguage() {
    var fromUrl = null;
    try { fromUrl = new URLSearchParams(window.location.search).get("lang"); } catch (e) { /* ignore */ }
    if (LANGS.indexOf(fromUrl) >= 0) return fromUrl;
    try {
      var stored = window.localStorage.getItem(STORAGE_KEY);
      if (LANGS.indexOf(stored) >= 0) return stored;
    } catch (e) { /* storage can be blocked */ }
    return "en";
  }

  function saveLanguage(value) {
    try { window.localStorage.setItem(STORAGE_KEY, value); } catch (e) { /* ignore */ }
  }

  // ---- tiny DOM helper (text is always set with textContent: no HTML injection) ----
  function h(tag, attrs, kids) {
    var node = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (key) {
      if (key === "class") node.className = attrs[key];
      else if (key === "text") node.textContent = attrs[key];
      else node.setAttribute(key, attrs[key]);
    });
    (kids || []).forEach(function (kid) {
      node.appendChild(typeof kid === "string" ? document.createTextNode(kid) : kid);
    });
    return node;
  }

  // Text with backtick-quoted code spans, built with DOM nodes (no innerHTML).
  function setRich(node, text) {
    node.textContent = "";
    text.split(TICK).forEach(function (part, i) {
      node.appendChild(i % 2 ? h("code", { text: part }) : document.createTextNode(part));
    });
  }

  function applyStaticText() {
    document.documentElement.lang = lang;
    document.title = t("pageTitle");
    var meta = document.querySelector('meta[name="description"]');
    if (meta) meta.setAttribute("content", t("pageDescription"));
    Array.prototype.forEach.call(document.querySelectorAll("[data-i18n]"), function (node) {
      var key = node.getAttribute("data-i18n");
      if (key === "mdEmpty" && lastReport) return; // the report text stays
      node.textContent = t(key);
    });
    Array.prototype.forEach.call(document.querySelectorAll("[data-i18n-rich]"), function (node) {
      setRich(node, t(node.getAttribute("data-i18n-rich")));
    });
    Array.prototype.forEach.call(document.querySelectorAll("[data-i18n-placeholder]"), function (node) {
      node.setAttribute("placeholder", t(node.getAttribute("data-i18n-placeholder")));
    });
    Array.prototype.forEach.call(document.querySelectorAll("[data-i18n-aria]"), function (node) {
      node.setAttribute("aria-label", t(node.getAttribute("data-i18n-aria")));
    });
    Array.prototype.forEach.call(document.querySelectorAll(".lang-btn"), function (button) {
      button.setAttribute("aria-pressed", String(button.getAttribute("data-lang") === lang));
    });
    Array.prototype.forEach.call(els.sample.options, function (option) {
      var sample = SAMPLES.filter(function (s) { return s.id === option.value; })[0];
      if (sample) option.textContent = t(sample.labelKey);
    });
    if (!busy) els.analyze.textContent = t("analyze");
    renderStatus();
  }

  function setLanguage(value, persist) {
    if (LANGS.indexOf(value) < 0 || value === lang) return;
    lang = value;
    if (persist) saveLanguage(value);
    applyStaticText();
    if (lastReport) refreshReport();
  }

  // ---- YAML with CloudFormation short tags (!Ref, !GetAtt, !Sub, ...) ----
  var CFN_SCHEMA = null;
  function cfnSchema() {
    if (CFN_SCHEMA || !window.jsyaml) return CFN_SCHEMA;
    var names = ["Base64", "Cidr", "FindInMap", "GetAZs", "ImportValue", "Join", "Select", "Split", "Sub",
      "Transform", "And", "Equals", "If", "Not", "Or", "Length", "ToJsonString", "GetAtt"];
    var types = [];
    ["scalar", "sequence", "mapping"].forEach(function (kind) {
      types.push(new window.jsyaml.Type("!Ref", { kind: kind, construct: function (d) { return { Ref: d }; } }));
      types.push(new window.jsyaml.Type("!Condition", { kind: kind, construct: function (d) { return { Condition: d }; } }));
      names.forEach(function (name) {
        types.push(new window.jsyaml.Type("!" + name, {
          kind: kind,
          construct: function (d) {
            if (name === "GetAtt" && typeof d === "string") {
              var i = d.indexOf(".");
              d = i < 0 ? [d] : [d.slice(0, i), d.slice(i + 1)];
            }
            var out = {};
            out["Fn::" + name] = d;
            return out;
          }
        }));
      });
    });
    CFN_SCHEMA = window.jsyaml.DEFAULT_SCHEMA.extend(types);
    return CFN_SCHEMA;
  }

  // Returns the parsed document, null for empty text, or throws a UiError (translated when shown).
  function UiError(key, vars) { this.key = key; this.vars = vars; }

  function parseDocument(text, whatKey) {
    var trimmed = text.trim();
    if (!trimmed) return null;
    try {
      return JSON.parse(trimmed);
    } catch (jsonError) {
      if (!window.jsyaml) throw new UiError("noYaml", { whatKey: whatKey });
      try {
        var value = window.jsyaml.load(trimmed, { schema: cfnSchema() });
        if (value && typeof value === "object") return value;
      } catch (yamlError) { /* fall through to the common message */ }
      throw new UiError("notValid", { whatKey: whatKey });
    }
  }

  // ---- status line (kept as a key so it can be re-translated) ----
  function setStatus(key, vars, isError) {
    statusState = key ? { key: key, vars: vars || {}, error: !!isError } : null;
    renderStatus();
  }

  function renderStatus() {
    if (!statusState) {
      els.status.textContent = "";
      els.status.className = "status";
      els.status.removeAttribute("role");
      return;
    }
    var vars = {};
    Object.keys(statusState.vars).forEach(function (name) {
      vars[name] = statusState.vars[name];
    });
    if (vars.whatKey) vars.what = t(vars.whatKey);
    if (vars.where === null) vars.where = t("thisSite");
    els.status.textContent = t(statusState.key, vars);
    els.status.className = "status" + (statusState.error ? " error" : "");
    if (statusState.error) els.status.setAttribute("role", "alert"); else els.status.setAttribute("role", "status");
  }

  function setStatusError(error) {
    if (error instanceof UiError) setStatus(error.key, error.vars, true);
    else setStatus("requestFailed", {}, true);
  }

  function setBusy(value) {
    busy = value;
    els.analyze.disabled = value;
    els.analyze.setAttribute("aria-busy", String(value));
    els.analyze.classList.toggle("loading", value);
    els.analyze.textContent = value ? t("analyzing") : t("analyze");
  }

  function selectTab(name) {
    var report = name === "report";
    els.tabReport.setAttribute("aria-selected", String(report));
    els.tabMarkdown.setAttribute("aria-selected", String(!report));
    els.panelReport.hidden = !report;
    els.panelMarkdown.hidden = report;
  }

  function fetchText(path) {
    return fetch(path, { cache: "no-store" }).then(function (r) {
      if (!r.ok) throw new UiError("loadError", { path: path });
      return r.text();
    });
  }

  function loadSample(id) {
    var sample = SAMPLES.filter(function (s) { return s.id === id; })[0];
    if (!sample) return Promise.resolve();
    return Promise.all([fetchText(sample.template), sample.changeset ? fetchText(sample.changeset) : Promise.resolve("")])
      .then(function (texts) {
        els.template.value = texts[0];
        els.changeset.value = texts[1];
        els.changesetBox.open = !!texts[1];
        setStatus(null);
      })
      .catch(setStatusError);
  }

  // ---- rendering ----
  function number(value) {
    var rounded = Math.round(value * 100) / 100;
    try { return rounded.toLocaleString(lang === "es" ? "es" : "en-US", { maximumFractionDigits: 2, useGrouping: false }); }
    catch (e) { return String(rounded); }
  }

  function renderReport(data) {
    var verdict = VERDICTS[data.verdict] || VERDICTS.ok;
    var summary = data.summary;
    var root = h("div", {}, []);

    root.appendChild(h("div", { class: "verdict" }, [
      h("span", { class: "badge " + data.verdict, text: verdict.icon + " " + t(verdict.key) }),
      h("small", { text: t("request") + " " + data.request_id.slice(0, 8) })
    ]));

    var counts = h("div", { class: "counts" }, []);
    SEVERITIES.forEach(function (s) {
      counts.appendChild(h("div", { class: "count " + s.key }, [
        h("b", { text: String(summary[s.key]) }), h("span", { text: s.emoji + " " + t(s.labelKey) })
      ]));
    });
    root.appendChild(counts);
    root.appendChild(renderCost(summary));

    SEVERITIES.forEach(function (s) {
      var items = data.findings.filter(function (f) { return f.severity === s.key; });
      if (!items.length) return;
      var group = h("div", { class: "group" }, [h("h3", { text: s.emoji + " " + t(s.labelKey) + " (" + items.length + ")" })]);
      items.forEach(function (f) { group.appendChild(renderFinding(f)); });
      root.appendChild(group);
    });
    if (!data.findings.length) {
      root.appendChild(h("p", { class: "meta", text: t("noFindings") }));
    }

    root.appendChild(renderExplanation(data.explanation));
    return root;
  }

  function renderCost(summary) {
    var cost = summary.estimated_fixed_monthly_usd;
    var box = h("div", { class: "cost" }, []);
    var amount = cost.max > 0
      ? t("costRange", { value: number(cost.min) + (cost.max !== cost.min ? "–" + number(cost.max) : "") })
      : t("costNone");
    var basis = cost.basis === T.en.basis ? t("basis") : cost.basis;
    box.appendChild(h("div", {}, [t("costLead") + " ", h("strong", { text: amount })]));
    box.appendChild(h("p", { text: t("costNote", { basis: basis }) }));
    if (summary.cost_not_estimated) {
      box.appendChild(h("p", { text: t("unpriced", { count: summary.cost_not_estimated }) }));
    }
    if (summary.monthly_threshold && summary.monthly_threshold.exceeded) {
      box.appendChild(h("p", { class: "warn", text: t("threshold", { value: number(summary.monthly_threshold.usd) }) }));
    }
    box.appendChild(h("p", { text: t("unverifiable", { count: summary.unverifiable_values }) }));
    return box;
  }

  function renderFinding(f) {
    var top = h("div", { class: "finding-top" }, [
      h("span", { class: "rule", text: f.rule_id }),
      h("span", { class: "finding-title", text: f.title })
    ]);
    var meta = f.resource.logical_id + " · " + f.resource.type;
    if (f.change && f.change !== "Unknown") meta += " · " + t("changeLabel") + ": " + (CHANGES[f.change] ? t(CHANGES[f.change]) : f.change);
    if (f.estimated_monthly_usd !== null && f.estimated_monthly_usd !== undefined) {
      meta += " · " + t("perMonth", { value: number(f.estimated_monthly_usd) });
    }
    return h("div", { class: "finding " + f.severity }, [
      top,
      h("div", { class: "meta", text: meta }),
      h("p", { class: "fix" }, [h("b", { text: t("fix") + " " }), f.fix])
    ]);
  }

  function renderExplanation(explanation) {
    var box = h("div", { class: "explanation" }, [h("h3", { text: t("explanationTitle") })]);
    if (explanation.status === "ok" && explanation.text_md) {
      box.appendChild(h("div", { class: "text", text: explanation.text_md }));
    } else {
      var key = AI_STATES[explanation.status];
      box.appendChild(h("div", { class: "state", text: key ? t(key) : t("aiOther", { status: explanation.status }) }));
    }
    return box;
  }

  function showReport(data) {
    els.empty.hidden = true;
    els.report.hidden = false;
    els.report.replaceChildren(renderReport(data));
    els.markdown.textContent = data.comment_markdown;
  }

  // ---- analyze ----
  function errorStatus(response, body) {
    if (response.status === 429) return new UiError("tooMany", {});
    if (response.status >= 500 && !(body && body.error)) return new UiError("serverError", {});
    var err = body && body.error;
    if (!err) return new UiError("requestFailed", {});
    if (err.code === "missing_inputs") {
      if (/Resources/.test(err.message)) return new UiError("errNoResources", {});
      if (/Changes/.test(err.message)) return new UiError("errNoChanges", {});
      return new UiError("errMissing", {});
    }
    if (ERROR_CODES[err.code]) return new UiError(ERROR_CODES[err.code], {});
    return new UiError("requestFailed", {});
  }

  // Calls the API for the current language and returns the response body.
  function requestReport(inputs) {
    var key = lang + "|" + JSON.stringify(inputs);
    if (cache[key]) return Promise.resolve(cache[key]);
    return fetch(API_BASE + "/v1/demo/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        schema_version: "1",
        source: { tool: "web" },
        inputs: inputs,
        options: { lang: lang, explain: true }
      })
    })
      .then(function (response) {
        return response.json().catch(function () { return null; }).then(function (body) {
          if (!response.ok) throw errorStatus(response, body);
          return body;
        });
      })
      .then(function (body) {
        cache[key] = body;
        return body;
      })
      .catch(function (error) {
        if (error instanceof UiError) throw error;
        throw new UiError("network", { where: API_BASE || null });
      });
  }

  function analyze() {
    if (busy) return;
    var template, changeset;
    try {
      template = parseDocument(els.template.value, "templateWord");
      changeset = parseDocument(els.changeset.value, "changesetWord");
    } catch (error) {
      setStatusError(error);
      return;
    }
    if (!template && !changeset) {
      setStatus("pasteFirst", {}, true);
      return;
    }
    var inputs = {};
    if (template) inputs.template = template;
    if (changeset) inputs.changeset = changeset;

    setBusy(true);
    setStatus("analyzing", {});
    requestReport(inputs)
      .then(function (data) {
        lastReport = { inputs: inputs, data: data };
        showReport(data);
        selectTab("report");
        setStatus("done", {});
      })
      .catch(setStatusError)
      .then(function () { setBusy(false); });
  }

  // The language changed: rebuild the report in the new language from the same inputs.
  function refreshReport() {
    var current = lastReport;
    showReport(current.data); // translated labels now; API text follows when the response arrives
    setBusy(true);
    setStatus("updating", {});
    requestReport(current.inputs)
      .then(function (data) {
        if (lastReport !== current) return;
        lastReport = { inputs: current.inputs, data: data };
        showReport(data);
        setStatus("done", {});
      })
      .catch(setStatusError)
      .then(function () { setBusy(false); });
  }

  function copyMarkdown() {
    var text = els.markdown.textContent;
    var done = function () { els.copy.textContent = t("copied"); setTimeout(function () { els.copy.textContent = t("copy"); }, 1500); };
    if (navigator.clipboard) navigator.clipboard.writeText(text).then(done);
  }

  function readFile(file) {
    var reader = new FileReader();
    reader.onload = function () { els.template.value = String(reader.result || ""); setStatus(null); };
    reader.onerror = function () { setStatus("fileError", {}, true); };
    reader.readAsText(file);
  }

  // ---- init ----
  SAMPLES.forEach(function (s) { els.sample.appendChild(h("option", { value: s.id, text: s.id })); });
  els.sample.addEventListener("change", function () { loadSample(els.sample.value); });
  els.analyze.addEventListener("click", analyze);
  els.copy.addEventListener("click", copyMarkdown);
  els.tabReport.addEventListener("click", function () { selectTab("report"); });
  els.tabMarkdown.addEventListener("click", function () { selectTab("markdown"); });
  els.upload.addEventListener("click", function () { els.file.click(); });
  els.file.addEventListener("change", function () {
    if (els.file.files && els.file.files[0]) readFile(els.file.files[0]);
    els.file.value = "";
  });
  els.clear.addEventListener("click", function () {
    els.template.value = "";
    els.changeset.value = "";
    els.changesetBox.open = false;
    setStatus(null);
    els.template.focus();
  });
  document.addEventListener("keydown", function (event) {
    if ((event.ctrlKey || event.metaKey) && event.key === "Enter") { event.preventDefault(); analyze(); }
  });
  Array.prototype.forEach.call(document.querySelectorAll(".lang-btn"), function (button) {
    button.addEventListener("click", function () { setLanguage(button.getAttribute("data-lang"), true); });
  });

  lang = pickLanguage();
  saveLanguage(lang);
  applyStaticText();
  loadSample(SAMPLES[0].id);
})();
