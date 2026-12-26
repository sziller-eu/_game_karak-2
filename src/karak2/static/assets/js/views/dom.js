// Tiny element builder. Text is only ever inserted as text nodes (never as markup), so
// nothing the server or another participant sends can inject HTML.

// The XML namespace that makes an element SVG. It is an identifier, never fetched.
const SVG_NAMESPACE = "http://www.w3.org/2000/svg";

export function h(tag, props = {}, ...children) {
  return build(document.createElement(tag), props, children);
}

/** Like ``h``, for SVG elements. */
export function s(tag, props = {}, ...children) {
  return build(document.createElementNS(SVG_NAMESPACE, tag), props, children);
}

function build(element, props, children) {
  for (const [key, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) {
      continue;
    }
    if (key === "class") {
      element.setAttribute("class", value); // SVG has no writable className
    } else if (key.startsWith("on") && typeof value === "function") {
      element.addEventListener(key.slice(2), value);
    } else if (value === true) {
      element.setAttribute(key, "");
    } else {
      element.setAttribute(key, String(value));
    }
  }
  append(element, children);
  return element;
}

export function append(element, children) {
  for (const child of children.flat()) {
    if (child === null || child === undefined || child === false) {
      continue;
    }
    element.append(typeof child === "string" || typeof child === "number" ? document.createTextNode(String(child)) : child);
  }
}

export function replaceChildren(element, ...children) {
  element.replaceChildren();
  append(element, children);
}
