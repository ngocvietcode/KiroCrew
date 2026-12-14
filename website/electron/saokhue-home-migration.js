// Move a data home left by the MyIQ-named builds (~/.myiq) to the Sao Khuê one
// (~/.vpbank/saokhue), once -- the same rule as the backend's
// src/kiro_crew/saokhue_home_migration.py, run here first because the shell reads
// the data home before it starts the backend:
//   - a Sao Khuê directory already there is kept beside it as "<name>.pre-myiq"
//     (an empty one is removed), so nothing is deleted;
//   - a move that fails leaves both directories as they are, and this app uses
//     ~/.myiq for the launch. KIROCREW_HOME is set to it so the backend it starts
//     reads the same home instead of trying the move itself.
// The moved home carries .moved-from-myiq; the backend rewrites the old paths and
// ids inside it and removes the marker.

const nodeFs = require("fs");
const nodePath = require("path");

const LEGACY_DATA_HOME = ".myiq";
const MOVED_MARKER = ".moved-from-myiq";
const BACKUP_SUFFIX = ".pre-myiq";

function isDir(fs, p) {
  try {
    return fs.statSync(p).isDirectory();
  } catch {
    return false;
  }
}

function clear(fs, target, log) {
  try {
    fs.rmdirSync(target);
    return;
  } catch {
    // not empty: keep it as a backup
  }
  let backup = target + BACKUP_SUFFIX;
  for (let n = 1; fs.existsSync(backup); n += 1) backup = `${target}${BACKUP_SUFFIX}-${n}`;
  fs.renameSync(target, backup);
  log(`Kept the earlier ${target} as ${backup}`);
}

/**
 * The data home to use: target, after moving ~/.myiq into it if it is there.
 * @returns {string}
 */
function settleDataHome({ target, env = process.env, fs = nodeFs, path = nodePath, log = console.warn }) {
  const legacy = path.join(path.dirname(path.dirname(target)), LEGACY_DATA_HOME);
  if (!isDir(fs, legacy)) return target;
  try {
    if (fs.existsSync(target)) clear(fs, target, log);
    fs.mkdirSync(path.dirname(target), { recursive: true });
    fs.renameSync(legacy, target);
  } catch (error) {
    if (!fs.existsSync(legacy) && isDir(fs, target)) return target; // the backend moved it first
    log(`Could not move ${legacy} to ${target} (${error.message}); using ${legacy}`);
    env.KIROCREW_HOME = legacy;
    return legacy;
  }
  try {
    fs.writeFileSync(path.join(target, MOVED_MARKER), legacy, "utf8");
  } catch (error) {
    log(`Could not mark ${target} as moved from ${legacy}: ${error.message}`);
  }
  log(`Moved ${legacy} to ${target}`);
  return target;
}

module.exports = { settleDataHome, MOVED_MARKER, BACKUP_SUFFIX };
