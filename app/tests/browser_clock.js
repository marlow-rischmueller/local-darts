// BiDi preload for tests that advance UI timers while keeping network I/O real.
const realNow = performance.now.bind(performance);
const realSetTimeout = window.setTimeout.bind(window);
const realClearTimeout = window.clearTimeout.bind(window);
const epoch = performance.timeOrigin;
const timers = new Map();
let nextId = 0;
let alarm;
let paused = false;
let offset = 0;
let frozenAt;
const now = () => paused ? frozenAt : realNow() + offset;
const dateNow = () => Math.floor(epoch + now());

performance.now = now;
Date = new Proxy(Date, {
  get: (target, key) => key === "now" ? dateNow : Reflect.get(target, key),
  construct: (target, args, subtype) => Reflect.construct(target, args.length ? args : [dateNow()], subtype),
  apply: () => new Date().toString(),
});

function nextTimer() {
  let next;
  for (const timer of timers.values()) {
    if (!next || timer.at < next.at) next = timer;
  }
  return next;
}

function schedule() {
  realClearTimeout(alarm);
  if (paused) return;
  const timer = nextTimer();
  if (timer) alarm = realSetTimeout(() => {
    try {
      if (timer.at <= now()) fire(timer);
    } finally {
      schedule();
    }
  }, Math.ceil(timer.at - now()));
}

function fire(timer) {
  timers.delete(timer.id);
  if (timer.interval) {
    timer.at += timer.interval;
    if (timer.at <= now()) timer.at = now() + timer.interval;
    timers.set(timer.id, timer);
  }
  timer.callback.apply(window, timer.args);
}

function addTimer(callback, delay, args, repeats) {
  const ms = Math.max(0, Number(delay) || 0);
  const id = ++nextId;
  timers.set(id, {id, at: now() + ms, interval: repeats ? Math.max(ms, 1) : 0, callback, args});
  schedule();
  return id;
}

window.setTimeout = (callback, delay, ...args) => addTimer(callback, delay, args, false);
window.setInterval = (callback, delay, ...args) => addTimer(callback, delay, args, true);
window.clearTimeout = window.clearInterval = (id) => {
  timers.delete(id);
  schedule();
};

window.testClock = {
  pause() {
    frozenAt = now();
    paused = true;
    schedule();
  },
  resume() {
    offset = frozenAt - realNow();
    paused = false;
    schedule();
  },
  async advance(ms, until = () => false) {
    if (!paused) throw new Error("Pause the clock before advancing it");
    const end = frozenAt + ms;
    while (!until()) {
      const timer = nextTimer();
      if (!timer || timer.at > end) {
        frozenAt = end;
        return until();
      }
      frozenAt = Math.max(frozenAt, timer.at);
      fire(timer);
      // Real task boundary: drain microtasks before selecting the next timer.
      await new Promise(resolve => realSetTimeout(resolve, 0));
    }
    return true;
  },
};
