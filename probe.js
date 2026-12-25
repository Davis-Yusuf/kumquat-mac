const { app } = require('electron'); const fs = require('fs'); const path = require('path'); const { execFileSync } = require('child_process');
const c = require('./src/features/conversion'); const { Document, Packer, Paragraph, HeadingLevel, Table, TableRow, TableCell, WidthType } = require('docx');
app.on('window-all-closed', () => {});
app.whenReady().then(async () => {
  const e = c.detectEngines(); const d = '/tmp/pp'; fs.mkdirSync(d, { recursive: true });
  const cell = (t) => new TableCell({ children: [new Paragraph(t)], borders: Object.fromEntries(['top', 'bottom', 'left', 'right'].map((s) => [s, { style: 'single', size: 8, color: '000000' }])) });
  fs.writeFileSync(`${d}/report.docx`, await Packer.toBuffer(new Document({ sections: [{ children: [
    new Paragraph({ text: 'Quarterly Report', heading: HeadingLevel.HEADING_1 }), new Paragraph('Kumquat converts files without leaving your flow.'), new Paragraph({ text: 'First point', bullet: { level: 0 } }),
    new Table({ width: { size: 100, type: WidthType.PERCENTAGE }, rows: [['Item', 'Qty'], ['Widget', '42'], ['Gadget', '7']].map((r) => new TableRow({ children: r.map(cell) })) })] }] })));
  execFileSync(e.soffice, ['--headless', '--convert-to', 'pdf', '--outdir', d, `${d}/report.docx`]);
  fs.mkdirSync(`${d}/o`, { recursive: true });
  for (const to of ['docx', 'doc']) await c.convertFile(`${d}/report.pdf`, to, { outDir: `${d}/o` });
  const doc = await new (require('word-extractor'))().extract(`${d}/o/report.doc`);
  console.log('PARTS', JSON.stringify({ body: doc.getBody(), headers: doc.getHeaders(), tb: doc.getTextboxes(), foot: doc.getFootnotes() }));
  for (const f of ['report.pdf', 'o/report.docx', 'o/report.doc']) console.log(`B64 ${path.basename(f)} ${fs.readFileSync(`${d}/${f}`).toString('base64')}`);
  app.exit(0);
}).catch((x) => { console.error(x); app.exit(1); });
