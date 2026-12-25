// SPDX-License-Identifier: AGPL-3.0-or-later
// Desktop integration for the Mac: Automator Quick Actions in ~/Library/Services, one bundle per target format and one
// "More formats" for everything. The actions are those of the Dolphin menus (groups.js). Finder shows every service that
// accepts the clicked type, so each service lists the types of the groups that have its action.
// Every bundle we write has KumquatGenerated in its Info.plist; we only replace or delete bundles that have it.
const crypto = require('crypto');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawnSync } = require('child_process');
const { GROUPS } = require('./groups.js');
const { UTI_BY_EXT } = require('./uti.js');
const { ALIASES } = require('../conversion/catalog/formats.js');

const MARK = /<key>KumquatGenerated<\/key>\s*<true\/>/;
const PBS = '/System/Library/CoreServices/pbs';
const OSASCRIPT = '/usr/bin/osascript';
const OPEN = '/usr/bin/open';
const MORE = 'More formats with Kumquat…';
// Never taken from the system's answer: they would put a service on unrelated files.
const BROAD = new Set(['public.item', 'public.content', 'public.composite-content', 'public.data', 'public.text', 'public.source-code',
  'public.xml', 'public.archive', 'public.image', 'public.audio', 'public.movie', 'public.video', 'public.audiovisual-content', 'public.executable']);

const servicesDir = () => path.join(os.homedir(), 'Library', 'Services');

function checkExec(exec) {
  if (!Array.isArray(exec) || exec.length === 0 || !exec.every((a) => typeof a === 'string')) {
    throw new TypeError('exec must be a non-empty array of strings');
  }
  // XML cannot hold these
  if (exec.some((a) => /[\x00-\x08\x0b\x0c\x0e-\x1f]/.test(a))) throw new TypeError('exec has control characters');
}

// The services as [{ name, title, to, exts }]: exts are the source extensions the service is offered for.
function services() {
  const byTarget = new Map();
  for (const group of GROUPS) {
    for (const a of group.actions) {
      if (!byTarget.has(a.ext)) byTarget.set(a.ext, { name: a.name, title: `${a.name} with Kumquat`, to: a.ext, exts: [] });
      // a file that already is the target is not offered the conversion
      byTarget.get(a.ext).exts.push(...group.members.filter((e) => e !== a.ext));
    }
  }
  return [...byTarget.values(), { name: MORE, title: MORE, to: null, exts: GROUPS.flatMap((g) => g.members) }];
}

const bundleName = (service) => `${service.name}.workflow`;

const typesFor = (exts, table) => [...new Set(exts.flatMap((e) => table[e] || []))];

// table plus the system's answers (one per entry of exts, or null). An alias (jpeg, docm) counts for its format.
// An answer that is broad, or listed for a format of another group, is left out.
function mergeUtis(table, exts, answers) {
  const groupOfExt = (e) => GROUPS.find((g) => g.members.includes(e))?.key;
  const merged = Object.fromEntries(Object.entries(table).map(([e, types]) => [e, [...types]]));
  exts.forEach((name, i) => {
    const ext = ALIASES[name] || name;
    const type = answers[i];
    if (!merged[ext] || typeof type !== 'string' || !/^[A-Za-z0-9.-]+$/.test(type) || BROAD.has(type)) return;
    const elsewhere = Object.keys(table).some((e) => table[e].includes(type) && groupOfExt(e) !== groupOfExt(ext));
    if (!elsewhere && !merged[ext].includes(type)) merged[ext].push(type);
  });
  return merged;
}

// JavaScript for Automation cannot import UniformTypeIdentifiers ("nothing found to import"), so the framework is loaded by hand.
const ASK_TYPES = `ObjC.import('Foundation');
function run(argv) {
  $.NSBundle.bundleWithPath('/System/Library/Frameworks/UniformTypeIdentifiers.framework').load;
  var UTType = $.NSClassFromString('UTType');
  return JSON.stringify(argv.map(function (ext) {
    return ObjC.unwrap(UTType.typeWithFilenameExtension($(ext)).identifier) || null;
  }));
}`;

// The static list, plus what this Mac says each extension is. Silently the static list when it cannot be asked.
function systemUtis() {
  if (process.platform !== 'darwin') return UTI_BY_EXT;
  const exts = [...Object.keys(UTI_BY_EXT).filter((e) => e !== 'folder'), ...Object.keys(ALIASES)];
  try {
    const r = spawnSync(OSASCRIPT, ['-l', 'JavaScript', '-e', ASK_TYPES, ...exts], { encoding: 'utf8', timeout: 15000 });
    const answers = r.status === 0 ? JSON.parse(r.stdout) : null;
    return Array.isArray(answers) ? mergeUtis(UTI_BY_EXT, exts, answers) : UTI_BY_EXT;
  } catch {
    return UTI_BY_EXT;
  }
}

const shellQuote = (s) => `'${s.replace(/'/g, "'\\''")}'`;

// The shell script of one service; Finder's files arrive as "$@" (absolute paths).
// An app bundle is started through `open`; -n, so that a running Kumquat gets the files through its single-instance lock.
function script(exec, to) {
  const args = to ? [`--to=${to}`] : [];
  const bundle = /^(.*\.app)\/Contents\/MacOS\/[^/]+$/.exec(exec[0]);
  if (bundle) return `${[OPEN, '-n', '-a', shellQuote(bundle[1]), '--args', ...[...exec.slice(1), ...args].map(shellQuote)].join(' ')} "$@"\n`;
  return `nohup ${[...exec, ...args].map(shellQuote).join(' ')} "$@" </dev/null >/dev/null 2>&1 &\n`;
}

const xmlEscape = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/\r/g, '&#13;');

// JSON-like value -> property list XML. Numbers are integers.
function plistValue(v) {
  if (typeof v === 'string') return `<string>${xmlEscape(v)}</string>`;
  if (typeof v === 'boolean') return v ? '<true/>' : '<false/>';
  if (typeof v === 'number') return `<integer>${v}</integer>`;
  if (Array.isArray(v)) return `<array>${v.map(plistValue).join('\n')}</array>`;
  return `<dict>\n${Object.entries(v).map(([k, x]) => `<key>${xmlEscape(k)}</key>${plistValue(x)}`).join('\n')}\n</dict>`;
}

const plist = (value) => `<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
${plistValue(value)}
</plist>
`;

function infoPlist(service, exec, table) {
  return plist({
    NSServices: [{
      NSMenuItem: { default: service.title },
      NSMessage: 'runWorkflowAsService',
      NSRequiredContext: { NSApplicationIdentifier: 'com.apple.finder' },
      NSSendFileTypes: typesFor(service.exts, table),
    }],
    KumquatGenerated: true,
    KumquatExec: JSON.stringify(exec),
  });
}

// One "Run Shell Script" action, as Automator saves it. inputMethod 1: the input is passed as arguments.
function documentWflow(command) {
  const uuid = () => crypto.randomUUID().toUpperCase();
  const strings = { Container: 'List', Types: ['com.apple.cocoa.string'] };
  return plist({
    AMApplicationBuild: '523',
    AMApplicationVersion: '2.10',
    AMDocumentVersion: '2',
    actions: [{
      action: {
        AMAccepts: { ...strings, Optional: true },
        AMActionVersion: '2.0.3',
        AMApplication: ['Automator'],
        AMParameterProperties: { COMMAND_STRING: {}, CheckedForUserDefaultShell: {}, inputMethod: {}, shell: {}, source: {} },
        AMProvides: strings,
        ActionBundlePath: '/System/Library/Automator/Run Shell Script.action',
        ActionName: 'Run Shell Script',
        ActionParameters: { COMMAND_STRING: command, CheckedForUserDefaultShell: true, inputMethod: 1, shell: '/bin/bash', source: '' },
        BundleIdentifier: 'com.apple.RunShellScript',
        CFBundleVersion: '2.0.3',
        CanShowSelectedItemsWhenRun: false,
        CanShowWhenRun: true,
        Category: ['AMCategoryUtilities'],
        'Class Name': 'RunShellScriptAction',
        InputUUID: uuid(),
        Keywords: ['Shell', 'Script', 'Command', 'Run', 'Unix'],
        OutputUUID: uuid(),
        UUID: uuid(),
        UnlocalizedApplications: ['Automator'],
        arguments: {},
        isViewVisible: 1,
      },
      isViewVisible: 1,
    }],
    connectors: {},
    workflowMetaData: {
      applicationBundleID: 'com.apple.finder',
      applicationBundleIDsByPath: { '/System/Library/CoreServices/Finder.app': 'com.apple.finder' },
      inputTypeIdentifier: 'com.apple.Automator.fileSystemObject',
      outputTypeIdentifier: 'com.apple.Automator.nothing',
      presentationMode: 15,
      processesInput: 0,
      serviceApplicationBundleID: 'com.apple.finder',
      serviceApplicationPath: '/System/Library/CoreServices/Finder.app',
      serviceInputTypeIdentifier: 'com.apple.Automator.fileSystemObject',
      serviceOutputTypeIdentifier: 'com.apple.Automator.nothing',
      serviceProcessesInput: 0,
      useAutomaticInputType: 0,
      workflowTypeIdentifier: 'com.apple.Automator.servicesMenu',
    },
  });
}

const lstat = (file) => { try { return fs.lstatSync(file); } catch { return null; } };

// The Info.plist text of a bundle of ours, else null. Symlinks are not followed.
function ownedInfo(bundle) {
  const info = path.join(bundle, 'Contents', 'Info.plist');
  try {
    if (!lstat(bundle)?.isDirectory() || !lstat(path.dirname(info))?.isDirectory() || !lstat(info)?.isFile()) return null;
    const text = fs.readFileSync(info, 'utf8');
    return MARK.test(text) ? text : null;
  } catch {
    return null;
  }
}

// Every bundle of ours in the folder, those of an older version included.
function ownedBundles(dir) {
  let names;
  try { names = fs.readdirSync(dir); } catch { return []; }
  return names.filter((n) => n.endsWith('.workflow') && !n.startsWith('.')).map((n) => path.join(dir, n)).filter((b) => ownedInfo(b) !== null);
}

// Built beside the target and renamed into place, so that a half-written bundle is never there.
function writeBundle(bundle, files) {
  const dir = path.dirname(bundle);
  const tmp = fs.mkdtempSync(path.join(dir, '.kumquat-new-'));
  let old = null;
  try {
    fs.chmodSync(tmp, 0o755);
    fs.mkdirSync(path.join(tmp, 'Contents'));
    for (const [name, content] of Object.entries(files)) fs.writeFileSync(path.join(tmp, 'Contents', name), content);
    if (lstat(bundle)) {
      old = `${tmp}-old`;
      fs.renameSync(bundle, old);
    }
    fs.renameSync(tmp, bundle);
  } catch (err) {
    if (old && !lstat(bundle)) fs.renameSync(old, bundle);
    fs.rmSync(tmp, { recursive: true, force: true });
    throw err;
  }
  if (old) fs.rmSync(old, { recursive: true, force: true });
}

// Ask macOS to re-read the services. Failure is ignored.
function updateServices() {
  if (!fs.existsSync(PBS)) return;
  try { spawnSync(PBS, ['-update'], { stdio: 'ignore', timeout: 20000 }); } catch { /* ignore */ }
}

// The workflows as [{ name, content }] (content: document.wflow), without writing them.
function serviceMenus(exec) {
  checkExec(exec);
  return services().map((s) => ({ name: bundleName(s), content: documentWflow(script(exec, s.to)) }));
}

// No package puts Quick Actions in place on the Mac.
const menuFromPackage = () => false;

// -> the bundles written.
function installMenu({ exec } = {}) {
  checkExec(exec);
  const dir = servicesDir();
  const list = services().map((s) => ({ service: s, bundle: path.join(dir, bundleName(s)) }));
  // Refuse before writing anything if a target exists and is not ours.
  for (const { bundle } of list) {
    if (lstat(bundle) && ownedInfo(bundle) === null) throw new Error(`${bundle} exists and was not written by Kumquat`);
  }
  const table = systemUtis();
  fs.mkdirSync(dir, { recursive: true });
  for (const { service, bundle } of list) {
    writeBundle(bundle, { 'Info.plist': infoPlist(service, exec, table), 'document.wflow': documentWflow(script(exec, service.to)) });
  }
  const written = list.map((x) => x.bundle);
  for (const stale of ownedBundles(dir)) {
    if (!written.includes(stale)) fs.rmSync(stale, { recursive: true, force: true });
  }
  updateServices();
  return written;
}

function removeMenu() {
  const removed = ownedBundles(servicesDir());
  for (const bundle of removed) fs.rmSync(bundle, { recursive: true, force: true });
  if (removed.length) updateServices();
  return removed;
}

// All services present and ours, all starting the same program, which is still there.
function menuInstalled() {
  const execs = new Set();
  for (const s of services()) {
    const info = ownedInfo(path.join(servicesDir(), bundleName(s)));
    const recorded = info && /<key>KumquatExec<\/key>\s*<string>([^<]*)<\/string>/.exec(info);
    if (!recorded) return false;
    execs.add(recorded[1]);
  }
  if (execs.size !== 1) return false;
  try {
    const xml = [...execs][0].replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&#13;/g, '\r').replace(/&amp;/g, '&');
    const program = JSON.parse(xml)[0];
    return !path.isAbsolute(program) || fs.existsSync(program);
  } catch {
    return false;
  }
}

module.exports = { installMenu, removeMenu, menuInstalled, menuFromPackage, serviceMenus, services, mergeUtis, script, UTI_BY_EXT };
