// Node 24 resolves an explicitly supplied directory through index.js.
// Keep `node --test vision/tests/web/` usable without npm or configuration.
require('./board.test.mjs');
require('./view.test.mjs');
require('./occlusion.test.mjs');
