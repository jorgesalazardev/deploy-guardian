(function () {
  "use strict";

  var API_BASE = ((window.GUARDIAN_CONFIG || {}).API_BASE || "").replace(/\/$/, "");
  var SAMPLES = [
    { id: "risky", label: "Risky: public S3 + open SSH port + IAM '*'", template: "samples/risky-s3-sg.json", changeset: null },
    { id: "costly", label: "Costly: NAT Gateway + RDS replacement + load balancer", template: "samples/costly-nat-rds.json", changeset: "samples/costly-nat-rds.changeset.json" },
    { id: "clean", label: "Clean template (no findings)", template: "samples/clean.json", changeset: null }
  ];
  var SEVERITIES = [
    { key: "critical", label: "Critical", emoji: "🔴" },
    { key: "high", label: "High", emoji: "🟠" },
    { key: "medium", label: "Medium", emoji: "🟡" },
    { key: "low", label: "Low", emoji: "🔵" }
  ];
  var VERDICTS = {
    block: { text: "Block: critical risks found", icon: "⛔" },
    warn: { text: "Warn: risks to review", icon: "⚠️" },
    ok: { text: "OK: no risks with the current rules", icon: "✅" }
  };
  var AI_STATES = {
    disabled: "The AI explanation is turned off. The rules above still decide everything.",
    skipped: "No AI explanation was requested or needed for this report.",
    quota_exceeded: "The daily AI quota is used up. The rules report is complete without it.",
    error: "The AI explanation failed. The rules report is complete without it."
  };

  var $ = function (id) { return document.getElementById(id); };
  var els = {
    sample: $("sample"), template: $("template"), changeset: $("changeset"), lang: $("lang"),
    analyze: $("analyze"), status: $("status"), empty: $("empty"), report: $("report"),
    markdown: $("markdown"), copy: $("copy"),
    tabReport: $("tab-report"), tabMarkdown: $("tab-markdown"),
    panelReport: $("panel-report"), panelMarkdown: $("panel-markdown")
  };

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

  function parseDocument(text, label) {
    var trimmed = text.trim();
    if (!trimmed) return null;
    try {
      return JSON.parse(trimmed);
    } catch (jsonError) {
      if (!window.jsyaml) throw new Error(label + " is not valid JSON (the YAML parser did not load).");
      try {
        var value = window.jsyaml.load(trimmed, { schema: cfnSchema() });
        if (value && typeof value === "object") return value;
      } catch (yamlError) { /* fall through to the common message */ }
      throw new Error(label + " is not valid JSON or YAML.");
    }
  }

  // ---- UI state ----
  function setStatus(message, isError) {
    els.status.textContent = message || "";
    els.status.className = "status" + (isError ? " error" : "");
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
      if (!r.ok) throw new Error("Could not load " + path);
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
        els.changeset.parentNode.open = !!texts[1];
        setStatus("");
      })
      .catch(function (error) { setStatus(error.message, true); });
  }

  // ---- rendering ----
  function usd(value) { return String(Math.round(value * 100) / 100); }

  function renderReport(data) {
    var verdict = VERDICTS[data.verdict] || VERDICTS.ok;
    var summary = data.summary;
    var root = h("div", {}, []);

    root.appendChild(h("div", { class: "verdict" }, [
      h("span", { class: "badge " + data.verdict, text: verdict.icon + " " + verdict.text }),
      h("small", { text: "Request " + data.request_id.slice(0, 8) })
    ]));

    var counts = h("div", { class: "counts" }, []);
    SEVERITIES.forEach(function (s) {
      counts.appendChild(h("div", { class: "count " + s.key }, [
        h("b", { text: String(summary[s.key]) }), h("span", { text: s.emoji + " " + s.label })
      ]));
    });
    root.appendChild(counts);
    root.appendChild(renderCost(summary));

    SEVERITIES.forEach(function (s) {
      var items = data.findings.filter(function (f) { return f.severity === s.key; });
      if (!items.length) return;
      var group = h("div", { class: "group" }, [h("h3", { text: s.emoji + " " + s.label + " (" + items.length + ")" })]);
      items.forEach(function (f) { group.appendChild(renderFinding(f)); });
      root.appendChild(group);
    });
    if (!data.findings.length) {
      root.appendChild(h("p", { class: "meta", text: "No findings. The template passes the current rules." }));
    }

    root.appendChild(renderExplanation(data.explanation));
    return root;
  }

  function renderCost(summary) {
    var cost = summary.estimated_fixed_monthly_usd;
    var box = h("div", { class: "cost" }, []);
    var amount = cost.max > 0
      ? "~USD " + usd(cost.min) + (cost.max !== cost.min ? "–" + usd(cost.max) : "") + " / month"
      : "no fixed monthly cost detected";
    box.appendChild(h("div", {}, ["Estimated fixed monthly cost of what stays on: ", h("strong", { text: amount })]));
    box.appendChild(h("p", { text: "Reference list prices, not your bill. Basis: " + cost.basis + "." }));
    if (summary.cost_not_estimated) {
      box.appendChild(h("p", { text: summary.cost_not_estimated + " running resource(s) have no price estimate yet." }));
    }
    if (summary.monthly_threshold && summary.monthly_threshold.exceeded) {
      box.appendChild(h("p", { class: "warn", text: "Above your monthly threshold of USD " + usd(summary.monthly_threshold.usd) + "." }));
    }
    box.appendChild(h("p", { text: "Values the rules could not verify (non-literal): " + summary.unverifiable_values + "." }));
    return box;
  }

  function renderFinding(f) {
    var top = h("div", { class: "finding-top" }, [
      h("span", { class: "rule", text: f.rule_id }),
      h("span", { class: "finding-title", text: f.title })
    ]);
    var meta = f.resource.logical_id + " · " + f.resource.type;
    if (f.change && f.change !== "Unknown") meta += " · change: " + f.change;
    if (f.estimated_monthly_usd !== null && f.estimated_monthly_usd !== undefined) {
      meta += " · ~USD " + usd(f.estimated_monthly_usd) + "/month";
    }
    return h("div", { class: "finding " + f.severity }, [
      top,
      h("div", { class: "meta", text: meta }),
      h("p", { class: "fix" }, [h("b", { text: "Fix: " }), f.fix])
    ]);
  }

  function renderExplanation(explanation) {
    var box = h("div", { class: "explanation" }, [h("h3", { text: "💬 Plain-language explanation (Amazon Nova Lite)" })]);
    if (explanation.status === "ok" && explanation.text_md) {
      box.appendChild(h("div", { class: "text", text: explanation.text_md }));
    } else {
      box.appendChild(h("div", { class: "state", text: AI_STATES[explanation.status] || ("Status: " + explanation.status) }));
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
  function analyze() {
    var template, changeset;
    try {
      template = parseDocument(els.template.value, "The template");
      changeset = parseDocument(els.changeset.value, "The change set");
    } catch (error) {
      setStatus(error.message, true);
      return;
    }
    if (!template && !changeset) {
      setStatus("Paste a template (or pick a sample) first.", true);
      return;
    }
    var inputs = {};
    if (template) inputs.template = template;
    if (changeset) inputs.changeset = changeset;

    els.analyze.disabled = true;
    setStatus("Analyzing…");
    fetch(API_BASE + "/v1/demo/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        schema_version: "1",
        source: { tool: "web" },
        inputs: inputs,
        options: { lang: els.lang.value, explain: true }
      })
    })
      .then(function (response) {
        return response.json().then(function (body) { return { ok: response.ok, body: body }; });
      })
      .then(function (result) {
        if (!result.ok) {
          var err = result.body && result.body.error ? result.body.error : { code: "error", message: "Request failed" };
          throw new Error(err.message + " (" + err.code + ")");
        }
        showReport(result.body);
        selectTab("report");
        setStatus("Done.");
      })
      .catch(function (error) {
        var network = error instanceof TypeError;
        setStatus(network ? "Could not reach the API at " + (API_BASE || "this site") + "." : error.message, true);
      })
      .then(function () { els.analyze.disabled = false; });
  }

  function copyMarkdown() {
    var text = els.markdown.textContent;
    var done = function () { els.copy.textContent = "Copied"; setTimeout(function () { els.copy.textContent = "Copy"; }, 1500); };
    if (navigator.clipboard) navigator.clipboard.writeText(text).then(done);
  }

  // ---- init ----
  SAMPLES.forEach(function (s) { els.sample.appendChild(h("option", { value: s.id, text: s.label })); });
  els.sample.addEventListener("change", function () { loadSample(els.sample.value); });
  els.analyze.addEventListener("click", analyze);
  els.copy.addEventListener("click", copyMarkdown);
  els.tabReport.addEventListener("click", function () { selectTab("report"); });
  els.tabMarkdown.addEventListener("click", function () { selectTab("markdown"); });
  loadSample(SAMPLES[0].id);
})();
