const { describe, it } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("fs");
const os = require("os");
const path = require("path");
const { settleDataHome, MOVED_MARKER, BACKUP_SUFFIX } = require("../saokhue-home-migration");

function tempHome() {
  return fs.mkdtempSync(path.join(os.tmpdir(), "saokhue-home-"));
}

const quiet = () => {};

describe("settleDataHome", () => {
  it("returns the target untouched when there is no ~/.myiq", () => {
    const home = tempHome();
    const target = path.join(home, ".vpbank", "saokhue");
    assert.equal(settleDataHome({ target, env: {}, log: quiet }), target);
    assert.equal(fs.existsSync(target), false);
  });

  it("moves ~/.myiq into place, keeps an earlier home as a backup and marks the move", () => {
    const home = tempHome();
    const legacy = path.join(home, ".myiq");
    const target = path.join(home, ".vpbank", "saokhue");
    fs.mkdirSync(legacy);
    fs.writeFileSync(path.join(legacy, "config.json"), "{}");
    fs.mkdirSync(target, { recursive: true });
    fs.writeFileSync(path.join(target, "old.json"), "{}");

    assert.equal(settleDataHome({ target, env: {}, log: quiet }), target);

    assert.equal(fs.existsSync(legacy), false);
    assert.ok(fs.existsSync(path.join(target, "config.json")));
    assert.ok(fs.existsSync(path.join(target + BACKUP_SUFFIX, "old.json")));
    assert.equal(fs.readFileSync(path.join(target, MOVED_MARKER), "utf8"), legacy);
  });

  it("uses ~/.myiq and pins KIROCREW_HOME to it when the move fails", () => {
    const home = tempHome();
    const legacy = path.join(home, ".myiq");
    const target = path.join(home, ".vpbank", "saokhue");
    fs.mkdirSync(legacy);
    const refusing = { ...fs, renameSync: () => { throw new Error("in use"); } };
    const env = {};

    assert.equal(settleDataHome({ target, env, fs: refusing, log: quiet }), legacy);
    assert.equal(env.KIROCREW_HOME, legacy);
    assert.ok(fs.existsSync(legacy));
  });
});
