const TOLERANCE = 0.5;

function outside(inner, outer) {
  const distances = {
    left: outer.left - inner.left,
    right: inner.right - outer.right,
    top: outer.top - inner.top,
    bottom: inner.bottom - outer.bottom,
  };
  return Object.fromEntries(Object.entries(distances)
    .filter(([, px]) => px > TOLERANCE)
    .map(([edge, px]) => [edge, Math.round(px * 1000) / 1000]));
}

function elementName(element) {
  return [element.localName, ...element.classList].join('.');
}

function protrusions(container, bounds) {
  const findings = [];
  for (const element of container.querySelectorAll('*')) {
    for (const rect of element.getClientRects()) {
      if (!rect.width || !rect.height) continue;
      const edges = outside(rect, bounds);
      if (Object.keys(edges).length) {
        findings.push({
          element: elementName(element),
          fixtureText: element.textContent?.replace(/\s+/g, ' ').trim().slice(0, 160) ?? '',
          edges,
        });
      }
    }
  }
  return findings;
}

export function paddingIntrusions(root) {
  const findings = [];
  for (const container of root.querySelectorAll('.content-scroll, .float.plate, .float .plate')) {
    const bounds = container.getBoundingClientRect();
    const css = getComputedStyle(container);
    const inset = side => parseFloat(css[`border${side}Width`]) + parseFloat(css[`padding${side}`]);
    const content = {
      top: bounds.top + inset('Top'),
      right: bounds.right - inset('Right'),
      bottom: bounds.bottom - inset('Bottom'),
      left: bounds.left + inset('Left'),
    };
    findings.push(...protrusions(container, content).map(finding => ({
      container: elementName(container), ...finding,
    })));
  }
  return findings;
}

export function appearanceGeometry(stage) {
  const bounds = stage.getBoundingClientRect();
  const elements = {
    host: stage.querySelector('.ps-host'),
    dot: stage.querySelector('.dot'),
    dock: stage.querySelector('.dock'),
    dotCaption: stage.querySelector('.ps-cap'),
    capsule: stage.querySelector('.capsule'),
    capsuleCaption: stage.querySelector('.ps-group .ps-cap'),
    dockCaption: stage.lastElementChild,
  };
  const boxes = Object.fromEntries(Object.entries(elements).map(([name, node]) => [name, node.getBoundingClientRect()]));
  const caret = stage.querySelector('.ps-caret').getBoundingClientRect();
  const expectedLeft = caret.right - bounds.left + 6;
  const expectedTop = caret.bottom - bounds.top + 2;
  const actualLeft = boxes.dot.left - bounds.left;
  const actualTop = boxes.dot.top - bounds.top;
  const captionLeft = boxes.dotCaption.left - bounds.left;
  const captionTop = boxes.dotCaption.top - bounds.top;
  const offsets = {
    dotLeft: actualLeft - expectedLeft,
    dotTop: actualTop - expectedTop,
    captionLeft: captionLeft - (actualLeft - 10),
    captionTop: captionTop - (actualTop + 34),
  };
  const stack = Object.entries(boxes);
  const overlaps = [];
  for (const [index, [first, box]] of stack.entries()) {
    for (const [second, other] of stack.slice(index + 1)) {
      const width = Math.min(box.right, other.right) - Math.max(box.left, other.left);
      const height = Math.min(box.bottom, other.bottom) - Math.max(box.top, other.top);
      if (width > TOLERANCE && height > TOLERANCE) overlaps.push(`${first} × ${second}`);
    }
  }
  return {
    passed: Object.values(offsets).every(px => Math.abs(px) <= TOLERANCE) && elements.dot.style.zIndex === '4',
    dot: { left: actualLeft, top: actualTop, zIndex: elements.dot.style.zIndex },
    caption: { left: captionLeft, top: captionTop },
    offsets,
    outside: protrusions(stage, bounds),
    overlaps,
    unexpectedOverlaps: overlaps.filter(pair => pair !== 'host × dot'),
    capsule: {
      width: boxes.capsule.width,
      rightMargin: bounds.right - boxes.capsule.right,
      dotClearance: boxes.capsule.left - boxes.dot.right,
    },
  };
}
