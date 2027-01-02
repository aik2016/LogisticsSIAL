/* Run with node tests/shortages_checks.js. Exercise the inventory code without browser dependencies. */
'use strict';
const fs = require('node:fs'), path = require('node:path'), assert = require('node:assert/strict');
const src = fs.readFileSync(path.join(__dirname, '../static/clarity.js'), 'utf8');
const settings = {shortageMode: 'cumulative', minimumStock: {CTND: 600, RIM: 100}};
const data = {
  today: '2026-11-30',
  pos: [{id: 1, is_pending: true}, {id: 2, is_pending: false}],
  batches: [
    {item_code: 'CTND', free_quantity: 500, expiry_date: '2027-01-31'},
    {item_code: 'CTND', free_quantity: 5000, expiry_date: '2026-11-29'}
  ],
  lines: [
    {po_id: 1, item_code: 'CTND', due_date: '2027-02-20', outstanding_qty: 2000},
    {po_id: 2, item_code: 'CTND', due_date: '2026-12-03', outstanding_qty: 6000},
    {po_id: 1, item_code: 'CTND', due_date: '2027-01-20', outstanding_qty: 1700, reserved_qty: 200}
  ]
};
const inventory = new Function('policy', 'data', 'tr', 'loc',
  src.slice(0, src.indexOf('function inventoryLayout')) +
  src.slice(src.indexOf('function shortageImages'), src.indexOf('function gridImages')) +
  'function gridImages(title,grid){return [grid]} return {visibleShortages,shortageGrid,stockNeeds,belowMinimum,shortageImages}'
)(()=>settings, data, k=>k, en=>en);
const {shortageGrid,stockNeeds,belowMinimum,shortageImages}=inventory;
assert.deepEqual(stockNeeds().map(x=>x.gap),[1000,2000]);
assert.deepEqual(shortageGrid()[1],['CTND',3700,700,1000,3000,3000]);
assert.deepEqual(shortageGrid().at(-1),['Total',3700,700,1000,3000,3000]);
assert.deepEqual(shortageGrid('','monthly')[1],['CTND',3700,700,1000,2000,3000]);
assert.deepEqual(shortageGrid('2027-02','monthly')[1],['CTND',2000,0,2000,2000]);
assert.deepEqual(shortageGrid('2027-02')[1],['CTND',3700,700,1000,3000,3000]);
assert.deepEqual(belowMinimum(),[{item:'CTND',min:600,free:500},{item:'RIM',min:100,free:0}]);

// December consumes stock first. January and February retain the existing shortfall once.
data.lines.push({po_id:1,item_code:'CTND',due_date:'2026-12-10',outstanding_qty:800});
assert.deepEqual(shortageGrid('2027')[1],['CTND',4500,700,300,1800,3800,3800]);
assert.deepEqual(shortageGrid('2027','monthly')[1],['CTND',3700,200,1500,2000,3500]);
assert.deepEqual(shortageGrid('2026')[1],['CTND',800,500,300,300]);
settings.shortageMode='monthly';
assert.deepEqual(shortageGrid('2027-01')[1],['CTND',1700,200,1500,1500]);
data.lines.push({po_id:1,item_code:'RIM',due_date:null,outstanding_qty:10});
assert.equal(shortageGrid('2027','cumulative').at(-1).at(-1),3800);
assert.equal(shortageGrid('','cumulative').at(-1).at(-1),3810);

// Odd numbers of months must not duplicate the final balance on the last PDF page.
const wide=[['Item','Needed','Covered',...Array.from({length:9},(_,i)=>i),'Closing gap']];
const pages=shortageImages('Inventory',wide);
assert.equal(pages.length,2);
for(const p of pages) assert.equal(p[0].filter(x=>x==='Closing gap').length,1);
assert.deepEqual(pages.flatMap(p=>p[0].slice(3,-1)),wide[0].slice(3,-1));
console.log('Shortage allocation, cumulative balances, minimums and pagination passed');
data.lines.push({po_id:1,item_code:'HELD',reserved_qty:400,outstanding_qty:400,due_date:'2027-01-20'},
                {po_id:1,item_code:'FREE',outstanding_qty:50,due_date:'2027-01-21'});
data.batches.push({item_code:'FREE',free_quantity:50,expiry_date:'2028-01-01'});
assert.deepEqual(shortageGrid('','monthly').filter(r=>['HELD','FREE'].includes(r[0])).map(r=>r.slice(0,3)).sort(),[['FREE',50,50],['HELD',400,400]]);
assert.deepEqual(inventory.visibleShortages([['Item','Need','Covered','Jan','Feb','Gap'],['A',10,5,0,5,5],['B',15,15,0,0,0],['Total',25,20,0,5,5]]),
 [['Item','Need','Covered','Feb','Gap'],['A',10,5,5,5],['Total',10,5,5,5]]);
