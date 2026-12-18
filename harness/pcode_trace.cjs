// The real P-Code card (js99er's PCodeCard) with a trace: which card ROM words
// the CPU fetched as instructions (addr === PC), which it read as data, the
// GROM port accesses and the CRU bit writes, each with the PC and ROM bank.
// options.ts: js99er's p-code-card.ts. command({}) -> the trace so far.
module.exports = function attach(ti, options) {
    const {PCodeCard} = require(options.ts);
    const card = new PCodeCard();
    const gaddr = new Map(); const fetch = new Set(), data = new Set(), grom = new Map(), cru = new Map();
    const rd = card.readMemoryMapped.bind(card), wr = card.writeMemoryMapped.bind(card);
    const wcru = card.writeCruBit.bind(card);
    const bank = () => card.getDSRBankOffset() ? 1 : 0;
    const key = (a) => bank() + ':' + a.toString(16);
    card.readMemoryMapped = (addr, cpu) => {
        const pc = cpu.getPc();
        if (addr === 0x5BFC) {
            const ga = card.groms.getAddress ? card.groms.getAddress() : -1;
            const kk = pc.toString(16);
            if (!gaddr.has(kk)) gaddr.set(kk, new Set());
            gaddr.get(kk).add(ga >> 8);
        }
        if (addr === 0x5BFC || addr === 0x5BFE) {
            const k = 'r' + addr.toString(16) + '@' + bank() + ':' + pc.toString(16);
            grom.set(k, (grom.get(k) || 0) + 1);
        } else if (addr === pc) fetch.add(key(addr));
        else data.add(key(addr) + '@' + pc.toString(16));
        return rd(addr, cpu);
    };
    card.writeMemoryMapped = (addr, w, cpu) => {
        const k = 'w' + addr.toString(16) + '@' + bank() + ':' + cpu.getPc().toString(16);
        grom.set(k, (grom.get(k) || 0) + 1);
        wr(addr, w, cpu);
    };
    card.writeCruBit = (bit, value) => {
        const pc = ti.getCPU().getPc();
        const k = bit.toString(16) + '=' + (value ? 1 : 0) + '@' + bank() + ':' + pc.toString(16);
        cru.set(k, (cru.get(k) || 0) + 1);
        wcru(bit, value);
    };
    const exec = new Set(), ramExec = new Set();
    ti.getCPU().instructionExecuting().subscribe((pc) => {
        if (pc >= 0x4000 && pc < 0x6000) { if (card.isEnabled()) exec.add(bank() + ':' + pc.toString(16)); }
        else ramExec.add(pc.toString(16));
    });
    ti.getMemory().registerPeripheralCard(card);
    return {command: () => ({exec: [...exec], ramExec: [...ramExec], fetch: [...fetch], data: [...data],
        grom: Object.fromEntries(grom), cru: Object.fromEntries(cru), gaddr: Object.fromEntries([...gaddr].map(([k, v]) => [k, [...v].sort((a, b) => a - b)]))})};
};
