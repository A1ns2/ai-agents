"use strict";
// Everything from the model and the files goes in as text, never as HTML.
const root = document.getElementById("run");
const status = document.getElementById("status");
const steps = document.getElementById("steps");
const result = document.getElementById("result");
let seen = 0;
let failures = 0;

function add(parent, tag, text, className) {
  const element = document.createElement(tag);
  if (text) element.textContent = text;
  if (className) element.className = className;
  parent.append(element);
  return element;
}

function describe(step) {
  const values = Object.values(step.arguments).join(", ");
  return step.tool.replaceAll("_", " ") + (values ? ": " + values : "");
}

function list(parent, title, items) {
  if (!items.length) return;
  const box = add(parent, "div", "", "careful");
  add(box, "strong", title);
  const all = add(box, "ul");
  for (const item of items) add(all, "li", item);
}

function showFinding(finding) {
  const article = add(result, "article", "", "finding");
  const title = add(article, "h3", finding.title);
  if (finding.level) add(title, "span", ", " + finding.level, "level");
  let body = article;
  if (root.dataset.quiz) {
    body = add(article, "details");
    add(body, "summary", "Show the answer");
  }
  add(body, "p", finding.explanation);
  add(add(body, "blockquote"), "mark", finding.full_line);
  const where = add(body, "p", "", "where");
  if (finding.link) {
    const link = add(where, "a", finding.source + " on Wikipedia");
    link.href = finding.link;
    link.rel = "noreferrer";
  } else {
    where.textContent = finding.source + ", line " + finding.line;
  }
}

function showResult(event) {
  result.hidden = false;
  if (event.verdict) {
    const text = event.verdict.text;
    add(result, "p", text[0].toUpperCase() + text.slice(1), "verdict w" + event.verdict.weight);
    if (event.verdict.raised) add(result, "p", "The model was milder, but the checks below found clear warning signs, so the app raised this.", "note");
  }
  if (!root.dataset.quiz) add(result, "p", event.conclusion);
  if (event.unproven.length) list(result, "Check this yourself. The text above mentions something that was not in the material:", event.unproven);
  if (event.findings.length) add(result, "h2", root.dataset.word);
  event.findings.forEach(showFinding);
  list(result, "Found by fixed rules, not by the AI", event.warnings);
  list(result, "Left out, because there was no exact proof", event.removed.map((item) => item.title));
  list(result, "Left out after a second look", event.dropped);
  add(result, "p", "An AI model wrote this. The marked lines are real, but the model can miss things or explain them wrongly.", "note");
  status.hidden = true;
  document.getElementById("work").open = false;
}

function show(event) {
  if (event.type === "step") {
    const item = add(steps, "li", "", event.worked ? "" : "failed");
    const details = add(item, "details");
    add(details, "summary", describe(event) + (event.worked ? "" : " (did not work)"));
    add(details, "pre", event.result);
    status.textContent = "Reading what it found";
  } else if (event.type === "writing") {
    add(steps, "li", "Wrote its result");
    status.textContent = "Writing the result";
  } else if (event.type === "checking") {
    add(steps, "li", "The check found " + event.problems + (event.problems === 1 ? " thing" : " things") + " without proof, so the agent had to correct its result");
    status.textContent = "Correcting mistakes";
  } else if (event.type === "reviewing") {
    add(steps, "li", "Looked again at: " + event.title);
    status.textContent = "Taking a second look";
  } else if (event.type === "result") {
    showResult(event);
  } else if (event.type === "error") {
    status.textContent = event.text;
    status.className = "error";
  }
}

async function follow() {
  try {
    const response = await fetch("/run/" + root.dataset.run + "/events?after=" + seen);
    if (!response.ok) throw new Error();
    const data = await response.json();
    failures = 0;
    seen += data.events.length;
    data.events.forEach(show);
    if (data.finished) return;
  } catch {
    failures += 1;
    if (failures > 5) {
      status.textContent = "The app does not answer any more. Check that it is still running.";
      status.className = "error";
      return;
    }
  }
  setTimeout(follow, 1000);
}

follow();
