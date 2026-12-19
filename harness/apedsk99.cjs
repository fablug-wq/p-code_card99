// APEDSK99 (github.com/jambuur/apedsk99) as a peripheral card: its own DSR
// (APEDSK99.DSR, TI's disk DSR adapted) in an 8K RAM at >4000->5FFF that is
// always mapped (the GAL decodes no CRU), and the Arduino's side of the
// FD1771 emulation (APEDSK99_012s, loop() and RWsector()) ported line by line.
// The GAL raises TI_INT on every write to the DSR space with A15 = 0, i.e. on
// every CPU write there; the Arduino halts the TI and runs loop() once: here
// loop() runs synchronously after the write.
//
// options: {dsr: path of APEDSK99.DSR, dsk: {"1": path, "2": path, "3": path}}
// command({save: n}) -> {data: base64 of DSKn}; command() -> {log: counts}
const fs = require('fs');

const DSKprm = 0x5FB4, ACOMND = 0x5FE8, CRUWRI = 0x5FEE, RSTAT = 0x5FF0,
    RDATA = 0x5FF6, WCOMND = 0x5FF8, WSECTR = 0x5FFC, WDATA = 0x5FFE;
const FDINT = 0xD0, NOTREADY = 0x80, PROTECTED = 0x40, NOERROR = 0x00;

module.exports = function attach(ti, options) {
    const ram = new Uint8Array(0x2000);
    const r = a => ram[a - 0x4000], w = (a, v) => { ram[a - 0x4000] = v & 0xFF; };
    const dsr = fs.readFileSync(options.dsr);
    ram.set(dsr.subarray(0, 0x2000));
    const disks = [null, null, null], protect = [0x20, 0x20, 0x20];
    const log = {reads: 0, writes: 0, protected: 0, notready: 0, other: {}};
    for (let i = 0; i < 3; i++) {
        const p = options.dsk && options.dsk[String(i + 1)];
        if (!p) continue;
        const d = new Uint8Array(fs.readFileSync(p));
        const n = d[0x0A] * 256 + d[0x0B];
        if (n > 1440) continue;                      // getDSKparms: too big
        disks[i] = d;
        const c = DSKprm + i * 6;
        w(c, d[0x0A]); w(c + 1, d[0x0B]); w(c + 2, d[0x0C]); w(c + 3, d[0x11]); w(c + 4, d[0x12]);
        protect[i] = d[0x10];
    }
    // FD1771reset(), noExec()
    w(RSTAT, NOERROR); w(RDATA, 0); w(WSECTR, 0); w(WSECTR + 1, 0); w(WDATA, 0);
    let cur = 0, last = 0, dsk = 0, pos = 0, idx = 0;
    const noExec = () => {
        w(WCOMND, FDINT); cur = FDINT; last = cur; w(ACOMND, 0); dsk = 0; pos = 0; idx = 0;
    };
    noExec();
    const rwSector = read => {
        if (idx < 256) {
            if (read) { w(RDATA, disks[dsk][pos++]); } else { disks[dsk][pos++] = r(WDATA); }
            idx++;
        } else {
            noExec();
        }
    };
    const loop = () => {
        cur = r(WCOMND) & 0xF0;
        if (cur !== FDINT) {
            if (cur !== last) {
                last = cur;
                dsk = ((r(CRUWRI) >> 1) & 3) - 1;
                w(RSTAT, NOTREADY);
                if (dsk >= 0 && disks[dsk]) {
                    const tn = r(DSKprm + dsk * 6) * 256 + r(DSKprm + dsk * 6 + 1);
                    const s = r(WSECTR) * 256 + r(WSECTR + 1);
                    if (s < tn) {
                        pos = s * 256;
                        w(RSTAT, NOERROR);
                        if (cur === 0x80) log.reads++; else if (cur === 0xA0) log.writes++;
                    } else {
                        cur = FDINT;
                    }
                } else {
                    log.notready++;
                    cur = FDINT;
                }
            }
            switch (cur) {
                case 0xD0: noExec(); break;
                case 0x80: rwSector(true); break;
                case 0xA0:
                    if (protect[dsk] !== 0x50) { rwSector(false); } else { log.protected++; w(RSTAT, PROTECTED); noExec(); }
                    break;
                default:
                    log.other[cur] = (log.other[cur] || 0) + 1;
                    noExec();
            }
        } else if (r(ACOMND) !== 0) {
            log.other['a' + r(ACOMND)] = (log.other['a' + r(ACOMND)] || 0) + 1;
            noExec();                                // the CALLs are not emulated
        }
    };
    const card = {
        getId: () => 'APEDSK99',
        getCruAddress: () => 0x1000,
        readCruBit: () => false,
        writeCruBit: () => {},
        isEnabled: () => true,                       // the GAL ignores the CRU
        readMemoryMapped: addr => (r(addr & 0xFFFE) << 8) | r((addr & 0xFFFE) + 1),
        writeMemoryMapped: (addr, word) => {
            const a = addr & 0xFFFE;
            w(a, word >> 8); w(a + 1, word);
            loop();
        },
        getByte: addr => r(addr),
    };
    ti.getMemory().registerPeripheralCard(card);
    return {
        command: (args) => {
            if (args && args.save) {
                return {data: Buffer.from(disks[args.save - 1]).toString('base64')};
            }
            return {log};
        },
    };
};
