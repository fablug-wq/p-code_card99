// Logs the GROM addresses the CPU sets: the console port (>9C02, for the
// cartridge) or, with options.ts, the P-Code card's port (>5FFE).
// command({}) -> {log: ["pc:address", ...]} (the first options.max).
module.exports = function attach(ti, options) {
    const max = options.max || 3000, log = [];
    let hi = null;
    const note = (pc, byte) => {
        if (hi === null) { hi = byte; return; }
        if (pc >= 0x2000 && log.length < max) log.push(pc.toString(16) + ':' + ((hi << 8) | byte).toString(16));
        hi = null;
    };
    if (options.ts) {
        const {PCodeCard} = require(options.ts);
        const card = new PCodeCard();
        const wr = card.writeMemoryMapped.bind(card), rd = card.readMemoryMapped.bind(card);
        card.writeMemoryMapped = (addr, w, cpu) => { if (addr === 0x5FFE) note(cpu.getPc(), w >> 8); wr(addr, w, cpu); };
        card.readMemoryMapped = (addr, cpu) => { if (addr === 0x5BFE) hi = null; return rd(addr, cpu); };
        ti.getMemory().registerPeripheralCard(card);
    } else {
        const mem = ti.getMemory(), orig = mem.writeGROM;
        mem.writeGROM = function (addr, w, cpu) {
            if ((addr & 0x9C02) === 0x9C02) note(cpu.getPc(), w >> 8);
            return orig.call(this, addr, w, cpu);
        };
    }
    return {command: () => ({log})};
};
