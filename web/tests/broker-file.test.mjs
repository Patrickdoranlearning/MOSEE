import assert from 'node:assert/strict'
import { test } from 'node:test'
import { canRead, decodeFile, openBrokerFile, parseCsv, readNumber, readStocks } from '../src/lib/broker-file.ts'

const read = (...texts) => readStocks(texts.map(text => openBrokerFile(text)))
const short = ({ stocks }) => stocks.map(({ isin, ticker, quantity, paid, currency }) => [isin ?? ticker, quantity, paid, currency])

const T212 = 'Action,Time,ISIN,Ticker,Name,No. of shares,Price / share,Currency (Price / share),Exchange rate,Result,Currency (Result),Total,Currency (Total)\n'

test('Trading 212: buys and sells are added up, dividends and deposits are not', () => {
  const result = read(T212 + [
    'Deposit,2024-01-02 09:00:00,,,,,,,,,,1000.00,EUR',
    'Market buy,2024-01-03 09:00:00,US0378331005,AAPL,"Apple, Inc.",10,100.00,USD,1.1,,,909.09,EUR',
    'Limit buy,2024-02-03 09:00:00,US0378331005,AAPL,"Apple, Inc.",10.5,200.00,USD,1.1,,,1909.09,EUR',
    'Dividend (Ordinary),2024-02-10 09:00:00,US0378331005,AAPL,"Apple, Inc.",20.5,0.24,USD,,,,4.10,EUR',
    'Market sell,2024-03-03 09:00:00,US0378331005,AAPL,"Apple, Inc.",0.5,300.00,USD,1.1,,,136.36,EUR',
    'Market buy,2024-03-04 09:00:00,GB00BH4HKS39,VOD,Vodafone,1000,72.5,GBX,85,,,850,EUR',
  ].join('\n'))
  assert.equal(result.trades, true)
  assert.deepEqual(short(result), [['US0378331005', 20, 151.2195122, 'USD'], ['GB00BH4HKS39', 1000, 72.5, 'GBX']])
  assert.equal(result.stocks[0].name, 'Apple, Inc.')
  assert.deepEqual(result.unread, [])
})

test('a yearly file each: a line in two files counts once, two equal lines in one file count twice', () => {
  const buy = 'Market buy,2024-01-03 09:00:00,US0378331005,AAPL,Apple,1,100.00,USD,1,,,100,EUR\n'
  const later = 'Market buy,2025-01-03 09:00:00,US0378331005,AAPL,Apple,1,200.00,USD,1,,,200,EUR\n'
  assert.deepEqual(short(read(T212 + buy + buy, T212 + buy + later)), [['US0378331005', 3, 133.33333333, 'USD']])
})

test('a year with only dividends holds no shares', () => {
  const only = read(T212 + 'Dividend (Ordinary),2024-02-10 09:00:00,US0378331005,AAPL,Apple,20.5,0.24,USD,,,,4.10,EUR')
  assert.deepEqual([only.trades, only.stocks], [true, []])
})

test('DEGIRO trades: minus is sold, the currency sits beside the price, newest first', () => {
  const file = [
    'Date,Time,Product,ISIN,Reference exchange,Venue,Quantity,Price,,Local value,,Value EUR,Exchange rate,Order ID',
    '14-03-2024,15:30,ASML HOLDING,NL0010273215,EAM,XAMS,-1,"900,00",EUR,"900,00",EUR,"900,00",,c',
    '14-03-2024,09:30,ASML HOLDING,NL0010273215,EAM,XAMS,1,"800,00",EUR,"-800,00",EUR,"-800,00",,b',
    '02-01-2024,09:30,ASML HOLDING,NL0010273215,EAM,XAMS,3,"600,00",EUR,"-1800,00",EUR,"-1800,00",,a',
  ].join('\n')
  const result = read(file)
  assert.deepEqual(short(result), [['NL0010273215', 3, 650, 'EUR']])
  assert.equal(result.stocks[0].doubt, null)
})

test("DEGIRO holdings: today's price is not what was paid, cash is no stock", () => {
  const result = read([
    'Product,Symbol/ISIN,Amount,Closing,Local value,,Value in EUR',
    'CASH & CASH FUND & FTX CASH (EUR),,,,EUR,"12,34","12,34"',
    'KIA CORP,KR7000270009,5,"98,10",EUR,"490,50","490,50"',
  ].join('\n'))
  assert.equal(result.trades, false)
  assert.deepEqual(short(result), [['KR7000270009', 5, null, null]])
})

test('Interactive Brokers: open positions are taken from the many tables', () => {
  const result = read([
    'Statement,Header,Field Name,Field Value',
    'Statement,Data,Title,Activity Statement',
    'Open Positions,Header,DataDiscriminator,Asset Category,Currency,Symbol,Quantity,Mult,Cost Price,Cost Basis,Close Price,Value',
    'Open Positions,Data,Summary,Stocks,USD,BRK B,"1,200",1,410.5,492600,450,540000',
    'Open Positions,Data,Lot,Stocks,USD,BRK B,1200,1,410.5,492600,,',
    'Open Positions,Data,Summary,Equity and Index Options,USD,AAPL 20JAN,1,100,2,200,3,300',
    'Open Positions,Total,,Stocks,USD,,,,,492600,,540000',
    'Financial Instrument Information,Header,Asset Category,Symbol,Description,Conid,Security ID,Underlying,Listing Exch',
    'Financial Instrument Information,Data,Stocks,BRK B,BERKSHIRE HATHAWAY INC-CL B,72063691,US0846707026,BRK B,NYSE',
  ].join('\n'))
  assert.deepEqual(short(result), [['US0846707026', 1200, 410.5, 'USD']])
  assert.equal(result.stocks[0].name, 'BERKSHIRE HATHAWAY INC-CL B')
})

test('Revolut: a split is not guessed', () => {
  const result = read([
    'Date,Ticker,Type,Quantity,Price per share,Total Amount,Currency,FX Rate',
    '2024-01-02T10:00:00.000Z,,CASH TOP-UP,,,EUR 500,EUR,1',
    '2024-01-03T10:00:00.000Z,NVDA,BUY - MARKET,2,USD 500,USD 1000,USD,1.1',
    '2024-06-10T10:00:00.000Z,NVDA,STOCK SPLIT,18,,USD 0,USD,1.1',
    '2024-07-10T10:00:00.000Z,KO,BUY - MARKET,3.5,$60.10,$210.35,USD,1.1',
  ].join('\n'))
  assert.deepEqual(short(result), [['NVDA', 2, null, 'USD'], ['KO', 3.5, 60.1, 'USD']])
  assert.match(result.stocks[0].doubt, /split/)
})

test('a file that starts too late is said, not hidden', () => {
  const sold = read(T212 + 'Market sell,2024-01-03 09:00:00,US0378331005,AAPL,Apple,5,100,USD,1,,,500,EUR')
  assert.equal(sold.stocks.length, 0)
  assert.match(sold.unread[0], /starts after your first purchase/)
  const more = read(T212 + 'Market sell,2024-01-03 09:00:00,US0378331005,AAPL,Apple,5,100,USD,1,,,500,EUR\nMarket buy,2024-01-04 09:00:00,US0378331005,AAPL,Apple,8,100,USD,1,,,800,EUR')
  assert.match(more.stocks[0].doubt, /first purchase/)
  assert.equal(more.stocks[0].paid, null)
})

test('a simple list, with lines above it, semicolons and the currency in the heading', () => {
  const result = read('My shares;;;\n\nTicker;Shares;Average price (EUR)\nSAP.DE;1.250;98,40\nASML.AS;2,5;601,00\n')
  assert.deepEqual(short(result), [['SAP.DE', 1250, 98.4, 'EUR'], ['ASML.AS', 2.5, 601, 'EUR']])
})

test('total cost becomes a price per share', () => {
  assert.deepEqual(short(read('Symbol,Quantity,Book cost,Currency\nVOD.L,200,150.00,GBP')), [['VOD.L', 200, 0.75, 'GBP']])
})

test('1,234 alone could be either, so it is asked', () => {
  const file = openBrokerFile('Ticker;Shares\nSAP.DE;1,234\n')
  assert.equal(file.decimal, null)
  assert.equal(readStocks([file]).stocks.length, 0)
  assert.equal(readStocks([{ ...file, decimal: ',' }]).stocks[0].quantity, 1.234)
  assert.equal(readStocks([{ ...file, decimal: '.' }]).stocks[0].quantity, 1234)
})

test('numbers', () => {
  assert.equal(readNumber('1.234,56', ','), 1234.56)
  assert.equal(readNumber("1'234.50", '.'), 1234.5)
  assert.equal(readNumber('-3', '.'), -3)
  assert.equal(readNumber('USD 1,000.50', '.'), 1000.5)
  assert.equal(readNumber('-€2,5', ','), -2.5)
  assert.equal(readNumber('12,34', '.'), null)
  assert.equal(readNumber('n/a', '.'), null)
})

test('unknown headings leave the columns to the person', () => {
  const file = openBrokerFile('Foo,Bar\nAAPL,10\n')
  assert.equal(canRead(file.columns), false)
  assert.deepEqual(file.table[0], ['Foo', 'Bar'])
})

test('quotes, line ends inside a cell, and encodings', () => {
  assert.deepEqual(parseCsv('a,b\r\n"x ""y""\nz",2\r\n'), [['a', 'b'], ['x "y"\nz', '2']])
  assert.equal(decodeFile(new Uint8Array([0x4e, 0x65, 0x73, 0x74, 0x6c, 0xe9])), 'Nestlé')
  assert.equal(decodeFile(new Uint8Array([0x50, 0x4b, 0x03, 0x04, 0, 0])), null)
})

test('holdings with a date each are not trades, and the average price wins over the price', () => {
  const file = 'Symbol,Quantity,Average price,Price,Date,Currency\nAAPL,3,150,250,2024-01-03,USD\nSAP.DE,2,90,200,2024-02-03,EUR\n'
  assert.equal(read(file).trades, false)
  assert.deepEqual(short(read(file)), [['AAPL', 3, 150, 'USD'], ['SAP.DE', 2, 90, 'EUR']])
  const noAverage = 'Symbol,Quantity,Price,Date,Currency\nAAPL,3,250,2024-01-03,USD\nSAP.DE,2,200,2024-02-03,EUR\n'
  assert.deepEqual(short(read(noAverage)).map(row => row[2]), [null, null])
})

test('pence in the heading win over a pounds column', () => {
  assert.deepEqual(short(read('Ticker,Quantity,Average price (GBX),Currency\nVOD.L,100,72.50,GBP')), [['VOD.L', 100, 72.5, 'GBX']])
  assert.deepEqual(short(read('Ticker,Quantity,Average price (pence)\nVOD.L,100,72.50')), [['VOD.L', 100, 72.5, 'GBX']])
})

test('one trade written in two ways in two files counts once', () => {
  const headings = T212.replace('\n', ',ID\n')
  const line = (count, id) => `Market buy,2024-01-03 09:00:00,US0378331005,AAPL,Apple,${count},100.00,USD,1,,,100,EUR,${id}\n`
  assert.equal(read(headings + line('10', 'E1'), headings + line('10.0', 'E1')).stocks[0].quantity, 10)
  assert.equal(read(headings + line('10', ''), headings + line('10.0', '')).stocks[0].quantity, 10)
  assert.equal(read(headings + line('10', 'E1') + line('10', 'E2')).stocks[0].quantity, 20)
  assert.equal(read(headings + line('10', '1'), headings + line('4', '1')).stocks[0].quantity, 14)
  assert.equal(read(headings + line('10', 'E1'), T212 + line('10', '').replace(/,\n$/, '\n')).stocks[0].quantity, 10)
})

test('a split or an unreadable line always casts doubt', () => {
  const head = 'Date,Ticker,Type,Quantity,Price per share,Currency\n'
  const buy = '2024-01-03,NVDA,BUY - MARKET,2,500,USD\n'
  assert.match(read(`${head}${buy}2024-06-10,NVDA,STOCK SPLIT,0,,USD`).stocks[0].doubt, /split/)
  assert.match(read(`${head}${buy}2024-06-10,NVDA,SELL - MARKET,abc,600,USD`).stocks[0].doubt, /not a number/)
  const alone = read(`${head}2024-06-10,NVDA,STOCK SPLIT,90,,USD`)
  assert.deepEqual(alone.stocks, [])
  assert.match(alone.unread[0], /split/)
})

test('trades of one day are put in order by their hour', () => {
  const file = [
    'Date,Time,Product,ISIN,Venue,Quantity,Price,,Order ID',
    '02-01-2024,09:30,ASML,NL0010273215,XAMS,1,600,EUR,a',
    '14-03-2024,15:30,ASML,NL0010273215,XAMS,-1,900,EUR,c',
    '14-03-2024,9:30,ASML,NL0010273215,XAMS,1,800,EUR,b',
  ].join('\n')
  assert.deepEqual(short(read(file)), [['NL0010273215', 1, 700, 'EUR']])
  const half = file.replace('15:30', '3:30 PM').replace('9:30,ASML,NL0010273215,XAMS,1,800', '9:30 AM,ASML,NL0010273215,XAMS,1,800')
  assert.deepEqual(short(read(half)), [['NL0010273215', 1, 700, 'EUR']])
})

test('a brokerage list with cost basis totals and a total line', () => {
  assert.deepEqual(short(read('Symbol,Description,Qty (Quantity),Price,Cost Basis\nAAPL,APPLE INC,10,"$250.00","$1,500.00"\nTotal,,10,,"$1,500.00"')), [['AAPL', 10, 150, null]])
})

test('smaller traps', () => {
  const dated = 'Symbol,Quantity,Average price,Price,Date,Venue,Currency\nAAPL,3,150,250,2024-01-03,XNAS,USD\n'
  assert.deepEqual(short(read(dated)), [['AAPL', 3, 150, 'USD']])
  assert.deepEqual(short(read('Ticker,Quantity,Average price (GBX),Book cost (£)\nVOD.L,100,,150.00\nBP.L,10,400,40.00')), [['VOD.L', 100, 1.5, 'GBP'], ['BP.L', 10, 400, 'GBX']])
  assert.equal(read('Date,Symbol,Side,Quantity,Price\n2024-01-03,KO,B,10,50\n2024-01-04,KO,S,3,60').stocks[0].quantity, 7)
  assert.equal(read('Date,Symbol,Side,Quantity,Price\n2024-01-03,KO,XX,10,50').stocks.length, 0)
  assert.match(read(T212 + 'Market buy,2024-01-03,US0378331005,AAPL,Apple,2,100,USD,1,,,200,EUR\nStock Split - Cash in Lieu,2024-02-03,US0378331005,AAPL,Apple,,,USD,,,,1,EUR').stocks[0].doubt, /split/)
})

test('Side beside Type, moved shares, and lines in two files', () => {
  assert.equal(read('Date,Symbol,Type,Side,Quantity,Price\n2024-01-03,KO,Limit,B,10,50\n2024-01-04,KO,Market,S,3,60').stocks[0].quantity, 7)
  assert.deepEqual(short(read('Symbol,Quantity,Book cost,Price,Date,Venue,Currency\nAAPL,2,300,250,2024-01-03,XNAS,USD')), [['AAPL', 2, 150, 'USD']])
  assert.deepEqual(read('Symbol,Type,Quantity\nNVDA,Stock split,18').stocks, [])
  assert.match(read('Date,Symbol,Side,Quantity,Price\n2024-01-03,KO,Buy,10,50\n2024-01-04,KO,Stock Withdrawal,3,').stocks[0].doubt, /not counted/)
  const head = 'Date,Time,Account,Symbol,Side,Quantity,Price\n'
  const twice = read(head + '2024-01-03,9:30,A,KO,Buy,10,50', head + '2024-01-03,09:30,A,KO,Buy,10,50')
  assert.deepEqual([twice.stocks[0].quantity, twice.repeated], [10, 1])
  const accounts = read(head + '2024-01-03,9:30,A,KO,Buy,10,50', head + '2024-01-03,9:30,B,KO,Buy,10,50')
  assert.deepEqual([accounts.stocks[0].quantity, accounts.repeated], [20, 0])
})

test('Trading 212: the newer heading for the time, and a dividend paid in shares', () => {
  const buy = 'Market buy,2024-01-03 09:00:00,US0378331005,AAPL,Apple,10,100,USD,1,,,1000,EUR\n'
  const both = read(T212 + buy, T212.replace('Time', 'Time (UTC)') + buy)
  assert.deepEqual([both.trades, both.stocks[0].quantity, both.repeated], [true, 10, 1])
  const paid = read(T212 + buy + 'Stock dividend,2024-02-03 09:00:00,US0378331005,AAPL,Apple,3,0,USD,1,,,0,EUR')
  assert.match(paid.stocks[0].doubt, /not counted/)
})
