#!/usr/bin/env node
// Converts a CloudFormation YAML file to JSON on stdout, understanding the short tags (!Ref, !GetAtt, ...).
// Uses the js-yaml build vendored for the web demo (MIT).
"use strict";
const fs = require("fs");
const path = require("path");
const yaml = require(path.join(__dirname, "..", "web", "vendor", "js-yaml.min.js"));

const names = ["Base64", "Cidr", "FindInMap", "GetAZs", "ImportValue", "Join", "Select", "Split", "Sub",
  "Transform", "And", "Equals", "If", "Not", "Or", "Length", "ToJsonString", "GetAtt"];
const types = [];
for (const kind of ["scalar", "sequence", "mapping"]) {
  types.push(new yaml.Type("!Ref", { kind, construct: (d) => ({ Ref: d }) }));
  types.push(new yaml.Type("!Condition", { kind, construct: (d) => ({ Condition: d }) }));
  for (const name of names) {
    types.push(new yaml.Type("!" + name, {
      kind,
      construct: (d) => {
        if (name === "GetAtt" && typeof d === "string") {
          const i = d.indexOf(".");
          d = i < 0 ? [d] : [d.slice(0, i), d.slice(i + 1)];
        }
        return { ["Fn::" + name]: d };
      },
    }));
  }
}
const schema = yaml.DEFAULT_SCHEMA.extend(types);

const file = process.argv[2];
if (!file) {
  console.error("usage: yaml_to_json.js <file>");
  process.exit(2);
}
try {
  const value = yaml.load(fs.readFileSync(file, "utf8"), { schema });
  if (!value || typeof value !== "object") throw new Error("the document is not a mapping");
  process.stdout.write(JSON.stringify(value));
} catch (error) {
  console.error(String(error.message || error));
  process.exit(1);
}
