export function moveEntry(order, entry, target) {
  const from = order.indexOf(entry);
  const to = order.indexOf(target);
  if (from < 0 || to < 0 || from === to) return order;
  const result = [...order];
  result.splice(from, 1);
  result.splice(to, 0, entry);
  return result;
}

export function syncOrder(order, entries) {
  return [...order.filter((entry) => entries.includes(entry)),
    ...entries.filter((entry) => !order.includes(entry))];
}
