// SPDX-License-Identifier: AGPL-3.0-or-later
// The Finder Quick Actions. Runs on Linux too: only HOME is used.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const path = require('path');
const { spawnSync } = require('child_process');
const finder = require('../../../src/features/desktop/finder.js');
const { GROUPS } = require('../../../src/features/desktop/groups.js');
const { UTI_BY_EXT } = require('../../../src/features/desktop/uti.js');
const { TARGET_ORDER } = require('../../../src/features/conversion/catalog/formats.js');
const { sandbox } = require('./helpers.js');

const ENV = { PATH: process.env.PATH };                  // the sandbox empties PATH
const HAVE_PYTHON = spawnSync('python3', ['-c', 'import plistlib']).status === 0;
const needsPython = { skip: !HAVE_PYTHON && 'python3 not installed' };

// Property list files -> their values, read by python's plistlib.
function readPlists(files) {
  const code = 'import json,plistlib,sys\nprint(json.dumps([plistlib.load(open(f,"rb")) for f in sys.argv[1:]]))';
  const r = spawnSync('python3', ['-I', '-c', code, ...files], { encoding: 'utf8', maxBuffer: 1 << 24, env: ENV });
  assert.equal(r.status, 0, `${r.error || r.signal}: ${r.stderr}`);
  return JSON.parse(r.stdout);
}

const services = (root) => path.join(root, 'home', 'Library', 'Services');
const bundleOf = (root, name) => path.join(services(root), `${name}.workflow`);
const infoFile = (bundle) => path.join(bundle, 'Contents', 'Info.plist');
const wflowFile = (bundle) => path.join(bundle, 'Contents', 'document.wflow');

// A program that exists, at a path with everything a shell or XML could trip over.
function program(root, name = 'My "Apps" $HOME `x` it\'s <&> 100%\\') {
  const file = path.join(root, name, 'kumquat');
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, '#!/bin/sh\nfor a in "$0" "$@"; do printf \'%s\\0\' "$a"; done > "$OUT.tmp"\nmv "$OUT.tmp" "$OUT"\n', { mode: 0o755 });
  return file;
}

function run(command, files, out) {
  const r = spawnSync('/bin/bash', ['-c', `${command}wait\n`, 'bash', ...files], { env: { PATH: '/usr/bin:/bin', OUT: out } });
  assert.equal(r.status, 0, String(r.stderr));
  return fs.readFileSync(out, 'utf8').split('\0').slice(0, -1);
}

const FILES = ['/tmp/a b.docx', "/tmp/it's \"q\" $(touch nope) `y`;&.pdf", '/tmp/new\nline', '/tmp/-dash'];

test('every catalog source extension has a specific type', () => {
  for (const ext of Object.keys(TARGET_ORDER)) assert.ok(UTI_BY_EXT[ext]?.length, ext);
  const broad = ['public.item', 'public.data', 'public.text', 'public.content', 'public.image', 'public.audio', 'public.movie', 'public.archive'];
  for (const t of Object.values(UTI_BY_EXT).flat()) assert.ok(!broad.includes(t), t);
});

test('each type is offered exactly its group actions (without its own format) and More formats', () => {
  const list = finder.services();
  for (const g of GROUPS) {
    for (const ext of g.members) {
      for (const type of UTI_BY_EXT[ext]) {
        const offered = list.filter((s) => s.exts.some((e) => UTI_BY_EXT[e].includes(type))).map((s) => s.to);
        const expected = [...g.actions.map((a) => a.ext).filter((t) => t !== ext), null];
        assert.deepEqual(offered.sort(), expected.sort(), `${ext} ${type}`);
        assert.ok(offered.length >= 2 && offered.length <= 8, `${ext}: ${offered.length}`);
      }
    }
  }
});

test('the system answers are added, but not broad ones or another group\'s type', () => {
  const merged = finder.mergeUtis(UTI_BY_EXT, ['srt', 'vtt', 'opus', 'jpeg', 'flv'], ['dyn.ah62d4', 'public.plain-text', 'public.data', 'public.jpeg', null]);
  assert.ok(merged.srt.includes('dyn.ah62d4'));
  assert.deepEqual(merged.vtt, UTI_BY_EXT.vtt);
  assert.deepEqual(merged.opus, UTI_BY_EXT.opus);
  assert.deepEqual(merged.jpg, ['public.jpeg']);
  assert.ok(!UTI_BY_EXT.srt.includes('dyn.ah62d4'), 'the static list is not changed');
});

test('install writes well-formed bundles with the keys Finder needs', needsPython, (t) => {
  const { root } = sandbox(t);
  const exec = [program(root)];
  assert.equal(finder.menuInstalled(), false);
  const written = finder.installMenu({ exec });
  assert.deepEqual(written, finder.services().map((s) => bundleOf(root, s.name)));
  assert.ok(written.includes(bundleOf(root, 'Convert to PDF')));
  assert.ok(written.includes(bundleOf(root, 'Extract to folder')));
  assert.equal(finder.menuInstalled(), true);
  assert.equal(finder.menuFromPackage(), false);
  assert.deepEqual(fs.readdirSync(services(root)).sort(), written.map((b) => path.basename(b)).sort(), 'no temporary folders');
  const infos = readPlists(written.map(infoFile));
  const flows = readPlists(written.map(wflowFile));
  finder.services().forEach((s, i) => {
    const [entry] = infos[i].NSServices;
    assert.equal(entry.NSMenuItem.default, s.title);
    assert.equal(entry.NSMessage, 'runWorkflowAsService');
    assert.equal(entry.NSRequiredContext.NSApplicationIdentifier, 'com.apple.finder');
    assert.ok(entry.NSSendFileTypes.length);
    assert.equal(infos[i].KumquatGenerated, true);
    const { ActionParameters } = flows[i].actions[0].action;
    assert.equal(ActionParameters.inputMethod, 1);
    assert.equal(ActionParameters.shell, '/bin/bash');
    assert.equal(ActionParameters.COMMAND_STRING, finder.script(exec, s.to));
    assert.equal(flows[i].workflowMetaData.serviceInputTypeIdentifier, 'com.apple.Automator.fileSystemObject');
    assert.equal(flows[i].workflowMetaData.workflowTypeIdentifier, 'com.apple.Automator.servicesMenu');
  });
  const pdf = infos[finder.services().findIndex((s) => s.to === 'pdf')].NSServices[0];
  assert.equal(pdf.NSMenuItem.default, 'Convert to PDF with Kumquat');
  assert.ok(!pdf.NSSendFileTypes.includes('com.adobe.pdf'));
  assert.ok(infos.at(-1).NSServices[0].NSSendFileTypes.includes('public.folder'));
});

test('a plain program gets the arguments and files unchanged', (t) => {
  const { root } = sandbox(t);
  const exec = [program(root), '--note=a b\'c'];
  const out = path.join(root, 'out');
  assert.deepEqual(run(finder.script(exec, 'pdf'), FILES, out), [...exec, '--to=pdf', ...FILES]);
  assert.deepEqual(run(finder.script(exec, null), FILES, out), [...exec, ...FILES]);
});

test('an app bundle is started through open -n -a', (t) => {
  const { root } = sandbox(t);
  const app = path.join(root, "My 'Apps' $x", 'Kumquat.app');
  const fake = program(root, 'fake');
  const command = finder.script([`${app}/Contents/MacOS/Kumquat`], 'pdf');
  assert.ok(command.startsWith('/usr/bin/open -n -a '), command);
  const out = path.join(root, 'out');
  assert.deepEqual(run(command.replace('/usr/bin/open', fake), FILES, out), [fake, '-n', '-a', app, '--args', '--to=pdf', ...FILES]);
  const more = finder.script([`${app}/Contents/MacOS/Kumquat`], null).replace('/usr/bin/open', fake);
  assert.deepEqual(run(more, FILES, out), [fake, '-n', '-a', app, '--args', ...FILES]);
});

test('install is repeatable, and menuInstalled notices a missing bundle or program', (t) => {
  const { root } = sandbox(t);
  const first = program(root, 'one');
  const second = program(root, 'two & <three>');
  finder.installMenu({ exec: [first] });
  finder.installMenu({ exec: [second] });
  assert.equal(finder.menuInstalled(), true);
  fs.rmSync(second);
  assert.equal(finder.menuInstalled(), false);
  finder.installMenu({ exec: [first] });
  fs.rmSync(bundleOf(root, 'Convert to PDF'), { recursive: true });
  assert.equal(finder.menuInstalled(), false);
});

test('a bad exec is rejected before anything is written', (t) => {
  const { root } = sandbox(t);
  for (const exec of [[], 'kumquat', ['ok', 3], ['a\x01']]) assert.throws(() => finder.installMenu({ exec }), TypeError);
  assert.equal(fs.existsSync(services(root)), false);
});

test('a foreign bundle is neither overwritten nor deleted', (t) => {
  const { root } = sandbox(t);
  const foreign = bundleOf(root, 'Convert to PDF');
  fs.mkdirSync(path.dirname(infoFile(foreign)), { recursive: true });
  fs.writeFileSync(infoFile(foreign), '<plist><dict/></plist>');
  assert.throws(() => finder.installMenu({ exec: ['/x'] }), /not written by Kumquat/);
  assert.deepEqual(fs.readdirSync(services(root)), ['Convert to PDF.workflow']);
  assert.deepEqual(finder.removeMenu(), []);
  assert.equal(fs.readFileSync(infoFile(foreign), 'utf8'), '<plist><dict/></plist>');
});

test('symlinks are not followed', (t) => {
  const { root } = sandbox(t);
  const exec = [program(root)];
  finder.installMenu({ exec });
  const bundle = bundleOf(root, 'Convert to PDF');
  const target = path.join(root, 'elsewhere.workflow');
  fs.renameSync(bundle, target);
  fs.symlinkSync(target, bundle);
  assert.equal(finder.menuInstalled(), false);
  assert.throws(() => finder.installMenu({ exec }), /not written by Kumquat/);
  finder.removeMenu();
  assert.ok(fs.lstatSync(bundle).isSymbolicLink());
  assert.ok(fs.existsSync(infoFile(target)));
  fs.rmSync(bundle);
  fs.symlinkSync(path.join(root, 'nowhere'), bundle);          // dangling
  assert.throws(() => finder.installMenu({ exec }), /not written by Kumquat/);
});

test('removeMenu removes all of ours, older ones too, and nothing else', (t) => {
  const { root } = sandbox(t);
  const written = finder.installMenu({ exec: ['/x'] });
  const old = bundleOf(root, 'Convert to OLD');
  fs.cpSync(written[0], old, { recursive: true });
  const other = bundleOf(root, 'Mine');
  fs.mkdirSync(other);
  assert.deepEqual(finder.removeMenu().sort(), [...written, old].sort());
  assert.deepEqual(fs.readdirSync(services(root)), ['Mine.workflow']);
});

test('serviceMenus names each workflow', () => {
  const list = finder.serviceMenus(['/x']);
  assert.deepEqual(list.map((m) => m.name), finder.services().map((s) => `${s.name}.workflow`));
});
