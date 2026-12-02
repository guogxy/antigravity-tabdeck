/**
 * Pure recursive split/tab tree operations for Chrome-like tabs:
 * reorder, drag-to-merge across panes, drag-to-split on any edge, resize, and presets.
 */

let idCounter = 100;
function nextId(prefix) {
  idCounter += 1;
  return `${prefix}-${Date.now().toString(36)}-${idCounter}`;
}

export function cloneNode(node) {
  return JSON.parse(JSON.stringify(node));
}

export function listPanes(node, out = []) {
  if (!node) return out;
  if (node.type === 'pane') {
    out.push(node);
  } else if (node.type === 'split' && Array.isArray(node.children)) {
    for (const c of node.children) listPanes(c, out);
  }
  return out;
}

export function findPane(node, paneId) {
  if (!node) return null;
  if (node.type === 'pane') return node.id === paneId ? node : null;
  for (const c of node.children || []) {
    const found = findPane(c, paneId);
    if (found) return found;
  }
  return null;
}

export function allOpenTabs(node) {
  const seen = new Set();
  const ordered = [];
  for (const pane of listPanes(node)) {
    for (const cid of pane.tabs || []) {
      if (!seen.has(cid)) {
        seen.add(cid);
        ordered.push(cid);
      }
    }
  }
  return ordered;
}

function normalizeSizes(sizes, count) {
  if (!Array.isArray(sizes) || sizes.length !== count) {
    return Array.from({ length: count }, () => +(100 / count).toFixed(2));
  }
  const sum = sizes.reduce((a, b) => a + (Number(b) || 0), 0);
  if (sum <= 0) return Array.from({ length: count }, () => +(100 / count).toFixed(2));
  return sizes.map((v) => +(((Number(v) || 0) / sum) * 100).toFixed(2));
}

export function pruneTree(node) {
  if (!node) return null;
  if (node.type === 'pane') {
    const tabs = Array.isArray(node.tabs) ? node.tabs.filter(Boolean) : [];
    const active = tabs.includes(node.activeTab) ? node.activeTab : (tabs[0] || null);
    return { ...node, tabs, activeTab: active };
  }
  if (node.type === 'split') {
    const rawChildren = [];
    const rawSizes = normalizeSizes(node.sizes, (node.children || []).length);
    for (let i = 0; i < (node.children || []).length; i += 1) {
      const pruned = pruneTree(node.children[i]);
      if (!pruned) continue;
      // Drop empty pane when siblings exist
      if (pruned.type === 'pane' && pruned.tabs.length === 0) continue;
      // Flatten same-direction split
      if (pruned.type === 'split' && pruned.direction === node.direction) {
        const subSizes = normalizeSizes(pruned.sizes, pruned.children.length);
        for (let j = 0; j < pruned.children.length; j += 1) {
          rawChildren.push(pruned.children[j]);
          rawSizes.push(rawSizes[i] * (subSizes[j] / 100));
        }
      } else {
        rawChildren.push(pruned);
      }
    }
    if (rawChildren.length === 0) {
      return { type: 'pane', id: nextId('pane'), tabs: [], activeTab: null };
    }
    if (rawChildren.length === 1) {
      return rawChildren[0];
    }
    const finalSizes = normalizeSizes(
      rawChildren.length === (node.children || []).length ? node.sizes : null,
      rawChildren.length
    );
    return { ...node, children: rawChildren, sizes: finalSizes };
  }
  return node;
}

export function openTabInPane(root, paneId, convId) {
  const tree = cloneNode(root);
  const panes = listPanes(tree);
  const target = findPane(tree, paneId) || panes[0];
  if (!target) {
    return { root: { type: 'pane', id: 'pane-1', tabs: [convId], activeTab: convId }, activePaneId: 'pane-1' };
  }
  if (!target.tabs.includes(convId)) {
    target.tabs.push(convId);
  }
  target.activeTab = convId;
  return { root: tree, activePaneId: target.id };
}

export function activateTab(root, paneId, convId) {
  const tree = cloneNode(root);
  const pane = findPane(tree, paneId);
  if (pane && pane.tabs.includes(convId)) {
    pane.activeTab = convId;
  }
  return { root: tree, activePaneId: pane ? pane.id : paneId };
}

export function closeTabInPane(root, paneId, convId) {
  const tree = cloneNode(root);
  const pane = findPane(tree, paneId);
  if (!pane) return { root: tree, activePaneId: paneId };
  const idx = pane.tabs.indexOf(convId);
  if (idx === -1) return { root: tree, activePaneId: paneId };
  pane.tabs.splice(idx, 1);
  if (pane.activeTab === convId) {
    pane.activeTab = pane.tabs[Math.min(idx, pane.tabs.length - 1)] || null;
  }
  const pruned = pruneTree(tree);
  const panes = listPanes(pruned);
  const nextActive = findPane(pruned, paneId) ? paneId : (panes[0]?.id || 'pane-1');
  return { root: pruned, activePaneId: nextActive };
}

export function closeOtherTabsInPane(root, paneId, keepConvId) {
  const tree = cloneNode(root);
  const pane = findPane(tree, paneId);
  if (!pane) return { root: tree, activePaneId: paneId };
  pane.tabs = pane.tabs.includes(keepConvId) ? [keepConvId] : [];
  pane.activeTab = pane.tabs[0] || null;
  return { root: tree, activePaneId: pane.id };
}

export function moveTabToPane(root, fromPaneId, convId, toPaneId, insertIndex = -1) {
  const tree = cloneNode(root);
  const target = findPane(tree, toPaneId);
  if (!target) return { root: tree, activePaneId: toPaneId };

  // Reorder inside the same pane
  if (fromPaneId === toPaneId) {
    const oldIdx = target.tabs.indexOf(convId);
    if (oldIdx === -1) return { root: tree, activePaneId: toPaneId };
    target.tabs.splice(oldIdx, 1);
    let idx = insertIndex;
    if (idx < 0 || idx > target.tabs.length) idx = target.tabs.length;
    else if (oldIdx < idx) idx = Math.max(0, idx - 1);
    target.tabs.splice(idx, 0, convId);
    target.activeTab = convId;
    return { root: tree, activePaneId: toPaneId };
  }

  // Remove from source pane if moving between panes
  if (fromPaneId) {
    const source = findPane(tree, fromPaneId);
    if (source) {
      const sIdx = source.tabs.indexOf(convId);
      if (sIdx !== -1) {
        source.tabs.splice(sIdx, 1);
        if (source.activeTab === convId) {
          source.activeTab = source.tabs[Math.min(sIdx, source.tabs.length - 1)] || null;
        }
      }
    }
  }

  // Insert into target pane (dedup if already present)
  const existingIdx = target.tabs.indexOf(convId);
  if (existingIdx !== -1) target.tabs.splice(existingIdx, 1);
  if (insertIndex >= 0 && insertIndex <= target.tabs.length) {
    target.tabs.splice(insertIndex, 0, convId);
  } else {
    target.tabs.push(convId);
  }
  target.activeTab = convId;

  const pruned = pruneTree(tree);
  return { root: pruned, activePaneId: target.id };
}

function replaceNode(node, targetId, replacement) {
  if (node.id === targetId) return replacement;
  if (node.type === 'split') {
    return {
      ...node,
      children: node.children.map((c) => replaceNode(c, targetId, replacement)),
    };
  }
  return node;
}

export function splitPaneWithTab(root, fromPaneId, convId, targetPaneId, side) {
  const tree = cloneNode(root);
  const target = findPane(tree, targetPaneId);
  if (!target) return { root: tree, activePaneId: targetPaneId };

  // Prevent splitting a single-tab pane with its own sole tab
  if (fromPaneId && fromPaneId === targetPaneId && target.tabs.length <= 1 && target.tabs[0] === convId) {
    return { root: tree, activePaneId: targetPaneId };
  }

  // Remove from source pane first if dragged from an open pane
  if (fromPaneId) {
    const src = findPane(tree, fromPaneId);
    if (src) {
      const idx = src.tabs.indexOf(convId);
      if (idx !== -1) {
        src.tabs.splice(idx, 1);
        if (src.activeTab === convId) {
          src.activeTab = src.tabs[Math.min(idx, src.tabs.length - 1)] || null;
        }
      }
    }
  }

  const newPane = {
    type: 'pane',
    id: nextId('pane'),
    tabs: [convId],
    activeTab: convId,
  };

  const direction = side === 'left' || side === 'right' ? 'row' : 'column';
  const before = side === 'left' || side === 'top';
  const updatedTarget = findPane(tree, targetPaneId);
  const splitNode = {
    type: 'split',
    id: nextId('split'),
    direction,
    sizes: [50, 50],
    children: before ? [newPane, updatedTarget] : [updatedTarget, newPane],
  };

  const replaced = replaceNode(tree, targetPaneId, splitNode);
  const pruned = pruneTree(replaced);
  return { root: pruned, activePaneId: newPane.id };
}

export function updateSplitSizes(root, splitId, newSizes) {
  const tree = cloneNode(root);
  function walk(node) {
    if (node.type === 'split') {
      if (node.id === splitId && Array.isArray(newSizes) && newSizes.length === node.children.length) {
        node.sizes = normalizeSizes(newSizes, node.children.length);
      } else {
        for (const c of node.children) walk(c);
      }
    }
  }
  walk(tree);
  return tree;
}

export function applyPresetLayout(root, preset, fallbackIds = []) {
  const open = allOpenTabs(root);
  const pool = [...open];
  for (const id of fallbackIds) {
    if (!pool.includes(id)) pool.push(id);
  }

  if (preset === 'single') {
    const tabs = open.length > 0 ? open : pool.slice(0, 4);
    return {
      root: { type: 'pane', id: 'pane-1', tabs, activeTab: tabs[0] || null },
      activePaneId: 'pane-1',
    };
  }

  if (preset === 'split-2') {
    const first = pool[0] ? [pool[0]] : [];
    const second = pool[1] ? [pool[1], ...pool.slice(2)] : [];
    if (!second.length) {
      return {
        root: { type: 'pane', id: 'pane-1', tabs: first, activeTab: first[0] || null },
        activePaneId: 'pane-1',
      };
    }
    return {
      root: {
        type: 'split',
        id: nextId('split'),
        direction: 'row',
        sizes: [50, 50],
        children: [
          { type: 'pane', id: 'pane-1', tabs: first, activeTab: first[0] },
          { type: 'pane', id: 'pane-2', tabs: second, activeTab: second[0] },
        ],
      },
      activePaneId: 'pane-1',
    };
  }

  if (preset === 'split-3') {
    const buckets = [0, 1, 2].map((i) => (pool[i] ? [pool[i]] : []));
    for (let i = 3; i < pool.length; i += 1) buckets[2].push(pool[i]);
    const nonEmpty = buckets.filter((b) => b.length > 0);
    if (nonEmpty.length <= 1) return applyPresetLayout(root, 'single', fallbackIds);
    const sz = +(100 / nonEmpty.length).toFixed(2);
    return {
      root: {
        type: 'split',
        id: nextId('split'),
        direction: 'row',
        sizes: nonEmpty.map(() => sz),
        children: nonEmpty.map((tabs, i) => ({
          type: 'pane',
          id: `pane-${i + 1}`,
          tabs,
          activeTab: tabs[0],
        })),
      },
      activePaneId: 'pane-1',
    };
  }

  if (preset === 'grid-2x2') {
    if (pool.length < 2) return applyPresetLayout(root, 'single', fallbackIds);
    if (pool.length < 3) return applyPresetLayout(root, 'split-2', fallbackIds);
    const p1 = [pool[0]];
    const p2 = [pool[1]];
    const p3 = [pool[2]];
    const p4 = pool[3] ? [pool[3], ...pool.slice(4)] : [];
    const topRow = {
      type: 'split',
      id: nextId('split'),
      direction: 'row',
      sizes: [50, 50],
      children: [
        { type: 'pane', id: 'pane-1', tabs: p1, activeTab: p1[0] },
        { type: 'pane', id: 'pane-2', tabs: p2, activeTab: p2[0] },
      ],
    };
    const bottomRow = p4.length
      ? {
          type: 'split',
          id: nextId('split'),
          direction: 'row',
          sizes: [50, 50],
          children: [
            { type: 'pane', id: 'pane-3', tabs: p3, activeTab: p3[0] },
            { type: 'pane', id: 'pane-4', tabs: p4, activeTab: p4[0] },
          ],
        }
      : { type: 'pane', id: 'pane-3', tabs: p3, activeTab: p3[0] };
    return {
      root: {
        type: 'split',
        id: nextId('split'),
        direction: 'column',
        sizes: [50, 50],
        children: [topRow, bottomRow],
      },
      activePaneId: 'pane-1',
    };
  }

  return { root, activePaneId: listPanes(root)[0]?.id || 'pane-1' };
}
